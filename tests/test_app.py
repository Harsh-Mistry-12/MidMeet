"""Unit and API tests for Let's Meet Somewhere."""

from __future__ import annotations

import asyncio
import tempfile
import time
import unittest
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from app.geo import (
    GeoPoint,
    compute_fair_center,
    evaluate_location,
    geometric_median,
    haversine_km,
    minimax_center,
)
from app.main import RoomBroadcaster, create_app
from app.osm import (
    OSMClient,
    filter_places_for_vibe,
    parse_google_places,
    parse_nominatim_pois,
    parse_overpass_elements,
    parse_photon_pois,
)
from app.store import RoomStore
from app.vibes import build_overpass_query, get_search_terms, sanitize_keyword


class FakeOSMClient:
    """Deterministic async mock for OSMClient in API tests."""

    def __init__(self, places_by_call: list[list[dict]] | None = None) -> None:
        self.places_by_call = list(places_by_call or [])
        self.calls: list[dict] = []

    async def geocode_search(self, query: str, limit: int = 5) -> list[dict]:
        return [
            {
                "label": f"{query}, Demo City",
                "display_name": f"{query}, Demo City, Country",
                "lat": 12.9716,
                "lon": 77.5946,
                "type": "suburb",
            }
        ][:limit]

    async def reverse_geocode(self, lat: float, lon: float) -> str:
        return "Central District, Demo City"

    async def lookup_place_name(self, place_id: str) -> str:
        if place_id == "ChIJold123JfTA":
            return "Sarthi Parlour - Amul Parlour"
        return ""

    async def fetch_places(
        self,
        lat: float,
        lon: float,
        radius_m: int,
        vibe_id: str = "talk",
        custom_query: str = "",
        preferences: dict | None = None,
    ) -> list[dict]:
        self.calls.append(
            {
                "lat": lat,
                "lon": lon,
                "radius_m": radius_m,
                "vibe_id": vibe_id,
                "custom_query": custom_query,
                "preferences": preferences or {},
            }
        )
        if self.places_by_call:
            return self.places_by_call.pop(0)
        return [
            {
                "id": "node-101",
                "name": "Third Wave Roasters",
                "category": "Cafe",
                "lat": lat + 0.002,
                "lon": lon + 0.002,
                "address": "12 Church St",
                "opening_hours": "08:00-23:00",
                "website": "https://example.com",
                "highlights": ["Coffee", "Wi-Fi", "Outdoor seating"],
                "metadata_bonus": 6.5,
                "osm_url": "https://www.openstreetmap.org/node/101",
            },
            {
                "id": "way-202",
                "name": "Cubbon Park Gazebo",
                "category": "Park",
                "lat": lat - 0.015,
                "lon": lon - 0.015,
                "address": "",
                "opening_hours": "",
                "website": "",
                "highlights": [],
                "metadata_bonus": 0.0,
                "osm_url": "https://www.openstreetmap.org/way/202",
            },
        ]


class GeoTests(unittest.TestCase):
    def test_haversine_zero_and_known(self) -> None:
        self.assertAlmostEqual(haversine_km(12.97, 77.59, 12.97, 77.59), 0.0, places=6)
        dist = haversine_km(0.0, 0.0, 0.0, 1.0)
        self.assertGreater(dist, 110.0)
        self.assertLess(dist, 112.0)

    def test_geometric_median_outlier_resistance(self) -> None:
        # 4 friends clustered around (12.97, 77.59) and 1 far outlier
        pts = [
            GeoPoint(12.970, 77.590, "A"),
            GeoPoint(12.972, 77.591, "B"),
            GeoPoint(12.969, 77.592, "C"),
            GeoPoint(12.971, 77.589, "D"),
            GeoPoint(13.200, 77.800, "Outlier"),
        ]
        gm_lat, gm_lon = geometric_median(pts)
        mm_lat, mm_lon = minimax_center(pts)

        # Geometric median stays close to the cluster of 4
        self.assertLess(haversine_km(gm_lat, gm_lon, 12.9705, 77.5905), 1.5)
        # Minimax moves toward the outlier to cut the outlier's max commute
        gm_max = max(haversine_km(gm_lat, gm_lon, p.lat, p.lon) for p in pts)
        mm_max = max(haversine_km(mm_lat, mm_lon, p.lat, p.lon) for p in pts)
        self.assertLess(mm_max, gm_max)

    def test_compute_fair_center_and_evaluate(self) -> None:
        pts = [
            GeoPoint(12.9784, 77.6408, "A", id="a", color="#ef4444"),
            GeoPoint(12.9352, 77.6245, "B", id="b", color="#3b82f6"),
            GeoPoint(13.0031, 77.5643, "C", id="c", color="#10b981"),
        ]
        clat, clon = compute_fair_center(pts, mode="balanced")
        metrics = evaluate_location(clat, clon, clat, clon, pts, mode="balanced")
        self.assertGreaterEqual(metrics["fairness_score"], 70)
        self.assertEqual(len(metrics["per_person"]), 3)
        self.assertAlmostEqual(metrics["center_offset_km"], 0.0, places=2)
        self.assertEqual(metrics["distance_mode"], "straight")

    def test_evaluate_location_uses_route_legs_and_fallbacks(self) -> None:
        pts = [
            GeoPoint(23.020, 72.570, "A", id="a"),
            GeoPoint(23.030, 72.580, "B", id="b"),
        ]
        routed = evaluate_location(
            23.025,
            72.575,
            23.025,
            72.575,
            pts,
            route_legs=[(4.2, 11.4), (6.8, 17.6)],
        )
        self.assertEqual(routed["distance_mode"], "route")
        self.assertEqual(routed["avg_km"], 5.5)
        self.assertEqual(routed["max_km"], 6.8)
        self.assertEqual(routed["spread_km"], 2.6)
        self.assertEqual(routed["per_person"][0]["distance_km"], 4.2)
        self.assertEqual(routed["per_person"][0]["eta_min"], 11)
        self.assertEqual(routed["per_person"][0]["distance_source"], "route")
        self.assertEqual(routed["per_person"][1]["eta_min"], 18)

        partial = evaluate_location(
            23.025,
            72.575,
            23.025,
            72.575,
            pts,
            route_legs=[(4.2, 11.4), (None, None)],
        )
        self.assertEqual(partial["distance_mode"], "straight")
        self.assertEqual(partial["per_person"][0]["distance_source"], "route")
        self.assertEqual(partial["per_person"][1]["distance_source"], "straight")


