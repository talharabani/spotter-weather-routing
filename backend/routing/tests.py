"""Unit tests for the risk classification and recommendation logic.

These test the exact thresholds from fs-assessment-spotter.pdf, including
the boundary values (e.g. 25 mph is Moderate, not Low; 55 mph is
No Travel, not Severe) and the load rules.
"""

from django.test import SimpleTestCase

from .risk import (
    HIGH,
    LOW,
    MODERATE,
    NO_TRAVEL,
    SEVERE,
    classify_checkpoint,
    classify_rain,
    classify_snow,
    classify_wind,
    recommend_route_index,
    summarize_route,
)


class WindThresholdTests(SimpleTestCase):
    def test_boundaries(self):
        self.assertEqual(classify_wind(0), LOW)
        self.assertEqual(classify_wind(24.9), LOW)
        self.assertEqual(classify_wind(25), MODERATE)
        self.assertEqual(classify_wind(34), MODERATE)
        self.assertEqual(classify_wind(35), HIGH)
        self.assertEqual(classify_wind(44), HIGH)
        self.assertEqual(classify_wind(45), SEVERE)
        self.assertEqual(classify_wind(54), SEVERE)
        self.assertEqual(classify_wind(55), NO_TRAVEL)
        self.assertEqual(classify_wind(80), NO_TRAVEL)


class RainThresholdTests(SimpleTestCase):
    def test_boundaries(self):
        self.assertEqual(classify_rain(0.09), LOW)
        self.assertEqual(classify_rain(0.10), MODERATE)
        self.assertEqual(classify_rain(0.25), HIGH)
        self.assertEqual(classify_rain(0.50), SEVERE)
        self.assertEqual(classify_rain(1.00), SEVERE)
        self.assertEqual(classify_rain(1.01), NO_TRAVEL)


class SnowThresholdTests(SimpleTestCase):
    def test_boundaries(self):
        self.assertEqual(classify_snow(0.49), LOW)
        self.assertEqual(classify_snow(0.5), MODERATE)
        self.assertEqual(classify_snow(1.0), HIGH)
        self.assertEqual(classify_snow(2.0), SEVERE)
        self.assertEqual(classify_snow(3.0), SEVERE)
        self.assertEqual(classify_snow(3.1), NO_TRAVEL)


class CheckpointLoadRuleTests(SimpleTestCase):
    def test_worst_condition_wins(self):
        level, _ = classify_checkpoint(10, 0.6, 0, 20_000)
        self.assertEqual(level, SEVERE)  # rain drives it

    def test_wind_55_is_no_travel_for_any_load(self):
        for load in (0, 10_000, 80_000):
            level, _ = classify_checkpoint(55, 0, 0, load)
            self.assertEqual(level, NO_TRAVEL)

    def test_wind_45_54_heavy_load_is_no_travel(self):
        level, _ = classify_checkpoint(50, 0, 0, 30_001)
        self.assertEqual(level, NO_TRAVEL)
        # Exactly 30,000 lb is NOT over the threshold.
        level, _ = classify_checkpoint(50, 0, 0, 30_000)
        self.assertEqual(level, SEVERE)

    def test_wind_35_44_very_heavy_load_escalates_to_severe(self):
        level, _ = classify_checkpoint(40, 0, 0, 40_001)
        self.assertEqual(level, SEVERE)
        # Exactly 40,000 lb is NOT over the threshold.
        level, _ = classify_checkpoint(40, 0, 0, 40_000)
        self.assertEqual(level, HIGH)

    def test_calm_weather_is_low(self):
        level, reasons = classify_checkpoint(10, 0.02, 0.1, 40_000)
        self.assertEqual(level, LOW)
        self.assertIn("safe limits", reasons[0])


class SummarizeRouteTests(SimpleTestCase):
    def test_miles_are_weighted_by_segment(self):
        checkpoints = [
            {"risk": LOW, "segment_miles": 10},
            {"risk": HIGH, "segment_miles": 10},
            {"risk": SEVERE, "segment_miles": 10},
            {"risk": NO_TRAVEL, "segment_miles": 5},
        ]
        s = summarize_route(checkpoints)
        self.assertEqual(s["high_miles"], 10)
        self.assertEqual(s["severe_miles"], 10)
        self.assertEqual(s["no_travel_miles"], 5)
        # (0*10 + 2*10 + 3*10 + 4*5) / 35 = 70/35 = 2.0
        self.assertEqual(s["average_risk"], 2.0)
        self.assertEqual(s["max_risk"], NO_TRAVEL)

    def test_empty_route(self):
        s = summarize_route([])
        self.assertEqual(s["average_risk"], 0.0)
        self.assertEqual(s["severe_miles"], 0)


class RecommendationTests(SimpleTestCase):
    def _summary(self, severe=0, high=0, no_travel=0, avg=0.0):
        return {
            "severe_miles": severe,
            "high_miles": high,
            "no_travel_miles": no_travel,
            "average_risk": avg,
            "max_risk": LOW,
            "max_risk_label": "Low",
        }

    def test_fewest_severe_miles_wins(self):
        summaries = [self._summary(severe=20), self._summary(severe=5)]
        self.assertEqual(recommend_route_index(summaries, [300, 400]), 1)

    def test_no_travel_beats_severe(self):
        # Route 0 has no Severe miles but 10 No-Travel miles; route 1 has
        # 5 Severe miles and no No-Travel miles -> route 1 wins.
        summaries = [self._summary(no_travel=10), self._summary(severe=5)]
        self.assertEqual(recommend_route_index(summaries, [300, 300]), 1)

    def test_high_miles_breaks_severe_tie(self):
        summaries = [self._summary(high=30), self._summary(high=5)]
        self.assertEqual(recommend_route_index(summaries, [300, 300]), 1)

    def test_average_risk_breaks_high_tie(self):
        summaries = [self._summary(avg=1.5), self._summary(avg=0.8)]
        self.assertEqual(recommend_route_index(summaries, [300, 300]), 1)

    def test_shortest_time_breaks_final_tie(self):
        summaries = [self._summary(), self._summary()]
        self.assertEqual(recommend_route_index(summaries, [400, 350]), 1)
