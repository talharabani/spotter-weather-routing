# Loom Walkthrough Script — Spotter Weather-Aware Truck Routing
# Target: 5–10 minutes. Record in English, screen + voice.
# Before recording: open the hosted app (or http://127.0.0.1:5173 locally),
# have the Dallas → Oklahoma City example ready to submit.

## 0:00–0:45 — Intro (show the app's home screen)
- "Hi, I'm Talha Ishaq. This is my Spotter take-home: a weather-aware truck
  routing app built with React on the frontend and Django on the backend."
- "A truck driver enters an origin, destination, departure time and load
  weight, and the app returns three route options ranked by weather risk
  and travel time."
- Point at the form: "The defaults are already filled in — Dallas, Texas to
  Oklahoma City, 35,000 pounds, departing in two hours."

## 0:45–1:30 — Submit and explain what's happening
- Click "Plan my route".
- While it loads (~10 seconds): "Behind the scenes the Django backend
  geocodes both places with Nominatim, asks OSRM for three route options,
  then samples the weather every ten miles along each route from Open-Meteo
  at the truck's estimated arrival time at each checkpoint."
- "Weather calls run in parallel, so even a 400-mile route with about 130
  checkpoints takes around ten to thirteen seconds."

## 1:30–3:00 — The map and the recommendation
- When results load, point at the route cards: "Three routes. Route 1 is
  recommended — green — because it has the fewest Severe miles, then the
  fewest High miles, then the lowest average risk, then the shortest time."
- "On the map, the green line is the recommended route, blue is the one
  I've selected, grey are the alternatives. Clicking a card or a line
  switches the selected route."
- Click a checkpoint dot: "Each dot is a checkpoint every ten miles. This
  popup shows the ETA, the wind, rain and snowfall at that arrival time,
  and why it got its risk level."
- Scroll the checkpoint table: "The same data is in the table below, so a
  dispatcher can read it without clicking the map."

## 3:00–4:30 — Risk rules and the forecast slider
- Open the "How risk is calculated" section: "These are the exact
  thresholds from the brief — wind, rain and snow bands, plus the load
  rules: 55 mph wind is No Travel for any load, 45 to 54 with over
  30,000 pounds is No Travel, and 35 to 44 with over 40,000 pounds
  becomes Severe."
- Move the forecast slider from 0 to 24 to 48 hours: "This is the
  0-to-48-hour forecast slider. The checkpoint colours and the heatmap
  along the corridor update to show the risk at that forecast hour —
  green is low, red is severe, dark red is No Travel."
- "The table always shows risk at each checkpoint's estimated arrival
  time; the slider is for looking ahead at how the corridor changes."

## 4:30–6:00 — A heavier load changes the answer (live demo)
- Change the load weight to 45,000 lb and submit again (or, if the weather
  is calm everywhere, say so honestly): "With a heavier load the same
  wind becomes more dangerous, so the recommendation can change — the
  load rules are applied server-side, per checkpoint."
- If all routes still show Low risk: "Today's weather on this corridor is
  calm, so everything is green — the point is the logic, which I'll show
  in the code next."

## 6:00–8:00 — Code walkthrough (switch to the repo / editor)
- Show the repo structure: "Frontend is React with Vite and Leaflet;
  backend is Django with Django REST Framework, one endpoint: POST
  /api/routes."
- Open backend/routing/risk.py: "All the risk logic lives here, in pure
  functions — the threshold tables, the load rules, the route summary
  and the recommendation sort. It's the part of the score worth the
  most, so it's server-side and unit-tested."
- Open backend/routing/tests.py: "Fifteen tests, including the boundary
  values — 25 mph is Moderate not Low, exactly 30,000 pounds does not
  trigger the over-30,000 rule."
- Open backend/routing/services.py briefly: "Geocoding, OSRM routing,
  the ten-mile checkpoint sampler, and the Open-Meteo client. One
  detail: OSRM often returns a single route on a corridor like
  Dallas to Oklahoma City, which is basically just I-35 — so when it
  returns fewer than three, the backend routes via offset waypoints
  and keeps only geometrically distinct alternatives."
- Mention the README's 'Design decisions' section: "I wrote down every
  place the brief was ambiguous — the ten-mile sampling interpretation,
  constant-speed ETAs, No-Travel ranking before Severe — so the
  reasoning is visible, not guessed silently."

## 8:00–8:30 — Close
- Back to the app: "That's the app — three routes, weather checked every
  ten miles at arrival time, a clear recommendation, and a heatmap with
  a 48-hour slider. The repo, the hosted app and this video are linked
  in my submission. Thanks for watching."
- Stop recording. Keep it under 10 minutes; if any section runs long,
  trim the code walkthrough first.

## Recording checklist
- [ ] App open and loaded (hosted URL preferred; local is fine as backup)
- [ ] Dallas → Oklahoma City, 35,000 lb submitted once before recording
      so the map is already populated when you start talking
- [ ] Microphone on, notifications silenced, browser zoom at 100%
- [ ] If the Render backend is cold (free tier sleeps), submit once a
      minute before recording so the first request isn't the slow one