class VibeAndOsmTests(unittest.TestCase):
    def test_sanitize_and_overpass_query(self) -> None:
        safe = sanitize_keyword('boba"; drop table; [out:xml]')
        self.assertNotIn('"', safe)
        self.assertNotIn(";", safe)
        ql = build_overpass_query(12.97, 77.59, 3000, vibe_id="talk", custom_query="boba tea!")
        self.assertIn("out center tags", ql)
        self.assertIn("boba\\ tea", ql)

    def test_parse_overpass_dedupe_and_way_center(self) -> None:
        elements = [
            {"type": "node", "id": 1, "lat": 12.97, "lon": 77.59, "tags": {"name": "Bean Barn", "amenity": "cafe", "internet_access": "wlan"}},
            {"type": "node", "id": 2, "lat": 12.9701, "lon": 77.5901, "tags": {"name": "Bean Barn", "amenity": "cafe"}},
            {"type": "way", "id": 3, "center": {"lat": 12.98, "lon": 77.60}, "tags": {"name": "Central Park", "leisure": "park"}},
            {"type": "node", "id": 4, "lat": 12.99, "lon": 77.61, "tags": {"amenity": "cafe"}},
        ]
        parsed = parse_overpass_elements(elements)
        self.assertEqual(len(parsed), 2)
        self.assertEqual(parsed[0]["highlights"], ["Wi-Fi"])
        self.assertEqual(parsed[1]["category"], "Park")

    def test_parse_nominatim_photon_and_google(self) -> None:
        nom_rows = [
            {
                "osm_type": "node",
                "osm_id": 10,
                "category": "amenity",
                "type": "cafe",
                "name": "Shiva's Cafe",
                "lat": "23.193",
                "lon": "72.629",
                "address": {"road": "Infocity", "city": "Gandhinagar"},
                "extratags": {"internet_access": "wlan"},
            },
            {
                "osm_type": "way",
                "osm_id": 11,
                "category": "highway",
                "type": "residential",
                "name": "Road 6",
                "lat": "23.194",
                "lon": "72.630",
            },
        ]
        nom_places = parse_nominatim_pois(nom_rows, 23.192, 72.628, 3000)
        self.assertEqual(len(nom_places), 1)
        self.assertEqual(nom_places[0]["name"], "Shiva's Cafe")

        pho_feats = [
            {
                "geometry": {"coordinates": [72.631, 23.195]},
                "properties": {"osm_type": "N", "osm_id": 20, "osm_key": "tourism", "osm_value": "hotel", "name": "Grand Hotel"},
            },
            {
                "geometry": {"coordinates": [72.632, 23.195]},
                "properties": {"osm_type": "W", "osm_id": 21, "osm_key": "highway", "osm_value": "primary", "name": "Highway 1"},
            },
        ]
        pho_places = parse_photon_pois(pho_feats, 23.192, 72.628, 3000)
        self.assertEqual(len(pho_places), 1)
        self.assertEqual(pho_places[0]["category"], "Hotel")

        google_items = [
            {
                "id": "abc123",
                "displayName": {"text": "Blue Tokai Coffee"},
                "primaryTypeDisplayName": {"text": "Cafe"},
                "location": {"latitude": 23.193, "longitude": 72.629},
                "formattedAddress": "Infocity, Gandhinagar",
                "rating": 4.6,
                "userRatingCount": 320,
                "currentOpeningHours": {"openNow": True},
                "googleMapsUri": "https://maps.google.com/?cid=1",
            }
        ]
        g_places = parse_google_places(google_items)
        self.assertEqual(len(g_places), 1)
        self.assertIn("⭐ 4.6 (320)", g_places[0]["highlights"])
        self.assertEqual(g_places[0]["source"], "google")

    def test_osm_client_fallback_when_overpass_times_out(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            url = str(request.url)
            if "overpass-api.de" in url:
                raise httpx.ReadTimeout("", request=request)
            if "nominatim.openstreetmap.org" in url:
                return httpx.Response(
                    200,
                    json=[
                        {
                            "osm_type": "node",
                            "osm_id": 55,
                            "category": "amenity",
                            "type": "cafe",
                            "name": "Fallback Cafe",
                            "lat": "23.193",
                            "lon": "72.629",
                            "address": {"city": "Gandhinagar"},
                            "extratags": {},
                        }
                    ],
                )
            if "photon.komoot.io" in url:
                return httpx.Response(200, json={"features": []})
            return httpx.Response(404)

        async def run() -> list[dict]:
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
                client = OSMClient(http_client=http_client, google_api_key="")
                return await client.fetch_places(23.192, 72.628, 1800, vibe_id="date")

        places = asyncio.run(run())
        self.assertEqual(len(places), 1)
        self.assertEqual(places[0]["name"], "Fallback Cafe")

    def test_google_places_client_when_key_configured(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            if "places.googleapis.com" in str(request.url):
                return httpx.Response(
                    200,
                    json={
                        "places": [
                            {
                                "id": "g1",
                                "displayName": {"text": "Taj Skyline"},
                                "primaryTypeDisplayName": {"text": "Hotel"},
                                "location": {"latitude": 23.193, "longitude": 72.629},
                                "formattedAddress": "Gandhinagar",
                                "rating": 4.7,
                                "userRatingCount": 900,
                            }
                        ]
                    },
                )
            return httpx.Response(500)

        async def run() -> list[dict]:
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
                client = OSMClient(http_client=http_client, google_api_key="test-key")
                return await client.fetch_places(23.192, 72.628, 2500, vibe_id="food")

        places = asyncio.run(run())
        self.assertEqual(len(places), 1)
        self.assertEqual(places[0]["name"], "Taj Skyline")

    def test_google_places_preferences_and_no_osm_fallback(self) -> None:
        seen_urls: list[str] = []
        captured_bodies: list[dict] = []

        def handler(request: httpx.Request) -> httpx.Response:
            import json as _json

            url = str(request.url)
            seen_urls.append(url)
            if "places.googleapis.com" in url:
                body = _json.loads(request.content.decode("utf-8"))
                captured_bodies.append(body)
                if "empty" in body.get("textQuery", ""):
                    return httpx.Response(200, json={"places": []})
                return httpx.Response(
                    200,
                    json={
                        "places": [
                            {
                                "id": "g-pref-1",
                                "displayName": {"text": "Garden Bistro"},
                                "primaryTypeDisplayName": {"text": "Restaurant"},
                                "location": {"latitude": 23.193, "longitude": 72.629},
                                "formattedAddress": "SG Highway, Ahmedabad",
                                "rating": 4.5,
                                "userRatingCount": 210,
                                "priceLevel": "PRICE_LEVEL_MODERATE",
                                "outdoorSeating": True,
                                "goodForGroups": True,
                                "currentOpeningHours": {"openNow": True},
                            }
                        ]
                    },
                )
            raise AssertionError(f"Unexpected non-Google request: {url}")

        async def run() -> tuple[list[dict], list[dict], list[dict]]:
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
                client = OSMClient(http_client=http_client, google_api_key="test-key")
                p1 = await client.fetch_places(
                    23.192,
                    72.628,
                    2500,
                    vibe_id="food",
                    preferences={
                        "budget": "moderate",
                        "place_types": ["rooftop"],
                        "seating": ["outdoor", "group_tables"],
                        "ambience": ["aesthetic"],
                        "occasion": "birthday",
                        "open_now": True,
                    },
                )
                geo = await client.geocode_search("Indiranagar", limit=3)
                p_empty = await client.fetch_places(23.192, 72.628, 2500, custom_query="empty")
                return p1, geo, p_empty

        p1, geo, p_empty = asyncio.run(run())
        self.assertEqual(len(p1), 1)
        self.assertIn("Outdoor seating", p1[0]["highlights"])
        self.assertIn("$$ Moderate", p1[0]["highlights"])
        self.assertEqual(captured_bodies[0]["priceLevels"], ["PRICE_LEVEL_MODERATE"])
        self.assertTrue(captured_bodies[0]["openNow"])
        self.assertIn("rectangle", captured_bodies[0]["locationRestriction"])
        self.assertNotIn("locationBias", captured_bodies[0])
        self.assertIn("rooftop", captured_bodies[0]["textQuery"])
        self.assertIn("birthday", captured_bodies[0]["textQuery"])
        self.assertEqual(len(geo), 1)
        self.assertEqual(p_empty, [])
        self.assertTrue(all("places.googleapis.com" in u for u in seen_urls))

    def test_google_places_rejects_faraway_us_results_when_in_india(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            if "places.googleapis.com" in str(request.url):
                return httpx.Response(
                    200,
                    json={
                        "places": [
                            {
                                "id": "us-far-1",
                                "displayName": {"text": "Los Angeles Cafe"},
                                "primaryTypeDisplayName": {"text": "Cafe"},
                                "location": {"latitude": 34.0522, "longitude": -118.2437},
                                "formattedAddress": "Los Angeles, CA, USA",
                            }
                        ]
                    },
                )
            return httpx.Response(500)

        async def run() -> list[dict]:
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
                client = OSMClient(http_client=http_client, google_api_key="test-key")
                return await client.fetch_places(
                    23.0225,
                    72.5714,
                    3000,
                    vibe_id="talk",
                    preferences={"place_types": ["cafe"], "ambience": ["aesthetic"]},
                )

        places = asyncio.run(run())
        self.assertEqual(places, [])

    def test_lookup_place_name_for_google_and_osm(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            url = str(request.url)
            if "places.googleapis.com/v1/places/ChIJabcJfTA" in url:
                return httpx.Response(200, json={"displayName": {"text": "Sarthi Parlour"}})
            if "nominatim.openstreetmap.org/lookup" in url:
                return httpx.Response(200, json=[{"name": "Third Wave Roasters"}])
            return httpx.Response(404)

        async def run() -> tuple[str, str]:
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
                g_client = OSMClient(http_client=http_client, google_api_key="test-key")
                o_client = OSMClient(http_client=http_client, google_api_key="")
                return (
                    await g_client.lookup_place_name("ChIJabcJfTA"),
                    await o_client.lookup_place_name("node-101"),
                )

        g_name, o_name = asyncio.run(run())
        self.assertEqual(g_name, "Sarthi Parlour")
        self.assertEqual(o_name, "Third Wave Roasters")

    def test_play_vibe_surfaces_games_and_cinemas_excludes_party_plots(self) -> None:
        ql = build_overpass_query(23.0225, 72.5714, 3000, vibe_id="play")
        self.assertIn('["leisure"="bowling_alley"]', ql)
        self.assertIn('["amenity"="cinema"]', ql)
        self.assertIn('["sport"="karting"]', ql)
        self.assertIn('["sport"="cricket"]', ql)
        self.assertNotIn('["leisure"="park"]', ql)

        terms = get_search_terms("play")
        for expected in ("bowling", "go karting", "box cricket", "indoor games", "cinema"):
            self.assertIn(expected, terms)

        osm_candidates = [
            {"id": "n-1", "name": "Shagun Party Plot", "category": "Park", "lat": 23.02, "lon": 72.57},
            {"id": "n-2", "name": "Royal Party Lawn", "category": "Events Venue", "lat": 23.021, "lon": 72.571},
            {"id": "n-3", "name": "Celebration Banquet Hall", "category": "Banquet Hall", "lat": 23.022, "lon": 72.572},
            {"id": "n-4", "name": "Parimal Garden", "category": "Park", "lat": 23.023, "lon": 72.573},
            {"id": "n-5", "name": "Strike Zone Bowling", "category": "Bowling Alley", "lat": 23.024, "lon": 72.574},
            {"id": "n-6", "name": "Apex Go Karting Track", "category": "Karting", "lat": 23.025, "lon": 72.575},
            {"id": "n-7", "name": "Turf Box Cricket Arena", "category": "Sports Centre", "lat": 23.026, "lon": 72.576},
            {"id": "n-8", "name": "FunCity Indoor Games", "category": "Amusement Arcade", "lat": 23.027, "lon": 72.577},
            {"id": "n-9", "name": "PVR Acropolis Cinema", "category": "Cinema", "lat": 23.028, "lon": 72.578},
            {"id": "n-10", "name": "Bounce Trampoline Park", "category": "Trampoline Park", "lat": 23.029, "lon": 72.579},
        ]
        filtered = filter_places_for_vibe(osm_candidates, vibe_id="play")
        names = [p["name"] for p in filtered]
        self.assertEqual(
            names,
            [
                "Strike Zone Bowling",
                "Apex Go Karting Track",
                "Turf Box Cricket Arena",
                "FunCity Indoor Games",
                "PVR Acropolis Cinema",
                "Bounce Trampoline Park",
            ],
        )

        # Party plots remain excluded even when Google Places returns wedding/event venues or parks
        captured_nearby: list[dict] = []
        captured_text: list[dict] = []

        def handler(request: httpx.Request) -> httpx.Response:
            import json as _json

            url = str(request.url)
            if "places:searchNearby" in url:
                captured_nearby.append(_json.loads(request.content.decode("utf-8")))
                return httpx.Response(
                    200,
                    json={
                        "places": [
                            {
                                "id": "gp-party",
                                "displayName": {"text": "Greenwood Party Plot"},
                                "primaryTypeDisplayName": {"text": "Event Venue"},
                                "types": ["event_venue", "wedding_venue"],
                                "location": {"latitude": 23.023, "longitude": 72.572},
                            },
                            {
                                "id": "gp-park",
                                "displayName": {"text": "City Central Park"},
                                "primaryTypeDisplayName": {"text": "Park"},
                                "types": ["park"],
                                "location": {"latitude": 23.024, "longitude": 72.573},
                            },
                            {
                                "id": "gp-cine",
                                "displayName": {"text": "Cinepolis Alpha One"},
                                "primaryTypeDisplayName": {"text": "Movie Theater"},
                                "types": ["movie_theater"],
                                "location": {"latitude": 23.025, "longitude": 72.574},
                            },
                        ]
                    },
                )
            if "places:searchText" in url:
                captured_text.append(_json.loads(request.content.decode("utf-8")))
                return httpx.Response(
                    200,
                    json={
                        "places": [
                            {
                                "id": "gp-kart",
                                "displayName": {"text": "Erda's Speedway Go Karting"},
                                "primaryTypeDisplayName": {"text": "Amusement Center"},
                                "types": ["amusement_center"],
                                "location": {"latitude": 23.026, "longitude": 72.575},
                            },
                            {
                                "id": "gp-box",
                                "displayName": {"text": "Sixer Box Cricket"},
                                "primaryTypeDisplayName": {"text": "Sports Complex"},
                                "types": ["sports_complex"],
                                "location": {"latitude": 23.027, "longitude": 72.576},
                            },
                        ]
                    },
                )
            return httpx.Response(404)

        async def run() -> list[dict]:
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
                client = OSMClient(http_client=http_client, google_api_key="test-key")
                return await client.fetch_places(23.0225, 72.5714, 3000, vibe_id="play")

        google_results = asyncio.run(run())
        self.assertEqual(
            [p["name"] for p in google_results],
            ["Cinepolis Alpha One", "Erda's Speedway Go Karting", "Sixer Box Cricket"],
        )
        self.assertIn("wedding_venue", captured_nearby[0]["excludedTypes"])
        self.assertIn("go karting", captured_text[0]["textQuery"])
        self.assertIn("box cricket", captured_text[0]["textQuery"])

    def test_osm_client_fetch_route_matrix(self) -> None:
        seen_urls: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen_urls.append(str(request.url))
            return httpx.Response(
                200,
                json={
                    "code": "Ok",
                    "distances": [[2450.0, 5100.0], [3200.0, None]],
                    "durations": [[420.0, 780.0], [540.0, None]],
                },
            )

        async def run() -> list[list[tuple[float | None, float | None]]] | None:
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
                client = OSMClient(http_client=http_client, google_api_key="")
                return await client.fetch_route_matrix(
                    origins=[(23.02, 72.57), (23.03, 72.58)],
                    destinations=[(23.025, 72.575), (23.035, 72.585)],
                )

        matrix = asyncio.run(run())
        assert matrix is not None
        self.assertIn("router.project-osrm.org/table/v1/driving/72.57000,23.02000;72.58000,23.03000", seen_urls[0])
        self.assertAlmostEqual(matrix[0][0][0], 2.45, places=2)
        self.assertAlmostEqual(matrix[0][0][1], 7.0, places=2)
        self.assertEqual(matrix[1][1], (None, None))

        def failing_handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(503)

        async def run_fail() -> list[list[tuple[float | None, float | None]]] | None:
            async with httpx.AsyncClient(transport=httpx.MockTransport(failing_handler)) as http_client:
                client = OSMClient(http_client=http_client, google_api_key="")
                return await client.fetch_route_matrix(
                    origins=[(23.02, 72.57)],
                    destinations=[(23.025, 72.575)],
                )

        self.assertIsNone(asyncio.run(run_fail()))


class RoomStoreAndApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test_rooms.db"
        self.store = RoomStore(self.db_path)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_room_store_lifecycle(self) -> None:
        room = self.store.create_room(
            title="Friday Bowling",
            vibe_id="play",
            participants=[{"name": "Maya", "label": "North", "lat": 12.98, "lon": 77.59}],
        )
        rid = room["id"]
        self.assertEqual(len(room["participants"]), 1)

        room = self.store.add_participant(rid, "Rohan", "South", 12.92, 77.60, participant_id="p-rohan")
        assert room is not None
        self.assertEqual(len(room["participants"]), 2)

        updated = self.store.update_participant(rid, "p-rohan", label="Indiranagar", lat=12.978, lon=77.641)
        assert updated is not None
        rohan = [p for p in updated["participants"] if p["id"] == "p-rohan"][0]
        self.assertEqual(rohan["label"], "Indiranagar")
        self.assertAlmostEqual(rohan["lat"], 12.978, places=3)
        self.assertIsNone(self.store.update_participant(rid, "missing-pid", label="Nowhere"))

        votes = self.store.toggle_vote(rid, "node-101", "Maya", place_name="Third Wave Roasters")
        self.assertEqual(votes, {"node-101": ["Maya"]})
        room_with_vote = self.store.get_room(rid)
        assert room_with_vote is not None
        self.assertEqual(room_with_vote["vote_places"], {"node-101": "Third Wave Roasters"})
        votes = self.store.toggle_vote(rid, "node-101", "Maya")
        self.assertEqual(votes, {})

        pid = room["participants"][0]["id"]
        room = self.store.remove_participant(rid, pid)
        assert room is not None
        self.assertEqual(len(room["participants"]), 1)

        sample_discovery = {"center": {"lat": 12.95, "lon": 77.6, "label": "Center"}, "places": [{"id": "node-101", "name": "Third Wave Roasters"}]}
        self.assertIsNone(room["discovery"])
        disc_room = self.store.set_room_discovery(rid, sample_discovery, custom_query="coffee", vibe_id="talk")
        assert disc_room is not None
        self.assertEqual(disc_room["discovery"], sample_discovery)
        self.assertEqual(disc_room["custom_query"], "coffee")
        self.assertIsNone(self.store.set_room_discovery("missing-room", sample_discovery))

    def test_api_endpoints_and_radius_widening(self) -> None:
        sparse_first = [
            {
                "id": "node-1",
                "name": "Closer Spot",
                "category": "Cafe",
                "lat": 12.971,
                "lon": 77.595,
                "address": "",
                "opening_hours": "",
                "website": "",
                "highlights": [],
                "metadata_bonus": 2.0,
                "osm_url": "https://www.openstreetmap.org/node/1",
            }
        ]
        wider_second = sparse_first + [
            {
                "id": f"node-{i}",
                "name": f"Spot {i}",
                "category": "Cafe",
                "lat": 12.971 + i * 0.002,
                "lon": 77.595 + i * 0.002,
                "address": "",
                "opening_hours": "",
                "website": "",
                "highlights": [],
                "metadata_bonus": 0.0,
                "osm_url": f"https://www.openstreetmap.org/node/{i}",
            }
            for i in range(2, 6)
        ]
        fake_osm = FakeOSMClient(places_by_call=[sparse_first, wider_second])
        app = create_app(osm_client=fake_osm, store=self.store, support_url="")
        client = TestClient(app)

        self.assertEqual(client.get("/").status_code, 200)
        self.assertEqual(client.get("/api/health").json(), {"status": "ok", "places_provider": "osm"})
        self.assertEqual(
            client.get("/api/config").json(),
            {"map_provider": "osm", "google_maps_api_key": "", "support_url": ""},
        )
        vibes_payload = client.get("/api/vibes").json()
        self.assertGreaterEqual(len(vibes_payload["vibes"]), 6)
        self.assertIn("budgets", vibes_payload["preferences"])
        self.assertIn("seating", vibes_payload["preferences"])
        self.assertIn("ambience", vibes_payload["preferences"])
        self.assertIn("occasions", vibes_payload["preferences"])

        discover_resp = client.post(
            "/api/discover",
            json={
                "participants": [
                    {"name": "A", "lat": 12.98, "lon": 77.64},
                    {"name": "B", "lat": 12.93, "lon": 77.56},
                ],
                "vibe_id": "talk",
                "fairness_mode": "balanced",
                "preferences": {
                    "budget": "moderate",
                    "place_types": ["cafe"],
                    "seating": ["outdoor"],
                    "ambience": ["quiet"],
                    "occasion": "casual",
                    "open_now": True,
                },
            },
        )
        self.assertEqual(discover_resp.status_code, 200)
        body = discover_resp.json()
        self.assertEqual(len(fake_osm.calls), 2)
        self.assertEqual(fake_osm.calls[0]["preferences"]["budget"], "moderate")
        self.assertGreater(body["search_radius_m"], fake_osm.calls[0]["radius_m"])
        self.assertEqual(len(body["places"]), 5)
        self.assertEqual(body["center"]["label"], "Central District, Demo City")

        # Room API flow with preferences persistence
        r_create = client.post(
            "/api/rooms",
            json={
                "title": "Team Coffee",
                "vibe_id": "pro",
                "preferences": {"budget": "inexpensive", "seating": ["wifi_work"]},
                "participants": [{"name": "Elena", "lat": 51.52, "lon": -0.07}],
            },
        )
        self.assertEqual(r_create.status_code, 200)
        rid = r_create.json()["room"]["id"]
        self.assertEqual(r_create.json()["room"]["preferences"]["budget"], "inexpensive")

        r_patch = client.patch(
            f"/api/rooms/{rid}",
            json={"preferences": {"budget": "expensive", "occasion": "birthday"}},
        )
        self.assertEqual(r_patch.status_code, 200)
        self.assertEqual(r_patch.json()["room"]["preferences"]["occasion"], "birthday")

        self.assertEqual(client.get(f"/api/rooms/{rid}").status_code, 200)
        self.assertEqual(client.get("/api/rooms/missing99").status_code, 404)

        p_add = client.post(
            f"/api/rooms/{rid}/participants",
            json={"id": "p-friend1", "name": "Sam", "label": "East", "lat": 51.51, "lon": -0.05},
        )
        self.assertEqual(p_add.status_code, 200)
        self.assertEqual(len(p_add.json()["room"]["participants"]), 2)

        p_patch = client.patch(
            f"/api/rooms/{rid}/participants/p-friend1",
            json={"label": "Soho", "lat": 51.513, "lon": -0.131},
        )
        self.assertEqual(p_patch.status_code, 200)
        sam = [p for p in p_patch.json()["room"]["participants"] if p["id"] == "p-friend1"][0]
        self.assertEqual(sam["label"], "Soho")
        self.assertAlmostEqual(sam["lat"], 51.513, places=3)
        self.assertEqual(
            client.patch(f"/api/rooms/{rid}/participants/unknown", json={"label": "X"}).status_code,
            404,
        )

        # SSE endpoint emits initial room snapshot and broadcaster pushes updates immediately
        sse_resp = client.get(f"/api/rooms/{rid}/events?once=true")
        self.assertEqual(sse_resp.status_code, 200)
        self.assertIn("event: room", sse_resp.text)
        self.assertIn("Soho", sse_resp.text)

        async def test_broadcast() -> str:
            b = RoomBroadcaster()
            q = b.subscribe(rid)
            b.publish(rid, p_patch.json()["room"])
            msg = await asyncio.wait_for(q.get(), timeout=1.0)
            b.unsubscribe(rid, q)
            return msg

        pushed = asyncio.run(test_broadcast())
        self.assertIn("event: room", pushed)
        self.assertIn("Soho", pushed)

        # Ownership enforcement: friend with token cannot be modified/deleted by another friend
        p_owned = client.post(
            f"/api/rooms/{rid}/participants",
            json={
                "id": "p-owned1",
                "name": "Maya",
                "label": "North",
                "lat": 51.53,
                "lon": -0.09,
                "owner_token": "tok-maya",
            },
        )
        self.assertEqual(p_owned.status_code, 200)
        maya_row = [p for p in p_owned.json()["room"]["participants"] if p["id"] == "p-owned1"][0]
        self.assertNotIn("owner_token", maya_row)

        self.assertEqual(
            client.patch(
                f"/api/rooms/{rid}/participants/p-owned1",
                headers={"X-Participant-Token": "tok-other"},
                json={"label": "Hijacked"},
            ).status_code,
            403,
        )
        self.assertEqual(
            client.delete(
                f"/api/rooms/{rid}/participants/p-owned1",
                headers={"X-Participant-Token": "tok-other"},
            ).status_code,
            403,
        )
        self.assertEqual(
            client.patch(
                f"/api/rooms/{rid}/participants/p-owned1",
                headers={"X-Participant-Token": "tok-maya"},
                json={"label": "Camden"},
            ).status_code,
            200,
        )
        vote_resp = client.post(
            f"/api/rooms/{rid}/vote",
            json={"place_id": "node-1", "voter_name": "Elena", "place_name": "Closer Spot"},
        ).json()
        self.assertEqual(vote_resp["votes"], {"node-1": ["Elena"]})
        self.assertEqual(vote_resp["vote_places"], {"node-1": "Closer Spot"})
        self.assertEqual(client.get(f"/api/rooms/{rid}").json()["room"]["vote_places"], {"node-1": "Closer Spot"})

        # Older votes without place_name are backfilled on get_room
        self.store.toggle_vote(rid, "ChIJold123JfTA", "Shreya")
        room_after = client.get(f"/api/rooms/{rid}").json()["room"]
        self.assertEqual(room_after["vote_places"].get("ChIJold123JfTA"), "Sarthi Parlour - Amul Parlour")

        # Creator-restricted close room + lazy 1-day idle expiry
        r_owned = client.post(
            "/api/rooms",
            headers={"X-Participant-Token": "tok-host"},
            json={"title": "Owned Meetup", "owner_token": "tok-host"},
        )
        self.assertEqual(r_owned.status_code, 200)
        owned_id = r_owned.json()["room"]["id"]
        self.assertEqual(
            client.delete(f"/api/rooms/{owned_id}", headers={"X-Participant-Token": "tok-guest"}).status_code,
            403,
        )
        self.assertEqual(
            client.delete(f"/api/rooms/{owned_id}", headers={"X-Participant-Token": "tok-host"}).status_code,
            200,
        )
        self.assertEqual(client.get(f"/api/rooms/{owned_id}").status_code, 404)

        self.assertEqual(self.store.room_ttl_days, 1)
        idle_room = self.store.create_room(title="Idle 1d Room")
        with self.store._connect() as conn:
            conn.execute("UPDATE rooms SET updated_at = ? WHERE id = ?", (time.time() - 86500, idle_room["id"]))
        self.assertEqual(client.get(f"/api/rooms/{idle_room['id']}").status_code, 404)

    def test_discover_syncs_and_broadcasts_to_room(self) -> None:
        fake_osm = FakeOSMClient()
        app = create_app(osm_client=fake_osm, store=self.store, support_url="")
        client = TestClient(app)

        created = client.post(
            "/api/rooms",
            json={
                "title": "Dinner Sync",
                "vibe_id": "food",
                "participants": [
                    {"name": "Asha", "lat": 12.98, "lon": 77.64},
                    {"name": "Vikram", "lat": 12.93, "lon": 77.56},
                ],
            },
        )
        self.assertEqual(created.status_code, 200)
        rid = created.json()["room"]["id"]
        self.assertIsNone(created.json()["room"]["discovery"])

        disc = client.post(
            "/api/discover",
            json={
                "room_id": rid,
                "participants": [
                    {"name": "Asha", "lat": 12.98, "lon": 77.64},
                    {"name": "Vikram", "lat": 12.93, "lon": 77.56},
                ],
                "vibe_id": "food",
                "custom_query": "dosa",
                "fairness_mode": "balanced",
            },
        )
        self.assertEqual(disc.status_code, 200)
        disc_body = disc.json()
        self.assertEqual(len(disc_body["places"]), 2)

        room_state = client.get(f"/api/rooms/{rid}").json()["room"]
        self.assertEqual(room_state["custom_query"], "dosa")
        self.assertEqual(room_state["discovery"], disc_body)

        sse_resp = client.get(f"/api/rooms/{rid}/events?once=true")
        self.assertEqual(sse_resp.status_code, 200)
        self.assertIn("Third Wave Roasters", sse_resp.text)

        # Creating a room from an existing search preserves discovery for joiners
        pre_room = client.post(
            "/api/rooms",
            json={"title": "Pre-searched", "discovery": disc_body},
        )
        self.assertEqual(pre_room.status_code, 200)
        self.assertEqual(pre_room.json()["room"]["discovery"], disc_body)

        # Missing room_id does not break /api/discover
        missing_disc = client.post(
            "/api/discover",
            json={
                "room_id": "nonexistent-room",
                "participants": [{"name": "Asha", "lat": 12.98, "lon": 77.64}],
                "vibe_id": "talk",
            },
        )
        self.assertEqual(missing_disc.status_code, 200)

    def test_production_security_rate_limit_split_keys_and_ttl(self) -> None:
        class ErrorOSMClient(FakeOSMClient):
            def __init__(self) -> None:
                super().__init__()
                self.google_api_key = "secret-server-places-key"
                self.browser_maps_key = "public-browser-maps-key"
                self.active_provider = "google"

            async def geocode_search(self, query: str, limit: int = 5) -> list[dict]:
                raise RuntimeError("https://internal.example/secret?key=secret-server-places-key")

        app = create_app(
            osm_client=ErrorOSMClient(),
            store=self.store,
            rate_limit_enabled=True,
            discover_rpm=2,
            geocode_rpm=3,
            support_url="https://buymeachai.in/harshmistry",
        )
        client = TestClient(app)

        # Split keys: /api/config returns ONLY browser key, never server Places key
        cfg_resp = client.get("/api/config")
        self.assertEqual(cfg_resp.status_code, 200)
        self.assertEqual(cfg_resp.json()["google_maps_api_key"], "public-browser-maps-key")
        self.assertEqual(cfg_resp.json()["support_url"], "https://buymeachai.in/harshmistry")
        self.assertEqual(cfg_resp.headers["x-content-type-options"], "nosniff")
        self.assertEqual(cfg_resp.headers["x-frame-options"], "DENY")
        self.assertEqual(cfg_resp.headers["cache-control"], "no-store")

        # Sanitized geocode error (never leaks internal URL or API key)
        geo_err = client.get("/api/geocode?q=Ahmedabad", headers={"x-forwarded-for": "1.2.3.4"})
        self.assertEqual(geo_err.status_code, 502)
        self.assertNotIn("secret-server-places-key", geo_err.text)

        # Rate limit enforcement per client IP
        payload = {"participants": [{"name": "A", "lat": 23.02, "lon": 72.57}], "vibe_id": "talk"}
        self.assertEqual(client.post("/api/discover", json=payload, headers={"x-forwarded-for": "9.9.9.9"}).status_code, 200)
        self.assertEqual(client.post("/api/discover", json=payload, headers={"x-forwarded-for": "9.9.9.9"}).status_code, 200)
        blocked = client.post("/api/discover", json=payload, headers={"x-forwarded-for": "9.9.9.9"})
        self.assertEqual(blocked.status_code, 429)
        self.assertIn("retry-after", blocked.headers)
        # Different IP still allowed
        self.assertEqual(client.post("/api/discover", json=payload, headers={"x-forwarded-for": "8.8.8.8"}).status_code, 200)

        # SQLite WAL mode & expired room cleanup
        with self.store._connect() as conn:
            mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
            self.assertEqual(str(mode).lower(), "wal")
            r_old = self.store.create_room(title="Old Room")
            r_new = self.store.create_room(title="Fresh Room")
            conn.execute("UPDATE rooms SET updated_at = ? WHERE id = ?", (1.0, r_old["id"]))
        removed = self.store.cleanup_expired_rooms(max_age_days=30)
        self.assertEqual(removed, 1)
        self.assertIsNone(self.store.get_room(r_old["id"]))
        self.assertIsNotNone(self.store.get_room(r_new["id"]))

    def test_discover_uses_route_matrix_for_distances_and_ranking(self) -> None:
        class RoutedFakeOSMClient(FakeOSMClient):
            async def fetch_route_matrix(
                self,
                origins: list[tuple[float, float]],
                destinations: list[tuple[float, float]],
            ) -> list[list[tuple[float | None, float | None]]] | None:
                # destinations[0] = center, [1] = Third Wave Roasters (huge asymmetric detour), [2] = Cubbon Park Gazebo (direct)
                return [
                    [(3.2, 9.0), (25.0, 55.0), (3.1, 8.0)],
                    [(3.4, 10.0), (4.0, 12.0), (3.3, 9.0)],
                ]

        app = create_app(osm_client=RoutedFakeOSMClient(), store=self.store, support_url="")
        client = TestClient(app)
        resp = client.post(
            "/api/discover",
            json={
                "participants": [
                    {"name": "A", "lat": 12.98, "lon": 77.64},
                    {"name": "B", "lat": 12.93, "lon": 77.56},
                ],
                "vibe_id": "talk",
                "fairness_mode": "balanced",
            },
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["distance_mode"], "route")
        self.assertEqual(body["center"]["distance_mode"], "route")
        self.assertEqual(body["center"]["avg_km"], 3.3)
        # Spot with direct road route (avg 3.2 km, spread 0.2 km) outranks spot with 9.5 km detour
        self.assertEqual(body["places"][0]["name"], "Cubbon Park Gazebo")
        self.assertEqual(body["places"][0]["distance_mode"], "route")
        self.assertEqual(body["places"][0]["per_person"][0]["distance_km"], 3.1)
        self.assertEqual(body["places"][0]["per_person"][0]["eta_min"], 8)
        self.assertEqual(body["places"][0]["per_person"][0]["distance_source"], "route")


if __name__ == "__main__":
    unittest.main()
