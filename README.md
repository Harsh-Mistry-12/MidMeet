# MidMeet — Let's Meet Somewhere

An open-source, community-friendly web app that helps groups of 2 to 30+ people (friends, dates, coworkers, or explorers) find the **fairest meeting spot** tailored to what they actually want to do.

> **Developed by [Harsh Mistry](https://mistry-harsh.vercel.app/)** · **Community Project:** MidMeet is 100% open source and built for the community. Anyone is welcome to explore, fork, suggest ideas, report bugs, and contribute pull requests!

## Features
- **Fair Middle-Ground Math:** Choose between **Balanced**, **Shortest Total** (geometric median), or **Protect Farthest** (minimax) so nobody gets stuck with an unfair commute.
- **Effortless Onboarding & Live Sync:** Prompts first-time visitors and friends joining via link for their name and default current location, with instant real-time map & vote sync via Server-Sent Events (SSE).
- **Room Controls & Ownership:** Each friend manages only their own pin in a room, live **Top Votes** leaderboard updates across all devices, and the room creator can close the room anytime (rooms also auto-expire after 1 day of inactivity).
- **Mobile-Ready UI:** Dedicated **Plan / Map / Spots** navigation bar on phones with accidental pin-drag confirmation.
- **Any Agenda / Vibe & Filters:** Presets for *Hangout & Talk*, *Good Food*, *Date Night*, *Play & Fun*, *Work & Pro Meet*, *Explore New*, plus budget, open-now, seating, ambience, and custom keyword search.
- **Zero-Cost Open-Source Stack:** Powered by FastAPI + SQLite + Leaflet + OpenStreetMap (Overpass, Nominatim & Photon). **No paid API keys required.**

## Run Locally (Zero API Keys Required)
```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```
Then open `http://127.0.0.1:8000`.

Out of the box, the app runs completely free using OpenStreetMap with **zero API keys** — no personal or maintainer keys are shipped in this repository.

## Optional: Bring Your Own Google Places / Maps Key
If you want Google Places ratings, live open/closed status, and Google Maps rendering in your own deployment:
1. Copy `.env.example` to `.env` (already listed in `.gitignore` so your keys stay private).
2. Add your own restricted keys:
```env
GOOGLE_MAPS_BROWSER_KEY=your_restricted_browser_key
GOOGLE_PLACES_API_KEY=your_server_places_key
```
Never commit `.env` or share private API keys in pull requests.

## Contributing
Contributions of all kinds are welcome — UI/UX improvements, bug fixes, tests, docs, or new features!
1. Fork the repository and create a new branch (`git checkout -b feat/your-idea`).
2. Make your changes and run the test suite:
   ```bash
   python -m unittest discover -s tests -v
   ```
3. Ensure `.env` and `data/` remain untracked, then open a Pull Request describing your changes.

## Repo Owner
- **Harsh Mistry** — Portfolio: [https://mistry-harsh.vercel.app/](https://mistry-harsh.vercel.app/)

## License
Licensed under the [MIT License](LICENSE).
