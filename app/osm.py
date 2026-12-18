"""Place discovery & geocoding client (OSM Overpass + Nominatim/Photon fallback + optional Google Places)."""

from __future__ import annotations

import asyncio
import logging
import math
import os
import re
import time
from typing import Any

logger = logging.getLogger("midmeet.osm")

import httpx

from app.geo import EARTH_RADIUS_KM, haversine_km
from app.vibes import (
    build_google_text_query,
    build_overpass_query,
    get_google_price_levels,
    get_google_types,
    get_search_terms,
    sanitize_keyword,
)

NOMINATIM_BASE = "https://nominatim.openstreetmap.org"
PHOTON_BASE = "https://photon.komoot.io/api/"
OVERPASS_ENDPOINT = "https://overpass-api.de/api/interpreter"
OSRM_TABLE_BASE = "https://router.project-osrm.org/table/v1/driving"
GOOGLE_PLACES_BASE = "https://places.googleapis.com/v1/places"
USER_AGENT = "LetsMeetSomewhere/1.0 (community-meetup-planner)"

IGNORED_POI_CLASSES = frozenset({"highway", "boundary", "place", "railway", "waterway"})
IGNORED_POI_TYPES = frozenset(
    {
        "residential",
        "secondary",
        "primary",
        "tertiary",
        "service",
        "unclassified",
        "road",
        "trunk",
        "motorway",
        "footway",
        "path",
        "bus_stop",
        "suburb",
        "city",
        "town",
        "village",
        "administrative",
    }
)

PLAY_EXCLUDED_GOOGLE_TYPES = (
    "wedding_venue",
    "banquet_hall",
    "event_venue",
    "convention_center",
)
_PLAY_EXCLUDED_TYPES_SET = frozenset(
    PLAY_EXCLUDED_GOOGLE_TYPES + ("community_center", "funeral_home", "cemetery")
)
_PLAY_ALLOWED_GOOGLE_TYPES = frozenset(
    {
        "bowling_alley",
        "amusement_center",
        "video_arcade",
        "movie_theater",
        "sports_complex",
        "athletic_field",
    }
)
_PLAY_EXCLUDED_CATEGORIES = frozenset(
    {
        "wedding venue",
        "banquet hall",
        "event venue",
        "events venue",
        "convention center",
        "convention centre",
        "conference centre",
        "community centre",
        "community center",
    }
)
_PLAY_PARK_CATEGORIES = frozenset({"park", "garden"})
_PARTY_PLOT_RE = re.compile(
    r"\b("
    r"party\s*plots?|"
    r"party\s*lawns?|"
    r"banquet(?:\s*halls?)?|"
    r"wedding\s*(?:halls?|lawns?|venues?|gardens?|palaces?)|"
    r"marriage\s*(?:halls?|lawns?|gardens?)|"
    r"convention\s*(?:cent(?:er|re)s?|halls?)|"
    r"reception\s*halls?|"
    r"event\s*(?:lawns?|venues?)|"
    r"celebration\s*lawns?"
    r")\b",
    re.IGNORECASE,
)
_GAME_OR_CINEMA_RE = re.compile(
    r"\b("
    r"bowling|go[\s\-]?kart|karting|box[\s\-]?cricket|cricket|indoor\s*games?|"
    r"arcade|game\s*zone|gaming|escape\s*(?:room|game)|trampoline|"
    r"laser\s*tag|paintball|snooker|billiard|pool\s*(?:club|hall)|"
    r"badminton|table\s*tennis|pickleball|turf|arena|"
    r"cinema|movie|multiplex|theat(?:re|er)|imax|pvr|inox"
    r")\b",
    re.IGNORECASE,
)


def _is_excluded_play_place(
    place: dict[str, Any],
    raw_types: list[str] | None = None,
    custom_query: str = "",
) -> bool:
    """Return True if a venue is an impractical Play & Fun spot (e.g. party plot, banquet hall, plain park)."""
    name = str(place.get("name") or "")
    category = str(place.get("category") or "")
    cat_lower = category.strip().lower()
    types_set = {str(t).lower() for t in (raw_types or [])}

    if _PARTY_PLOT_RE.search(name) or _PARTY_PLOT_RE.search(category):
        return True
    if types_set & _PLAY_EXCLUDED_TYPES_SET:
        return True
    if cat_lower in _PLAY_EXCLUDED_CATEGORIES:
        return True

    if not sanitize_keyword(custom_query):
        if cat_lower in _PLAY_PARK_CATEGORIES and not _GAME_OR_CINEMA_RE.search(name):
            return True
        if "park" in types_set and not (types_set & _PLAY_ALLOWED_GOOGLE_TYPES) and not _GAME_OR_CINEMA_RE.search(name):
            return True

    return False


