"""
Risk classification for the Spotter weather-aware truck routing assessment.

Implements the exact thresholds from fs-assessment-spotter.pdf:

    Condition   Low        Moderate    High       Severe     No Travel
    Wind        <25 mph    25-34       35-44      45-54      >=55 mph
    Rain        <0.10      0.10-0.25   0.25-0.50  0.50-1.00  >1.00 in/hr
    Snow        <0.5       0.5-1.0     1.0-2.0    2.0-3.0    >3.0 in/hr

Load rules:
    * >=55 mph wind            -> No Travel for any load
    * 45-54 mph + load >30,000 lb -> No Travel
    * 35-44 mph + load >40,000 lb -> Severe

A checkpoint's risk is the worst (highest) of its wind/rain/snow levels,
then escalated by the load rules. Risk levels are ordered integers so they
can be averaged and compared:

    LOW=0, MODERATE=1, HIGH=2, SEVERE=3, NO_TRAVEL=4
"""

LOW = 0
MODERATE = 1
HIGH = 2
SEVERE = 3
NO_TRAVEL = 4

LEVEL_LABELS = {
    LOW: "Low",
    MODERATE: "Moderate",
    HIGH: "High",
    SEVERE: "Severe",
    NO_TRAVEL: "No Travel",
}

LEVEL_COLORS = {
    LOW: "#22c55e",       # green
    MODERATE: "#eab308",  # yellow
    HIGH: "#f97316",      # orange
    SEVERE: "#dc2626",    # red
    NO_TRAVEL: "#7f1d1d",  # dark red / maroon
}


def classify_wind(mph):
    """Wind speed (mph) -> risk level."""
    if mph is None:
        return LOW
    if mph >= 55:
        return NO_TRAVEL
    if mph >= 45:
        return SEVERE
    if mph >= 35:
        return HIGH
    if mph >= 25:
        return MODERATE
    return LOW


def classify_rain(inches_per_hour):
    """Rainfall rate (in/hr) -> risk level."""
    if inches_per_hour is None:
        return LOW
    if inches_per_hour > 1.00:
        return NO_TRAVEL
    if inches_per_hour >= 0.50:
        return SEVERE
    if inches_per_hour >= 0.25:
        return HIGH
    if inches_per_hour >= 0.10:
        return MODERATE
    return LOW


def classify_snow(inches_per_hour):
    """Snowfall rate (in/hr) -> risk level."""
    if inches_per_hour is None:
        return LOW
    if inches_per_hour > 3.0:
        return NO_TRAVEL
    if inches_per_hour >= 2.0:
        return SEVERE
    if inches_per_hour >= 1.0:
        return HIGH
    if inches_per_hour >= 0.5:
        return MODERATE
    return LOW


def classify_checkpoint(wind_mph, rain_in_hr, snow_in_hr, load_lb):
    """Classify one checkpoint.

    Returns (level, reasons) where reasons is a list of human-readable
    strings explaining which condition(s) drove the level.
    """
    wind_level = classify_wind(wind_mph)
    rain_level = classify_rain(rain_in_hr)
    snow_level = classify_snow(snow_in_hr)
    level = max(wind_level, rain_level, snow_level)

    reasons = []
    if wind_level == level and wind_mph is not None and wind_mph >= 25:
        reasons.append(f"Wind {wind_mph:.0f} mph")
    if rain_level == level and rain_in_hr is not None and rain_in_hr >= 0.10:
        reasons.append(f"Rain {rain_in_hr:.2f} in/hr")
    if snow_level == level and snow_in_hr is not None and snow_in_hr >= 0.5:
        reasons.append(f"Snow {snow_in_hr:.2f} in/hr")

    # --- Load rules (applied after the base weather classification) ---
    if wind_mph is not None:
        if wind_mph >= 55:
            level = NO_TRAVEL
            reasons.append("Wind >= 55 mph: No Travel for any load")
        elif 45 <= wind_mph < 55 and load_lb is not None and load_lb > 30000:
            level = NO_TRAVEL
            reasons.append(
                f"Wind {wind_mph:.0f} mph with {load_lb:,.0f} lb load (>30,000 lb): No Travel"
            )
        elif 35 <= wind_mph < 45 and load_lb is not None and load_lb > 40000:
            if level < SEVERE:
                reasons.append(
                    f"Wind {wind_mph:.0f} mph with {load_lb:,.0f} lb load (>40,000 lb): Severe"
                )
            level = max(level, SEVERE)

    if not reasons:
        reasons.append("Conditions within safe limits")
    return level, reasons


def summarize_route(checkpoints):
    """Summarise one route from its checkpoints.

    Each checkpoint represents the segment from the previous checkpoint
    (or the origin) up to its mile marker, so miles at a given risk level
    are summed from each checkpoint's ``segment_miles``.

    Returns a dict with severe_miles, high_miles, no_travel_miles,
    average_risk (miles-weighted mean of the numeric risk levels) and
    max_risk.
    """
    severe_miles = 0.0
    high_miles = 0.0
    no_travel_miles = 0.0
    weighted_risk = 0.0
    total_miles = 0.0
    max_risk = LOW

    for cp in checkpoints:
        miles = cp.get("segment_miles", 0.0) or 0.0
        level = cp.get("risk", LOW)
        total_miles += miles
        weighted_risk += level * miles
        max_risk = max(max_risk, level)
        if level == NO_TRAVEL:
            no_travel_miles += miles
        elif level == SEVERE:
            severe_miles += miles
        elif level == HIGH:
            high_miles += miles

    return {
        "severe_miles": round(severe_miles, 1),
        "high_miles": round(high_miles, 1),
        "no_travel_miles": round(no_travel_miles, 1),
        "average_risk": round(weighted_risk / total_miles, 2) if total_miles else 0.0,
        "max_risk": max_risk,
        "max_risk_label": LEVEL_LABELS[max_risk],
    }


def recommend_route_index(route_summaries, durations_min):
    """Pick the recommended route, per the PDF's priority order:

    1. Fewest Severe miles
    2. Fewest High miles
    3. Lowest average risk
    4. Shortest travel time

    No-Travel miles are ranked before Severe miles: a segment the truck
    cannot legally/safely drive at all is strictly worse than a Severe
    segment, so a route with any No-Travel miles loses to one without.
    """
    def sort_key(i):
        s = route_summaries[i]
        return (
            s["no_travel_miles"],
            s["severe_miles"],
            s["high_miles"],
            s["average_risk"],
            durations_min[i],
        )

    return min(range(len(route_summaries)), key=sort_key)
