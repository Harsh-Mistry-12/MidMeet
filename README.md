# MidMeet — Let's Meet Somewhere

A free, community-friendly web app that helps groups of 2 to 30+ people (friends, dates, coworkers, or explorers) find the **fairest meeting spot** tailored to what they actually want to do.

## Features
- **Fair Middle-Ground Math:** Choose between **Balanced**, **Min Total Travel** (geometric median), or **Protect Farthest** (minimax) so nobody gets stuck with an unfair commute.
- **Any Agenda / Vibe:** Presets for *Hangout & Talk*, *Good Food*, *Date Night*, *Play & Fun*, *Work & Pro Meet*, *Explore New*, plus custom keyword search.
- **Zero-Cost Stack:** Powered by FastAPI + Leaflet + OpenStreetMap (Nominatim & Overpass). No paid API keys required.
- **Shareable Group Rooms:** Generate a room link (`/?room=...`) so friends can add their locations and vote on spots.

## Run Locally
```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```
Then open `http://127.0.0.1:8000`.

## Optional Google Places API
Out of the box, the app uses free OpenStreetMap (Overpass + Nominatim + Photon) with zero keys required.
If you want Google Places ratings, live open/closed status, and rich venue coverage, create a `.env` file with:
```env
GOOGLE_MAPS_API_KEY=your_api_key_here
```

## Run Tests
```bash
python -m unittest discover -s tests -v
```