def filter_places_for_vibe(
    places: list[dict[str, Any]],
    vibe_id: str = "",
    custom_query: str = "",
) -> list[dict[str, Any]]:
    """Filter out vibe-inappropriate places such as party plots under Play & Fun."""
    if vibe_id != "play":
        return places
    return [p for p in places if not _is_excluded_play_place(p, custom_query=custom_query)]


class TTLCache:
    """Bounded in-memory cache with per-entry expiration."""

    def __init__(self, ttl_seconds: float = 300.0, max_items: int = 256) -> None:
        self.ttl_seconds = ttl_seconds
        self.max_items = max_items
        self._data: dict[str, tuple[float, Any]] = {}

    def get(self, key: str) -> Any | None:
        item = self._data.get(key)
        if item is None:
            return None
        expires_at, value = item
        if time.monotonic() > expires_at:
            self._data.pop(key, None)
            return None
        return value

    def set(self, key: str, value: Any) -> None:
        if len(self._data) >= self.max_items:
            oldest_key = min(self._data, key=lambda k: self._data[k][0])
            self._data.pop(oldest_key, None)
        self._data[key] = (time.monotonic() + self.ttl_seconds, value)


def _format_error(exc: Exception) -> str:
    msg = str(exc).strip()
    return f"{type(exc).__name__}: {msg}" if msg else type(exc).__name__


def _format_short_address(addr: dict[str, Any], fallback: str = "") -> str:
    """Create a concise human-friendly neighborhood/city label."""
    parts: list[str] = []
    for key in (
        "neighbourhood",
        "suburb",
        "quarter",
        "road",
        "city_district",
        "town",
        "city",
        "village",
        "state",
    ):
        val = addr.get(key)
        if val and val not in parts:
            parts.append(str(val))
        if len(parts) >= 2:
            break
    if parts:
        return ", ".join(parts)
    if fallback:
        return ", ".join(p.strip() for p in fallback.split(",")[:2] if p.strip())
    return "Pinned location"


def _extract_category(tags: dict[str, str]) -> str:
    """Return a clean human-readable venue category from OSM tags."""
    for key in ("amenity", "leisure", "tourism", "shop", "sport"):
        val = tags.get(key)
        if val:
            return val.replace("_", " ").title()
    return "Place"


def _extract_address(tags: dict[str, str]) -> str:
    """Format street address if present in OSM tags."""
    street = tags.get("addr:street", "")
    number = tags.get("addr:housenumber", "")
    suburb = tags.get("addr:suburb") or tags.get("addr:city") or ""
    line1 = " ".join(p for p in (number, street) if p).strip()
    return ", ".join(p for p in (line1, suburb) if p)


def _compute_metadata_bonus(tags: dict[str, str]) -> float:
    """Reward places with richer OSM details so quality spots surface higher."""
    bonus = 0.0
    if tags.get("cuisine"):
        bonus += 2.0
    if tags.get("opening_hours"):
        bonus += 2.0
    if tags.get("website") or tags.get("contact:website"):
        bonus += 1.5
    if tags.get("outdoor_seating") == "yes":
        bonus += 1.5
    if tags.get("internet_access") in ("wlan", "yes"):
        bonus += 1.0
    return min(8.0, bonus)


