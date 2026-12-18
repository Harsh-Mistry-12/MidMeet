"""Agenda / vibe presets and safe Overpass QL / POI query helpers."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class VibePreset:
    """Defines a meetup agenda and its corresponding OSM / Google Places selectors."""

    id: str
    label: str
    emoji: str
    tagline: str
    selectors: tuple[tuple[str, str], ...]
    search_terms: tuple[str, ...]
    google_types: tuple[str, ...]


VIBE_PRESETS: tuple[VibePreset, ...] = (
    VibePreset(
        id="talk",
        label="Hangout & Talk",
        emoji="☕",
        tagline="Cafes, tea houses, bakeries & chill parks",
        selectors=(
            ("amenity", "cafe"),
            ("shop", "tea"),
            ("shop", "bakery"),
            ("leisure", "park"),
        ),
        search_terms=("cafe", "coffee", "bakery", "park"),
        google_types=("cafe", "coffee_shop", "bakery", "park"),
    ),
    VibePreset(
        id="food",
        label="Good Food",
        emoji="🍜",
        tagline="Restaurants, hotels, bistros & food courts",
        selectors=(
            ("amenity", "restaurant"),
            ("amenity", "food_court"),
            ("tourism", "hotel"),
            ("amenity", "fast_food"),
        ),
        search_terms=("restaurant", "hotel", "bistro", "food court"),
        google_types=("restaurant", "food_court", "meal_takeaway"),
    ),
    VibePreset(
        id="date",
        label="Date Night",
        emoji="✨",
        tagline="Cozy cafes, dining, desserts, gardens & hotels",
        selectors=(
            ("amenity", "cafe"),
            ("amenity", "restaurant"),
            ("amenity", "ice_cream"),
            ("leisure", "garden"),
            ("tourism", "hotel"),
            ("tourism", "viewpoint"),
        ),
        search_terms=("cafe", "restaurant", "ice cream", "garden", "hotel"),
        google_types=("cafe", "restaurant", "ice_cream_shop", "park"),
    ),
    VibePreset(
        id="play",
        label="Play & Fun",
        emoji="🎳",
        tagline="Bowling, go-karting, box cricket, indoor games, arcades & cinemas",
        selectors=(
            ("leisure", "bowling_alley"),
            ("leisure", "amusement_arcade"),
            ("leisure", "escape_game"),
            ("amenity", "cinema"),
            ("leisure", "sports_centre"),
            ("leisure", "trampoline_park"),
            ("leisure", "miniature_golf"),
            ("sport", "karting"),
            ("sport", "cricket"),
            ("sport", "bowling"),
            ("sport", "table_tennis"),
            ("sport", "badminton"),
            ("sport", "billiards"),
            ("sport", "snooker"),
        ),
        search_terms=("bowling", "go karting", "box cricket", "indoor games", "arcade", "cinema"),
        google_types=(
            "bowling_alley",
            "amusement_center",
            "video_arcade",
            "movie_theater",
            "sports_complex",
            "athletic_field",
        ),
    ),
    VibePreset(
        id="pro",
        label="Work & Pro Meet",
        emoji="💼",
        tagline="Coworking spaces, quiet cafes, hotels & libraries",
        selectors=(
            ("amenity", "coworking_space"),
            ("amenity", "cafe"),
            ("amenity", "library"),
            ("tourism", "hotel"),
        ),
        search_terms=("coworking", "cafe", "library", "hotel"),
        google_types=("cafe", "library", "hotel"),
    ),
    VibePreset(
        id="explore",
        label="Explore New",
        emoji="🧭",
        tagline="Attractions, museums, galleries, markets & views",
        selectors=(
            ("tourism", "attraction"),
            ("tourism", "museum"),
            ("tourism", "gallery"),
            ("tourism", "viewpoint"),
            ("amenity", "marketplace"),
            ("leisure", "park"),
        ),
        search_terms=("museum", "attraction", "park", "market", "garden"),
        google_types=("tourist_attraction", "museum", "art_gallery", "park"),
    ),
)

VIBE_MAP: dict[str, VibePreset] = {v.id: v for v in VIBE_PRESETS}

BUDGET_OPTIONS: tuple[dict[str, str], ...] = (
    {"id": "", "label": "Any Budget", "short": "Any", "google_price": ""},
    {"id": "inexpensive", "label": "Budget ($)", "short": "$", "google_price": "PRICE_LEVEL_INEXPENSIVE"},
    {"id": "moderate", "label": "Moderate ($$)", "short": "$$", "google_price": "PRICE_LEVEL_MODERATE"},
    {"id": "expensive", "label": "Upscale ($$$)", "short": "$$$", "google_price": "PRICE_LEVEL_EXPENSIVE"},
    {"id": "very_expensive", "label": "Luxury ($$$$)", "short": "$$$$", "google_price": "PRICE_LEVEL_VERY_EXPENSIVE"},
)

PLACE_TYPE_OPTIONS: tuple[dict[str, Any], ...] = (
    {"id": "cafe", "label": "Cafe & Bakery", "query": "cafe bakery", "google_types": ("cafe", "bakery", "coffee_shop")},
    {"id": "restaurant", "label": "Restaurant", "query": "restaurant", "google_types": ("restaurant",)},
    {"id": "rooftop", "label": "Rooftop", "query": "rooftop", "google_types": ("restaurant", "bar", "cafe")},
    {"id": "bar", "label": "Bar & Lounge", "query": "bar lounge", "google_types": ("bar",)},
    {"id": "dessert", "label": "Dessert & Ice Cream", "query": "ice cream dessert", "google_types": ("ice_cream_shop", "bakery")},
    {"id": "park", "label": "Park & Garden", "query": "park garden", "google_types": ("park",)},
    {"id": "games", "label": "Games & Bowling", "query": "bowling go karting box cricket indoor games arcade", "google_types": ("bowling_alley", "amusement_center", "video_arcade", "movie_theater")},
    {"id": "coworking", "label": "Work & Study", "query": "coworking cafe library", "google_types": ("cafe", "library")},
)

SEATING_OPTIONS: tuple[dict[str, str], ...] = (
    {"id": "outdoor", "label": "Outdoor / Patio", "query": "outdoor seating"},
    {"id": "indoor_cozy", "label": "Cozy Indoor", "query": "cozy"},
    {"id": "group_tables", "label": "Big Group Tables", "query": "group dining"},
    {"id": "private", "label": "Private Room / Booth", "query": "private dining"},
    {"id": "wifi_work", "label": "Wi-Fi & Outlets", "query": "wifi"},
)

AMBIENCE_OPTIONS: tuple[dict[str, str], ...] = (
    {"id": "quiet", "label": "Quiet & Chill", "query": "quiet"},
    {"id": "lively", "label": "Lively & Social", "query": "lively"},
    {"id": "romantic", "label": "Romantic", "query": "romantic"},
    {"id": "aesthetic", "label": "Aesthetic / Trendy", "query": "aesthetic"},
    {"id": "family", "label": "Family-Friendly", "query": "family"},
    {"id": "live_music", "label": "Live Music", "query": "live music"},
)

OCCASION_OPTIONS: tuple[dict[str, str], ...] = (
    {"id": "casual", "label": "Casual Catch-up", "query": ""},
    {"id": "birthday", "label": "Birthday / Party", "query": "birthday"},
    {"id": "first_date", "label": "Date / Anniversary", "query": "date"},
    {"id": "brunch", "label": "Brunch / Breakfast", "query": "brunch"},
    {"id": "team_sync", "label": "Team / Study Sync", "query": "coworking"},
    {"id": "late_night", "label": "Late Night", "query": "late night"},
)

_BUDGET_MAP = {item["id"]: item for item in BUDGET_OPTIONS}
_PLACE_TYPE_MAP = {item["id"]: item for item in PLACE_TYPE_OPTIONS}
_SEATING_MAP = {item["id"]: item for item in SEATING_OPTIONS}
_AMBIENCE_MAP = {item["id"]: item for item in AMBIENCE_OPTIONS}
_OCCASION_MAP = {item["id"]: item for item in OCCASION_OPTIONS}


def list_vibes() -> list[dict[str, str]]:
    """Return serializable metadata for all vibe presets."""
    return [
        {
            "id": v.id,
            "label": v.label,
            "emoji": v.emoji,
            "tagline": v.tagline,
        }
        for v in VIBE_PRESETS
    ]


def list_preferences() -> dict[str, list[dict[str, str]]]:
    """Return serializable options for budget, place types, seating, ambience, and occasions."""
    return {
        "budgets": [{"id": b["id"], "label": b["label"], "short": b["short"]} for b in BUDGET_OPTIONS],
        "place_types": [{"id": p["id"], "label": p["label"]} for p in PLACE_TYPE_OPTIONS],
        "seating": [{"id": s["id"], "label": s["label"]} for s in SEATING_OPTIONS],
        "ambience": [{"id": a["id"], "label": a["label"]} for a in AMBIENCE_OPTIONS],
        "occasions": [{"id": o["id"], "label": o["label"]} for o in OCCASION_OPTIONS],
    }


def get_google_price_levels(budget: str = "") -> list[str]:
    """Map a budget selection to Google Places API (New) priceLevels."""
    entry = _BUDGET_MAP.get(budget or "")
    if entry and entry["google_price"]:
        return [entry["google_price"]]
    return []


def get_google_types_for_prefs(
    vibe_id: str = "talk",
    place_types: list[str] | None = None,
) -> list[str]:
    """Return Google Places includedTypes prioritizing explicit place_types when selected."""
    selected: list[str] = []
    for pt in place_types or []:
        entry = _PLACE_TYPE_MAP.get(pt)
        if entry:
            for gtype in entry.get("google_types", ()):
                if gtype not in selected:
                    selected.append(gtype)
    if selected:
        return selected
    preset = VIBE_MAP.get(vibe_id, VIBE_MAP["talk"])
    return list(preset.google_types)


def build_google_text_query(
    vibe_id: str = "talk",
    custom_query: str = "",
    place_types: list[str] | None = None,
    seating: list[str] | None = None,
    ambience: list[str] | None = None,
    occasion: str = "",
) -> str:
    """Assemble a concise natural-language search query for Google Places Text Search."""
    parts: list[str] = []
    keyword = sanitize_keyword(custom_query)
    if keyword:
        parts.append(keyword)

    for pt in place_types or []:
        entry = _PLACE_TYPE_MAP.get(pt)
        if entry and entry["query"]:
            parts.append(entry["query"])

    if not parts:
        preset = VIBE_MAP.get(vibe_id, VIBE_MAP["talk"])
        terms = preset.search_terms if vibe_id == "play" else preset.search_terms[:2]
        parts.append(" ".join(terms))

    for seat in seating or []:
        entry = _SEATING_MAP.get(seat)
        if entry and entry["query"]:
            parts.append(entry["query"])

    for amb in ambience or []:
        entry = _AMBIENCE_MAP.get(amb)
        if entry and entry["query"]:
            parts.append(entry["query"])

    if occasion and occasion in _OCCASION_MAP:
        q = _OCCASION_MAP[occasion]["query"]
        if q:
            parts.append(q)

    return " ".join(parts).strip()[:160]


def sanitize_keyword(raw: str) -> str:
    """Keep only safe alphanumeric/space/hyphen characters for search queries."""
    cleaned = re.sub(r"[^a-zA-Z0-9\s\-&]", " ", raw).strip()
    return re.sub(r"\s+", " ", cleaned)[:40]


def get_search_terms(vibe_id: str = "talk", custom_query: str = "") -> list[str]:
    """Return text search terms for Nominatim/Photon fallback."""
    keyword = sanitize_keyword(custom_query)
    if keyword:
        return [keyword]
    preset = VIBE_MAP.get(vibe_id, VIBE_MAP["talk"])
    return list(preset.search_terms)


def get_google_types(vibe_id: str = "talk") -> list[str]:
    """Return Google Places API (New) includedTypes for a vibe."""
    preset = VIBE_MAP.get(vibe_id, VIBE_MAP["talk"])
    return list(preset.google_types)


def build_overpass_query(
    lat: float,
    lon: float,
    radius_m: int,
    vibe_id: str = "talk",
    custom_query: str = "",
) -> str:
    """Build an Overpass QL query around (lat, lon) for a vibe or custom keyword."""
    radius = max(400, min(15000, int(radius_m)))
    keyword = sanitize_keyword(custom_query)

    clauses: list[str] = []
    if keyword:
        escaped = re.escape(keyword)
        for tag in ("name", "cuisine", "amenity", "leisure", "tourism", "shop"):
            clauses.append(f'  nwr["{tag}"~"{escaped}",i](around:{radius},{lat:.6f},{lon:.6f});')
    else:
        preset = VIBE_MAP.get(vibe_id, VIBE_MAP["talk"])
        for key, val in preset.selectors:
            clauses.append(f'  nwr["{key}"="{val}"]["name"](around:{radius},{lat:.6f},{lon:.6f});')

    body = "\n".join(clauses)
    return (
        "[out:json][timeout:8];\n"
        "(\n"
        f"{body}\n"
        ");\n"
        "out center tags 80;\n"
    )
