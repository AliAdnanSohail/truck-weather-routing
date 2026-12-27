# Loom walkthrough script (about 7 minutes)

Before recording: open the hosted app once so it is awake, zoom the browser to
100%, close other tabs, and have the repo open in a second tab. Pick a trip
where the weather is actually doing something that day (check a radar map for
a front or snow band and route across it), so the routes differ.

---

## 0:00 – 0:30 · Intro

> "Hi, I'm Ali. This is my Weather-Aware Truck Routing app for the full-stack
> assessment. It's React and TypeScript on the front, Django REST Framework on
> the back. A driver enters a trip and a load, and the app recommends the
> safest of three routes using the forecast at the time the truck reaches each
> point. I'll demo it first, then walk through the logic and the code."

## 0:30 – 2:30 · Demo: plan a trip

*On screen: the app. Type the origin slowly so the suggestions show.*

> "Origin and destination have autocomplete. I'll set departure for this
> evening, a load of 35,000 pounds, and sample the weather every 25 miles."

*Click **Find safest route**.*

> "The backend asks the routing API for three options, places a checkpoint
> every 25 miles, works out the truck's ETA at each checkpoint, and pulls the
> forecast for that place at that time. So a checkpoint 300 miles out is
> scored against the weather five or six hours from now, not the weather now."

*Point at the recommendation banner and the three cards.*

> "It recommends Route __ and tells me why in one line: here it has the fewest
> Severe miles. Each card shows time, distance, arrival, a bar of miles by risk
> level, Severe and High miles, and the average risk. The fastest route is
> tagged separately, so I can see when the safest one isn't the fastest."

*Click another route card, then a checkpoint on the map.*

> "Selecting a route colours its line by risk and lists its checkpoints.
> Clicking one shows the ETA, wind with gusts, rain and snow rates, the level
> for each, and the reason for the overall level."

## 2:30 – 3:30 · Demo: load rules

*Change the load to 44,000 and re-run (or pick a route with 35–54 mph wind).*

> "Load weight changes the result. The brief says 35 to 44 mile-an-hour wind
> with more than 40,000 pounds is Severe, and 45 to 54 with more than 30,000 is
> No Travel. With the heavier load these checkpoints move up a level, the
> popup names the load rule that fired, and the recommendation can change."

*If nothing changes with today's weather, say so and open "How risk is scored"
in the sidebar to show the table and rules instead.*

## 3:30 – 4:30 · Demo: heatmap and slider

*Drag the slider, then press play. Switch Risk → Wind → Snow.*

> "This is the corridor heatmap: forecast risk for about 45 miles either side
> of the routes. The slider runs from departure to plus 48 hours, and play
> animates it. I can switch between combined risk, wind, rain and snow. The
> white dot is where the truck would be on the selected route at that time, so
> I can see whether I'd be driving into the weather or behind it."

> "For smoothness, the backend sends a small grid of scores once, and the
> browser paints it to a canvas that Leaflet stretches over the map. Moving
> the slider only repaints that canvas and blends between hours, so there are
> no new network calls while scrubbing."

## 4:30 – 6:15 · Code tour

*Switch to the repo. Open each file briefly.*

> "`planner/risk.py` holds the risk table and load rules as data, with pure
> functions. Every boundary in the table has a test."

> "`services/checkpoints.py` places checkpoints and ETAs.
> `services/recommendation.py` sorts by the brief's order: Severe miles, High
> miles, average risk, then travel time. I compare No Travel miles first,
> because a route you shouldn't drive must not win on a tie-break."

> "`services/route_options.py`: the routing API often returns fewer than three
> alternatives, so I add routes through offset via-points and filter out
> near-duplicates, big detours, and routes that double back."

> "`clients/` wraps OSRM, Open-Meteo and Photon. Weather points are batched,
> de-duplicated and cached, so a three-route plan is a handful of HTTP calls.
> Views are thin: validate, call a service, shape JSON."

*Run `pytest` in a terminal (or show the CI tab).*

> "126 backend tests at 99% coverage and 49 frontend tests run without
> network, with ruff, mypy and ESLint, all wired into GitHub Actions."

## 6:15 – 7:00 · Assumptions and close

> "A few choices worth calling out. Wind uses sustained speed, with gusts
> shown; that's one setting to flip. Drive times come from OSRM's public
> profile, and truck restrictions and rest breaks aren't modelled. Everything
> runs on free APIs with no keys, deployed as a single Docker service on
> Render, so the first load after idle can take a minute. The README covers
> setup, the logic and these limits. Thanks for watching."

---

## Recording tips

- Keep the cursor still while talking; move it only to point.
- If the weather is calm everywhere and all routes are Low, say so: "today
  it's quiet, so the tie-break falls to travel time" and lean on the load-rule
  and heatmap sections. A winter front across the Plains or Great Lakes
  usually gives a good demo.
- Loom's free plan limits recording length; this script is paced to finish
  well inside the 5–10 minutes the brief asks for.