def dedupe_places(places: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deduplicate places by normalized name and approximate coordinate."""
    seen: set[tuple[str, float, float]] = set()
    unique: list[dict[str, Any]] = []
    for place in places:
        name = (place.get("name") or "").strip()
        if not name:
            continue
        key = (name.lower(), round(float(place["lat"]), 3), round(float(place["lon"]), 3))
        if key in seen:
            continue
        seen.add(key)
        unique.append(place)
    return unique


def _compute_viewbox(lat: float, lon: float, radius_m: int) -> str:
    """Return Nominatim viewbox 'left,top,right,bottom' covering radius_m around (lat, lon)."""
    radius_km = max(0.8, radius_m / 1000.0)
    d_lat = math.degrees(radius_km / EARTH_RADIUS_KM)
    cos_lat = max(0.15, math.cos(math.radians(lat)))
    d_lon = math.degrees(radius_km / (EARTH_RADIUS_KM * cos_lat))
    return f"{lon - d_lon:.5f},{lat + d_lat:.5f},{lon + d_lon:.5f},{lat - d_lat:.5f}"


def _compute_rectangle_bounds(lat: float, lon: float, radius_m: int) -> dict[str, dict[str, float]]:
    """Return Google Places API (New) rectangle restriction bounds around (lat, lon)."""
    radius_km = max(1.0, radius_m / 1000.0)
    d_lat = math.degrees(radius_km / EARTH_RADIUS_KM)
    cos_lat = max(0.15, math.cos(math.radians(lat)))
    d_lon = math.degrees(radius_km / (EARTH_RADIUS_KM * cos_lat))
    return {
        "low": {
            "latitude": round(max(-89.9, lat - d_lat), 6),
            "longitude": round(max(-179.9, lon - d_lon), 6),
        },
        "high": {
            "latitude": round(min(89.9, lat + d_lat), 6),
            "longitude": round(min(179.9, lon + d_lon), 6),
        },
    }


def parse_overpass_elements(elements: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Normalize and deduplicate Overpass elements into venue dictionaries."""
    places: list[dict[str, Any]] = []

    for el in elements:
        tags = el.get("tags") or {}
        name = (tags.get("name") or "").strip()
        if not name:
            continue

        lat = el.get("lat")
        lon = el.get("lon")
        if lat is None or lon is None:
            center = el.get("center") or {}
            lat = center.get("lat")
            lon = center.get("lon")
        if lat is None or lon is None:
            continue

        highlights: list[str] = []
        if tags.get("cuisine"):
            highlights.append(tags["cuisine"].replace(";", ", ").replace("_", " ").title())
        if tags.get("outdoor_seating") == "yes":
            highlights.append("Outdoor seating")
        if tags.get("internet_access") in ("wlan", "yes"):
            highlights.append("Wi-Fi")
        if tags.get("wheelchair") == "yes":
            highlights.append("Accessible")

        osm_type = el.get("type", "node")
        osm_id = el.get("id", 0)

        places.append(
            {
                "id": f"{osm_type}-{osm_id}",
                "name": name,
                "category": _extract_category(tags),
                "lat": float(lat),
                "lon": float(lon),
                "address": _extract_address(tags),
                "opening_hours": tags.get("opening_hours", ""),
                "website": tags.get("website") or tags.get("contact:website") or "",
                "highlights": highlights[:4],
                "metadata_bonus": _compute_metadata_bonus(tags),
                "osm_url": f"https://www.openstreetmap.org/{osm_type}/{osm_id}",
            }
        )

    return dedupe_places(places)


def parse_nominatim_pois(
    rows: list[dict[str, Any]],
    center_lat: float,
    center_lon: float,
    radius_m: int,
) -> list[dict[str, Any]]:
    """Normalize Nominatim bounded POI results and filter out roads/boundaries."""
    max_km = max(1.0, (radius_m / 1000.0) * 1.45)
    places: list[dict[str, Any]] = []

    for row in rows:
        category = str(row.get("category") or row.get("class") or "").lower()
        poi_type = str(row.get("type") or "").lower()
        if category in IGNORED_POI_CLASSES or poi_type in IGNORED_POI_TYPES:
            continue

        name = (row.get("name") or "").strip()
        if not name:
            display = row.get("display_name", "")
            name = display.split(",")[0].strip()
        if not name:
            continue

        lat_f = float(row["lat"])
        lon_f = float(row["lon"])
        if haversine_km(center_lat, center_lon, lat_f, lon_f) > max_km:
            continue

        extratags = row.get("extratags") or {}
        addr = row.get("address") or {}
        osm_type = row.get("osm_type", "node")
        osm_id = row.get("osm_id", 0)

        highlights: list[str] = []
        if extratags.get("cuisine"):
            highlights.append(extratags["cuisine"].replace(";", ", ").replace("_", " ").title())
        if extratags.get("outdoor_seating") == "yes":
            highlights.append("Outdoor seating")
        if extratags.get("internet_access") in ("wlan", "yes"):
            highlights.append("Wi-Fi")

        places.append(
            {
                "id": f"{osm_type}-{osm_id}" if osm_id else f"nom-{round(lat_f, 5)}-{round(lon_f, 5)}",
                "name": name,
                "category": (poi_type or category or "Place").replace("_", " ").title(),
                "lat": lat_f,
                "lon": lon_f,
                "address": _format_short_address(addr, row.get("display_name", "")),
                "opening_hours": extratags.get("opening_hours", ""),
                "website": extratags.get("website") or extratags.get("contact:website") or "",
                "highlights": highlights[:4],
                "metadata_bonus": _compute_metadata_bonus(extratags) + 1.0,
                "osm_url": f"https://www.openstreetmap.org/{osm_type}/{osm_id}" if osm_id else "",
            }
        )

    return dedupe_places(places)


def parse_photon_pois(
    features: list[dict[str, Any]],
    center_lat: float,
    center_lon: float,
    radius_m: int,
) -> list[dict[str, Any]]:
    """Normalize Photon (Komoot) GeoJSON POI results and filter out roads/boundaries."""
    max_km = max(1.0, (radius_m / 1000.0) * 1.45)
    places: list[dict[str, Any]] = []

    for feat in features:
        props = feat.get("properties") or {}
        coords = (feat.get("geometry") or {}).get("coordinates") or []
        if len(coords) < 2:
            continue

        osm_key = str(props.get("osm_key") or "").lower()
        osm_val = str(props.get("osm_value") or "").lower()
        if osm_key in IGNORED_POI_CLASSES or osm_val in IGNORED_POI_TYPES:
            continue

        name = (props.get("name") or "").strip()
        if not name:
            continue

        lon_f = float(coords[0])
        lat_f = float(coords[1])
        if haversine_km(center_lat, center_lon, lat_f, lon_f) > max_km:
            continue

        osm_type_code = str(props.get("osm_type") or "N").upper()
        osm_type = {"N": "node", "W": "way", "R": "relation"}.get(osm_type_code, "node")
        osm_id = props.get("osm_id", 0)
        addr_parts = [p for p in (props.get("street"), props.get("district") or props.get("city")) if p]

        places.append(
            {
                "id": f"{osm_type}-{osm_id}" if osm_id else f"pho-{round(lat_f, 5)}-{round(lon_f, 5)}",
                "name": name,
                "category": (osm_val or osm_key or "Place").replace("_", " ").title(),
                "lat": lat_f,
                "lon": lon_f,
                "address": ", ".join(str(p) for p in addr_parts),
                "opening_hours": "",
                "website": "",
                "highlights": [],
                "metadata_bonus": 0.5,
                "osm_url": f"https://www.openstreetmap.org/{osm_type}/{osm_id}" if osm_id else "",
            }
        )

    return dedupe_places(places)


PRICE_LEVEL_LABELS = {
    "PRICE_LEVEL_FREE": "Free",
    "PRICE_LEVEL_INEXPENSIVE": "$ Budget",
    "PRICE_LEVEL_MODERATE": "$$ Moderate",
    "PRICE_LEVEL_EXPENSIVE": "$$$ Upscale",
    "PRICE_LEVEL_VERY_EXPENSIVE": "$$$$ Luxury",
}


def parse_google_places(
    items: list[dict[str, Any]],
    preferences: dict[str, Any] | None = None,
    vibe_id: str = "",
    custom_query: str = "",
) -> list[dict[str, Any]]:
    """Normalize Google Places API (New) results into venue dictionaries."""
    prefs = preferences or {}
    seating_prefs = set(prefs.get("seating") or [])
    ambience_prefs = set(prefs.get("ambience") or [])
    requested_budget = prefs.get("budget") or ""

    places: list[dict[str, Any]] = []
    for item in items:
        loc = item.get("location") or {}
        lat = loc.get("latitude")
        lon = loc.get("longitude")
        name = ((item.get("displayName") or {}).get("text") or "").strip()
        if not name or lat is None or lon is None:
            continue

        raw_types = [str(t).lower() for t in (item.get("types") or []) if t]
        category = ((item.get("primaryTypeDisplayName") or {}).get("text") or "Place").strip()
        if vibe_id == "play" and _is_excluded_play_place(
            {"name": name, "category": category},
            raw_types=raw_types,
            custom_query=custom_query,
        ):
            continue

        rating = item.get("rating")
        review_count = item.get("userRatingCount") or 0
        open_now = (item.get("currentOpeningHours") or {}).get("openNow")
        price_level = item.get("priceLevel") or ""
        outdoor_seating = item.get("outdoorSeating")
        good_for_groups = item.get("goodForGroups")
        live_music = item.get("liveMusic")
        reservable = item.get("reservable")

        highlights: list[str] = []
        if rating is not None:
            highlights.append(f"⭐ {rating} ({review_count})")
        if price_level in PRICE_LEVEL_LABELS:
            highlights.append(PRICE_LEVEL_LABELS[price_level])
        if open_now is True:
            highlights.append("Open now")
        elif open_now is False:
            highlights.append("Closed now")
        if outdoor_seating is True:
            highlights.append("Outdoor seating")
        if good_for_groups is True:
            highlights.append("Group friendly")
        if live_music is True:
            highlights.append("Live music")
        if reservable is True:
            highlights.append("Reservable")

        bonus = 0.0
        if rating is not None:
            bonus += max(0.0, (float(rating) - 3.5) * 3.0)
        if review_count >= 100:
            bonus += 2.0
        if open_now is True:
            bonus += 1.5
        if requested_budget and price_level in get_google_price_levels(requested_budget):
            bonus += 4.0
        if "outdoor" in seating_prefs and outdoor_seating is True:
            bonus += 3.5
        if "group_tables" in seating_prefs and good_for_groups is True:
            bonus += 3.5
        if "private" in seating_prefs and reservable is True:
            bonus += 2.5
        if "live_music" in ambience_prefs and live_music is True:
            bonus += 3.5

        places.append(
            {
                "id": f"g-{item.get('id', name)}",
                "name": name,
                "category": category,
                "lat": float(lat),
                "lon": float(lon),
                "address": item.get("formattedAddress", ""),
                "opening_hours": "Open now" if open_now is True else ("Closed now" if open_now is False else ""),
                "website": item.get("websiteUri", ""),
                "highlights": highlights[:6],
                "rating": rating,
                "user_rating_count": review_count,
                "price_level": price_level,
                "metadata_bonus": min(14.0, bonus),
                "osm_url": item.get("googleMapsUri", ""),
                "source": "google",
            }
        )

    return dedupe_places(places)


class OSMClient:
    """Async geocoding & multi-provider place discovery client."""

    def __init__(
        self,
        http_client: httpx.AsyncClient | None = None,
        google_api_key: str | None = None,
        browser_maps_key: str | None = None,
    ) -> None:
        self._external_client = http_client
        places_env = os.getenv("GOOGLE_PLACES_API_KEY", "").strip()
        legacy_env = os.getenv("GOOGLE_MAPS_API_KEY", "").strip()
        browser_env = os.getenv("GOOGLE_MAPS_BROWSER_KEY", "").strip()

        self.google_api_key = (
            google_api_key
            if google_api_key is not None
            else (places_env or legacy_env)
        )
        if browser_maps_key is not None:
            self.browser_maps_key = browser_maps_key
        elif browser_env:
            self.browser_maps_key = browser_env
        elif not places_env and google_api_key is None:
            self.browser_maps_key = legacy_env
        else:
            self.browser_maps_key = ""

        self._cache = TTLCache(ttl_seconds=600.0, max_items=300)

    @property
    def active_provider(self) -> str:
        return "google" if self.google_api_key else "osm"

    @property
    def map_provider(self) -> str:
        return "google" if self.browser_maps_key else "osm"

    def _client(self, timeout_s: float = 12.0) -> tuple[httpx.AsyncClient, bool]:
        if self._external_client is not None:
            return self._external_client, False
        client = httpx.AsyncClient(
            headers={"User-Agent": USER_AGENT, "Accept-Language": "en"},
            timeout=httpx.Timeout(timeout_s, connect=5.0),
        )
        return client, True

    async def geocode_search(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        cleaned = query.strip()
        if len(cleaned) < 2:
            return []

        cache_key = f"geo:{self.active_provider}:{cleaned.lower()}:{limit}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        if self.google_api_key:
            results = await self._google_geocode_search(cleaned, limit)
            self._cache.set(cache_key, results)
            return results

        client, should_close = self._client()
        try:
            resp = await client.get(
                f"{NOMINATIM_BASE}/search",
                params={
                    "q": cleaned,
                    "format": "jsonv2",
                    "addressdetails": 1,
                    "limit": max(1, min(10, limit)),
                },
            )
            resp.raise_for_status()
            rows = resp.json()
        finally:
            if should_close:
                await client.aclose()

        results = []
        for row in rows:
            addr = row.get("address") or {}
            display = row.get("display_name", "")
            results.append(
                {
                    "label": _format_short_address(addr, display),
                    "display_name": display,
                    "lat": float(row["lat"]),
                    "lon": float(row["lon"]),
                    "type": (row.get("type") or "").replace("_", " "),
                }
            )

        self._cache.set(cache_key, results)
        return results

    async def _google_geocode_search(self, query: str, limit: int) -> list[dict[str, Any]]:
        client, should_close = self._client()
        try:
            resp = await client.post(
                f"{GOOGLE_PLACES_BASE}:searchText",
                headers={
                    "X-Goog-Api-Key": self.google_api_key,
                    "X-Goog-FieldMask": (
                        "places.displayName,places.formattedAddress,"
                        "places.location,places.primaryTypeDisplayName"
                    ),
                },
                json={
                    "textQuery": query,
                    "maxResultCount": max(1, min(10, limit)),
                },
            )
            resp.raise_for_status()
            items = resp.json().get("places") or []
        finally:
            if should_close:
                await client.aclose()

        results: list[dict[str, Any]] = []
        for item in items:
            loc = item.get("location") or {}
            lat = loc.get("latitude")
            lon = loc.get("longitude")
            if lat is None or lon is None:
                continue
            name = ((item.get("displayName") or {}).get("text") or "").strip()
            formatted = (item.get("formattedAddress") or "").strip()
            ptype = ((item.get("primaryTypeDisplayName") or {}).get("text") or "").strip()
            results.append(
                {
                    "label": name or _format_short_address({}, formatted),
                    "display_name": formatted or name,
                    "lat": float(lat),
                    "lon": float(lon),
                    "type": ptype.lower(),
                }
            )
        return results

    async def reverse_geocode(self, lat: float, lon: float) -> str:
        cache_key = f"rev:{self.active_provider}:{lat:.4f},{lon:.4f}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        if self.google_api_key:
            label = await self._google_reverse_geocode(lat, lon)
            self._cache.set(cache_key, label)
            return label

        client, should_close = self._client()
        try:
            resp = await client.get(
                f"{NOMINATIM_BASE}/reverse",
                params={
                    "lat": lat,
                    "lon": lon,
                    "format": "jsonv2",
                    "addressdetails": 1,
                },
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception:
            return f"{lat:.4f}, {lon:.4f}"
        finally:
            if should_close:
                await client.aclose()

        label = _format_short_address(
            data.get("address") or {},
            data.get("display_name", ""),
        )
        self._cache.set(cache_key, label)
        return label

    async def lookup_place_name(self, place_id: str) -> str:
        """Resolve a place's display name from its provider ID (cached)."""
        pid = (place_id or "").strip()
        if not pid:
            return ""
        cache_key = f"pname:{pid}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        name = ""
        client, should_close = self._client(timeout_s=5.0)
        try:
            if pid.startswith(("node-", "way-", "relation-")):
                kind, _, raw_id = pid.partition("-")
                prefix = {"node": "N", "way": "W", "relation": "R"}.get(kind, "")
                if prefix and raw_id.isdigit():
                    resp = await client.get(
                        f"{NOMINATIM_BASE}/lookup",
                        params={"osm_ids": f"{prefix}{raw_id}", "format": "jsonv2"},
                    )
                    resp.raise_for_status()
                    rows = resp.json() or []
                    if rows:
                        name = (rows[0].get("name") or "").strip()
                        if not name and rows[0].get("display_name"):
                            name = str(rows[0]["display_name"]).split(",")[0].strip()
            elif self.google_api_key and not pid.startswith(("osm-", "pho-")):
                resp = await client.get(
                    f"{GOOGLE_PLACES_BASE}/{pid}",
                    headers={
                        "X-Goog-Api-Key": self.google_api_key,
                        "X-Goog-FieldMask": "displayName",
                    },
                )
                resp.raise_for_status()
                name = ((resp.json().get("displayName") or {}).get("text") or "").strip()
        except Exception:
            name = ""
        finally:
            if should_close:
                await client.aclose()

        if name:
            name = name[:120]
            self._cache.set(cache_key, name)
        return name

    async def _google_reverse_geocode(self, lat: float, lon: float) -> str:
        client, should_close = self._client()
        try:
            resp = await client.post(
                f"{GOOGLE_PLACES_BASE}:searchNearby",
                headers={
                    "X-Goog-Api-Key": self.google_api_key,
                    "X-Goog-FieldMask": "places.displayName,places.shortFormattedAddress,places.formattedAddress",
                },
                json={
                    "maxResultCount": 1,
                    "rankPreference": "DISTANCE",
                    "locationRestriction": {
                        "circle": {
                            "center": {"latitude": lat, "longitude": lon},
                            "radius": 1200.0,
                        }
                    },
                },
            )
            resp.raise_for_status()
            items = resp.json().get("places") or []
            if items:
                addr = items[0].get("shortFormattedAddress") or items[0].get("formattedAddress") or ""
                name = ((items[0].get("displayName") or {}).get("text") or "").strip()
                if addr:
                    return _format_short_address({}, addr)
                if name:
                    return name
        except Exception:
            pass
        finally:
            if should_close:
                await client.aclose()
        return f"{lat:.4f}, {lon:.4f}"

    async def _fetch_google_places(
        self,
        client: httpx.AsyncClient,
        lat: float,
        lon: float,
        radius_m: int,
        vibe_id: str,
        custom_query: str,
        preferences: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        prefs = preferences or {}
        headers = {
            "X-Goog-Api-Key": self.google_api_key,
            "X-Goog-FieldMask": (
                "places.id,places.displayName,places.primaryTypeDisplayName,places.types,"
                "places.location,places.formattedAddress,places.rating,"
                "places.userRatingCount,places.priceLevel,"
                "places.currentOpeningHours.openNow,places.outdoorSeating,"
                "places.goodForGroups,places.liveMusic,places.reservable,"
                "places.websiteUri,places.googleMapsUri"
            ),
        }
        keyword = sanitize_keyword(custom_query)
        radius = float(max(500, min(50000, radius_m)))
        budget = prefs.get("budget") or ""
        place_types = prefs.get("place_types") or []
        seating = prefs.get("seating") or []
        ambience = prefs.get("ambience") or []
        occasion = prefs.get("occasion") or ""
        open_now = bool(prefs.get("open_now"))
        price_levels = get_google_price_levels(budget)
        has_extra_filters = bool(keyword or place_types or seating or ambience or occasion or price_levels or open_now)

        if has_extra_filters:
            text_query = build_google_text_query(
                vibe_id=vibe_id,
                custom_query=custom_query,
                place_types=place_types,
                seating=seating,
                ambience=ambience,
                occasion=occasion,
            )
            body: dict[str, Any] = {
                "textQuery": text_query,
                "maxResultCount": 20,
                "locationRestriction": {
                    "rectangle": _compute_rectangle_bounds(lat, lon, int(radius))
                },
            }
            if price_levels:
                body["priceLevels"] = price_levels
            if open_now:
                body["openNow"] = True
            resp = await client.post(
                f"{GOOGLE_PLACES_BASE}:searchText",
                headers=headers,
                json=body,
            )
            resp.raise_for_status()
            raw_items = resp.json().get("places") or []
        elif vibe_id == "play":
            nearby_body: dict[str, Any] = {
                "includedTypes": get_google_types(vibe_id),
                "excludedTypes": list(PLAY_EXCLUDED_GOOGLE_TYPES),
                "maxResultCount": 20,
                "locationRestriction": {
                    "circle": {
                        "center": {"latitude": lat, "longitude": lon},
                        "radius": radius,
                    }
                },
            }
            text_body: dict[str, Any] = {
                "textQuery": build_google_text_query(vibe_id=vibe_id),
                "maxResultCount": 20,
                "locationRestriction": {
                    "rectangle": _compute_rectangle_bounds(lat, lon, int(radius))
                },
            }
            nearby_res, text_res = await asyncio.gather(
                client.post(f"{GOOGLE_PLACES_BASE}:searchNearby", headers=headers, json=nearby_body),
                client.post(f"{GOOGLE_PLACES_BASE}:searchText", headers=headers, json=text_body),
                return_exceptions=True,
            )
            raw_items = []
            errors: list[Exception] = []
            for res in (nearby_res, text_res):
                if isinstance(res, Exception):
                    errors.append(res)
                else:
                    try:
                        res.raise_for_status()
                        raw_items.extend(res.json().get("places") or [])
                    except Exception as exc:
                        errors.append(exc)
            if not raw_items and len(errors) == 2:
                raise errors[0]
        else:
            resp = await client.post(
                f"{GOOGLE_PLACES_BASE}:searchNearby",
                headers=headers,
                json={
                    "includedTypes": get_google_types(vibe_id),
                    "maxResultCount": 20,
                    "locationRestriction": {
                        "circle": {
                            "center": {"latitude": lat, "longitude": lon},
                            "radius": radius,
                        }
                    },
                },
            )
            resp.raise_for_status()
            raw_items = resp.json().get("places") or []

        parsed = parse_google_places(
            raw_items,
            preferences=prefs,
            vibe_id=vibe_id,
            custom_query=custom_query,
        )
        max_km = max(3.5, (radius / 1000.0) * 1.45)
        return [p for p in parsed if haversine_km(lat, lon, p["lat"], p["lon"]) <= max_km]

    async def _fetch_overpass_fast(
        self,
        client: httpx.AsyncClient,
        lat: float,
        lon: float,
        radius_m: int,
        vibe_id: str,
        custom_query: str,
    ) -> list[dict[str, Any]]:
        ql = build_overpass_query(lat, lon, radius_m, vibe_id=vibe_id, custom_query=custom_query)
        resp = await client.post(OVERPASS_ENDPOINT, data={"data": ql}, timeout=6.0)
        resp.raise_for_status()
        return parse_overpass_elements(resp.json().get("elements") or [])

    async def _fetch_nominatim_photon_pois(
        self,
        client: httpx.AsyncClient,
        lat: float,
        lon: float,
        radius_m: int,
        vibe_id: str,
        custom_query: str,
    ) -> list[dict[str, Any]]:
        max_terms = 6 if (vibe_id == "play" and not sanitize_keyword(custom_query)) else 3
        terms = get_search_terms(vibe_id, custom_query)[:max_terms]
        viewbox = _compute_viewbox(lat, lon, radius_m)

        async def _nom(term: str) -> list[dict[str, Any]]:
            r = await client.get(
                f"{NOMINATIM_BASE}/search",
                params={
                    "q": term,
                    "format": "jsonv2",
                    "addressdetails": 1,
                    "extratags": 1,
                    "limit": 12,
                    "bounded": 1,
                    "viewbox": viewbox,
                },
            )
            r.raise_for_status()
            return parse_nominatim_pois(r.json(), lat, lon, radius_m)

        async def _pho(term: str) -> list[dict[str, Any]]:
            r = await client.get(
                PHOTON_BASE,
                params={"q": term, "lat": lat, "lon": lon, "limit": 12},
            )
            r.raise_for_status()
            return parse_photon_pois(r.json().get("features") or [], lat, lon, radius_m)

        tasks = [_nom(t) for t in terms] + [_pho(t) for t in terms]
        outcomes = await asyncio.gather(*tasks, return_exceptions=True)

        merged: list[dict[str, Any]] = []
        errors: list[Exception] = []
        for out in outcomes:
            if isinstance(out, Exception):
                errors.append(out)
            else:
                merged.extend(out)

        deduped = dedupe_places(merged)
        if not deduped and len(errors) == len(tasks):
            raise errors[0]
        return deduped

    async def fetch_places(
        self,
        lat: float,
        lon: float,
        radius_m: int,
        vibe_id: str = "talk",
        custom_query: str = "",
        preferences: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        prefs = preferences or {}
        pref_sig = (
            f"{prefs.get('budget', '')}:"
            f"{','.join(sorted(prefs.get('place_types') or []))}:"
            f"{','.join(sorted(prefs.get('seating') or []))}:"
            f"{','.join(sorted(prefs.get('ambience') or []))}:"
            f"{prefs.get('occasion', '')}:{int(bool(prefs.get('open_now')))}"
        )
        cache_key = (
            f"places:{self.active_provider}:{lat:.3f},{lon:.3f}:"
            f"{radius_m}:{vibe_id}:{custom_query.lower()}:{pref_sig}"
        )
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        client, should_close = self._client(timeout_s=10.0)
        places: list[dict[str, Any]] = []
        last_error: Exception | None = None

        try:
            if self.google_api_key:
                try:
                    places = await self._fetch_google_places(
                        client, lat, lon, radius_m, vibe_id, custom_query, preferences=prefs
                    )
                except Exception as exc:
                    last_error = exc
            else:
                try:
                    places = filter_places_for_vibe(
                        await self._fetch_overpass_fast(
                            client, lat, lon, radius_m, vibe_id, custom_query
                        ),
                        vibe_id=vibe_id,
                        custom_query=custom_query,
                    )
                except Exception as exc:
                    last_error = exc

                if len(places) < 6:
                    try:
                        poi_places = await self._fetch_nominatim_photon_pois(
                            client, lat, lon, radius_m, vibe_id, custom_query
                        )
                        places = filter_places_for_vibe(
                            dedupe_places(places + poi_places),
                            vibe_id=vibe_id,
                            custom_query=custom_query,
                        )
                        if places:
                            last_error = None
                    except Exception as exc:
                        if not places:
                            last_error = exc
        finally:
            if should_close:
                await client.aclose()

        places = filter_places_for_vibe(places, vibe_id=vibe_id, custom_query=custom_query)

        if not places and last_error is not None:
            logger.warning("Place search failed (%s): %s", self.active_provider, _format_error(last_error))
            raise RuntimeError("Place search is temporarily unavailable. Please try again shortly.")

        for p in places:
            if p.get("id") and p.get("name"):
                self._cache.set(f"pname:{p['id']}", str(p["name"])[:120])
        self._cache.set(cache_key, places)
        return places

    async def fetch_route_matrix(
        self,
        origins: list[tuple[float, float]],
        destinations: list[tuple[float, float]],
    ) -> list[list[tuple[float | None, float | None]]] | None:
        """Fetch driving distance (km) and duration (min) matrix via OSRM Table API."""
        if not origins or not destinations:
            return None

        orig_key = ";".join(f"{lat:.4f},{lon:.4f}" for lat, lon in origins)
        dest_key = ";".join(f"{lat:.4f},{lon:.4f}" for lat, lon in destinations)
        cache_key = f"route_matrix:{orig_key}->{dest_key}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        all_coords = list(origins) + list(destinations)
        coord_str = ";".join(f"{lon:.5f},{lat:.5f}" for lat, lon in all_coords)
        sources_param = ";".join(str(i) for i in range(len(origins)))
        dest_param = ";".join(str(len(origins) + j) for j in range(len(destinations)))

        client, should_close = self._client(timeout_s=5.0)
        try:
            resp = await client.get(
                f"{OSRM_TABLE_BASE}/{coord_str}",
                params={
                    "sources": sources_param,
                    "destinations": dest_param,
                    "annotations": "distance,duration",
                },
            )
            resp.raise_for_status()
            data = resp.json()
            if data.get("code") != "Ok":
                return None

            raw_distances = data.get("distances") or []
            raw_durations = data.get("durations") or []
            if len(raw_distances) != len(origins):
                return None

            matrix: list[list[tuple[float | None, float | None]]] = []
            for i in range(len(origins)):
                d_row = raw_distances[i] if i < len(raw_distances) else []
                t_row = raw_durations[i] if i < len(raw_durations) else []
                row: list[tuple[float | None, float | None]] = []
                for j in range(len(destinations)):
                    dist_m = d_row[j] if j < len(d_row) else None
                    dur_s = t_row[j] if j < len(t_row) else None
                    dist_km = (float(dist_m) / 1000.0) if isinstance(dist_m, (int, float)) else None
                    dur_min = (float(dur_s) / 60.0) if isinstance(dur_s, (int, float)) else None
                    row.append((dist_km, dur_min))
                matrix.append(row)

            self._cache.set(cache_key, matrix)
            return matrix
        except Exception as exc:
            logger.debug("OSRM route matrix unavailable: %s", _format_error(exc))
            return None
        finally:
            if should_close:
                await client.aclose()
