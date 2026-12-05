SolarOPT: Robust, Explainable Solar Panel Orientation
Team 021: Prajval Manivannan, Owen Sigg, Rocco Garcia, Akshaya Arun,
Jessica Osborne, Khoa Nguyen

DESCRIPTION
-----------
SolarOPT recommends the tilt and compass direction (azimuth) for a fixed solar
panel at a given location. It picks the orientation that does well across many
real weather years, not just one "typical" year, and it shows why.

The package has two parts:

1. A Python pipeline (CODE/pipeline). It downloads hourly NREL NSRDB weather
   for a location and set of years, cleans it, and runs a pvlib physical model
   (Perez-Driesse transposition, SAPM cell temperature, PVWatts DC and inverter)
   over 361 orientations: tilt 0-90 deg in 5 deg steps and azimuth 90-270 deg in
   10 deg steps. That gives annual AC energy for each orientation and year. The
   optimizer chooses on the earlier (training) years using
   score = mean - lambda * std, then reports performance on later held-out years
   and compares against two rules of thumb (tilt = latitude facing south, and
   the best single-year choice). The result is exported as a JSON bundle.

2. A React web dashboard (CODE/web). It loads the JSON bundles and shows a
   location map, the recommended configuration and summary cards, a
   tilt x azimuth energy heatmap, energy by year, a baseline comparison, a
   risk slider (lambda) that re-ranks configurations live, and a 3D view of
   the sun path hitting the panel among nearby buildings (OpenStreetMap).

Precomputed bundles for Miami FL, Denver CO and Phoenix AZ are included, so the
dashboard runs with no API key and no Python. CODE/experiments has the scripts
and result tables (E1-E5) behind the evaluation in our report.

INSTALLATION
------------
Requirements: Node.js 20.19+ or 22.12+ with npm (dashboard). Python 3.12+ (pipeline only).

Dashboard:
    cd CODE/web
    npm install 
    (Run: "npm audit fix" if an error occurs)

Pipeline (optional, only needed to model new locations):
    cd CODE
    python -m venv .venv
    .venv\Scripts\activate          (Windows)
    source .venv/bin/activate       (macOS/Linux)
    pip install -r requirements.txt

    Copy .env.example to .env and fill in a free NREL API key and the email
    you registered with (https://developer.nrel.gov/signup/). The key is only
    used to download NSRDB weather and is never printed or saved elsewhere.

EXECUTION
---------
Demo: dashboard (no API key needed)
    cd CODE/web
    npm run dev
    Open the URL it prints (default http://localhost:5173).
    Pick Miami, Denver or Phoenix from the location selector. Move the risk
    slider to see how the recommendation shifts between "highest average" and
    "most consistent", hover the heatmap to compare orientations, and use the
    Date/Time sliders (or "Play day") in the 3D view to move the sun. Click a
    roof to place the panel there.
