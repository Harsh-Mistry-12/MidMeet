"""FastAPI application for MidMeet — Let's Meet Somewhere. Developed by Harsh Mistry."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.geo import GeoPoint, compute_fair_center, evaluate_location, haversine_km, suggest_search_radius_m
from app.osm import OSMClient
from app.store import PARTICIPANT_COLORS, RoomStore
from app.vibes import list_preferences, list_vibes

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
load_dotenv(BASE_DIR / ".env")

logger = logging.getLogger("midmeet.api")


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return max(minimum, int(raw.strip()))
    except ValueError:
        return default


def _sanitize_support_url(raw: str | None) -> str:
    """Return a validated http(s) support URL, or empty string if unset/invalid."""
    value = (raw or "").strip()
    if not value:
        return ""
    parsed = urlparse(value)
    if parsed.scheme.lower() in {"http", "https"} and parsed.netloc:
        return value
    return ""


class SlidingWindowRateLimiter:
    """Bounded per-IP sliding-window rate limiter with zero external dependencies."""

    def __init__(self, max_requests: int, window_seconds: int = 60, max_keys: int = 10000) -> None:
        self.max_requests = max(1, max_requests)
        self.window_seconds = max(1, window_seconds)
        self.max_keys = max(100, max_keys)
        self._buckets: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            if key not in self._buckets and len(self._buckets) >= self.max_keys:
                # Evict oldest idle bucket to keep memory bounded
                stale_key = next(iter(self._buckets))
                self._buckets.pop(stale_key, None)

            q = self._buckets.setdefault(key, deque())
            while q and q[0] <= cutoff:
                q.popleft()

            if len(q) >= self.max_requests:
                retry_after = max(1, int(self.window_seconds - (now - q[0])) + 1)
                return False, retry_after

            q.append(now)
            return True, 0


def _client_ip(request: Request, trust_proxy: bool = True) -> str:
    if trust_proxy:
        xff = request.headers.get("x-forwarded-for", "")
        if xff:
            first = xff.split(",")[0].strip()
            if first:
                return first[:64]
    return request.client.host if request.client else "unknown"


class ParticipantIn(BaseModel):
    id: str = ""
    name: str = Field(default="Friend", max_length=40)
    label: str = Field(default="", max_length=100)
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    color: str = ""
    owner_token: str = Field(default="", max_length=64)


class ParticipantUpdateIn(BaseModel):
    name: str | None = Field(default=None, max_length=40)
    label: str | None = Field(default=None, max_length=100)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lon: float | None = Field(default=None, ge=-180.0, le=180.0)


class RoomBroadcaster:
    """In-memory per-room SSE publisher for instant multi-device updates."""

    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue[str]]] = {}

    def subscribe(self, room_id: str) -> asyncio.Queue[str]:
        q: asyncio.Queue[str] = asyncio.Queue(maxsize=32)
        self._subscribers.setdefault(room_id, set()).add(q)
        return q

    def unsubscribe(self, room_id: str, queue: asyncio.Queue[str]) -> None:
        subs = self._subscribers.get(room_id)
        if not subs:
            return
        subs.discard(queue)
        if not subs:
            self._subscribers.pop(room_id, None)

    def publish_event(self, room_id: str, event_name: str, data: dict[str, Any]) -> None:
        subs = self._subscribers.get(room_id)
        if not subs:
            return
        payload = f"event: {event_name}\ndata: {json.dumps(data)}\n\n"
        for q in list(subs):
            if q.full():
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                pass

    def publish(self, room_id: str, room: dict[str, Any]) -> None:
        self.publish_event(room_id, "room", room)


class MeetupPreferencesIn(BaseModel):
    budget: str = Field(default="", max_length=32)
    place_types: list[str] = Field(default_factory=list, max_length=8)
    seating: list[str] = Field(default_factory=list, max_length=6)
    ambience: list[str] = Field(default_factory=list, max_length=6)
    occasion: str = Field(default="", max_length=32)
    open_now: bool = False


class DiscoverRequest(BaseModel):
    participants: list[ParticipantIn] = Field(..., min_length=1, max_length=30)
    vibe_id: str = "talk"
    custom_query: str = Field(default="", max_length=60)
    fairness_mode: Literal["balanced", "min_total", "min_max"] = "balanced"
    radius_m: int | None = Field(default=None, ge=400, le=15000)
    preferences: MeetupPreferencesIn = Field(default_factory=MeetupPreferencesIn)
    room_id: str | None = Field(default=None, max_length=32)


class RoomCreateRequest(BaseModel):
    title: str = Field(default="Group Meetup", max_length=80)
    vibe_id: str = "talk"
    custom_query: str = Field(default="", max_length=60)
    fairness_mode: Literal["balanced", "min_total", "min_max"] = "balanced"
    participants: list[ParticipantIn] = Field(default_factory=list, max_length=30)
    preferences: MeetupPreferencesIn = Field(default_factory=MeetupPreferencesIn)
    owner_token: str = Field(default="", max_length=64)
    discovery: dict[str, Any] | None = None


class RoomUpdateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=80)
    vibe_id: str | None = None
    custom_query: str | None = Field(default=None, max_length=60)
    fairness_mode: Literal["balanced", "min_total", "min_max"] | None = None
    preferences: MeetupPreferencesIn | None = None


class VoteRequest(BaseModel):
    place_id: str = Field(..., min_length=1, max_length=80)
    voter_name: str = Field(default="Guest", max_length=40)
    place_name: str = Field(default="", max_length=120)


def create_app(
    osm_client: OSMClient | None = None,
    store: RoomStore | None = None,
    rate_limit_enabled: bool | None = None,
    discover_rpm: int | None = None,
    geocode_rpm: int | None = None,
    room_rpm: int | None = None,
    support_url: str | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application."""
    is_prod = os.getenv("ENVIRONMENT", "").strip().lower() == "production"
    expose_docs = _env_bool("EXPOSE_API_DOCS", default=not is_prod)
    trust_proxy = _env_bool("TRUST_PROXY", default=True)
    rl_enabled = _env_bool("RATE_LIMIT_ENABLED", default=True) if rate_limit_enabled is None else rate_limit_enabled
    resolved_support_url = _sanitize_support_url(
        os.getenv("SUPPORT_URL", "") if support_url is None else support_url
    )

    application = FastAPI(
        title="MidMeet — Let's Meet Somewhere",
        description="Find a fair middle-ground meeting spot for groups. Developed by Harsh Mistry (https://mistry-harsh.vercel.app/).",
        version="1.0.0",
        contact={"name": "Harsh Mistry", "url": "https://mistry-harsh.vercel.app/"},
        docs_url="/docs" if expose_docs else None,
        redoc_url="/redoc" if expose_docs else None,
        openapi_url="/openapi.json" if expose_docs else None,
    )

    allowed_origins = [
        o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()
    ]
    if allowed_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=allowed_origins,
            allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Content-Type", "X-Participant-Token"],
        )

    osm = osm_client or OSMClient()
    room_ttl_days = _env_int("ROOM_TTL_DAYS", 1, minimum=0)
    room_store = store or RoomStore(BASE_DIR / "data" / "rooms.db", room_ttl_days=room_ttl_days)

    if is_prod and getattr(osm, "google_api_key", "") and getattr(osm, "browser_maps_key", "") == getattr(osm, "google_api_key", ""):
        logger.warning(
            "GOOGLE_MAPS_BROWSER_KEY is not separated from server GOOGLE_PLACES_API_KEY; "
            "configure distinct restricted keys for public production."
        )

    discover_limiter = SlidingWindowRateLimiter(
        discover_rpm if discover_rpm is not None else _env_int("DISCOVER_RPM", 20)
    )
    geocode_limiter = SlidingWindowRateLimiter(
        geocode_rpm if geocode_rpm is not None else _env_int("GEOCODE_RPM", 45)
    )
    room_limiter = SlidingWindowRateLimiter(
        room_rpm if room_rpm is not None else _env_int("ROOM_RPM", 60)
    )
    broadcaster = RoomBroadcaster()

    def _rate_limit_dep(limiter: SlidingWindowRateLimiter):
        async def _check(request: Request) -> None:
            if not rl_enabled:
                return
            ip = _client_ip(request, trust_proxy=trust_proxy)
            allowed, retry_after = limiter.check(ip)
            if not allowed:
                raise HTTPException(
                    status_code=429,
                    detail="Too many requests. Please slow down and try again shortly.",
                    headers={"Retry-After": str(retry_after)},
                )

        return _check

    limit_discover = Depends(_rate_limit_dep(discover_limiter))
    limit_geocode = Depends(_rate_limit_dep(geocode_limiter))
    limit_room = Depends(_rate_limit_dep(room_limiter))

    @application.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "geolocation=(self), microphone=(), camera=()")
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        elif request.url.path == "/" or request.url.path.startswith("/static/"):
            response.headers.setdefault("Cache-Control", "no-cache")
        return response

    if STATIC_DIR.exists():
        application.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @application.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @application.get("/api/health")
    async def health() -> dict[str, str]:
        try:
            room_store.health_check()
        except Exception as exc:
            logger.error("Health check failed: %s", exc)
            raise HTTPException(status_code=503, detail="Database unavailable") from exc
        return {"status": "ok", "places_provider": getattr(osm, "active_provider", "osm")}

    @application.get("/api/config")
    async def get_config() -> dict[str, str]:
        browser_key = getattr(osm, "browser_maps_key", getattr(osm, "google_api_key", ""))
        return {
            "map_provider": "google" if browser_key else "osm",
            "google_maps_api_key": browser_key,
            "support_url": resolved_support_url,
        }

    @application.get("/api/vibes")
    async def get_vibes() -> dict:
        return {"vibes": list_vibes(), "preferences": list_preferences()}

    @application.get("/api/geocode", dependencies=[limit_geocode])
    async def geocode(
        q: str = Query(..., min_length=2, max_length=120),
        limit: int = Query(5, ge=1, le=10),
    ) -> dict:
        try:
            results = await osm.geocode_search(q, limit=limit)
            return {"results": results}
        except Exception as exc:
            logger.warning("Geocoding failed: %s", exc)
            raise HTTPException(
                status_code=502,
                detail="Location search is temporarily unavailable. Please try again.",
            ) from exc

    @application.get("/api/reverse", dependencies=[limit_geocode])
    async def reverse(
        lat: float = Query(..., ge=-90.0, le=90.0),
        lon: float = Query(..., ge=-180.0, le=180.0),
    ) -> dict[str, str]:
        label = await osm.reverse_geocode(lat, lon)
        return {"label": label}

    @application.post("/api/discover", dependencies=[limit_discover])
    async def discover_places(payload: DiscoverRequest) -> dict:
        geo_points = [
            GeoPoint(
                id=p.id or f"p-{idx + 1}",
                name=p.name or f"Friend {idx + 1}",
                lat=p.lat,
                lon=p.lon,
                color=p.color or PARTICIPANT_COLORS[idx % len(PARTICIPANT_COLORS)],
            )
            for idx, p in enumerate(payload.participants)
        ]

        center_lat, center_lon = compute_fair_center(geo_points, mode=payload.fairness_mode)
        radius_m = payload.radius_m or suggest_search_radius_m(geo_points, center_lat, center_lon)

        center_metrics = evaluate_location(
            center_lat,
            center_lon,
            center_lat,
            center_lon,
            geo_points,
            mode=payload.fairness_mode,
        )

        prefs = payload.preferences.model_dump()
        warning = ""
        raw_places: list[dict] = []
        used_radius_m = radius_m
        try:
            raw_places = await osm.fetch_places(
                center_lat,
                center_lon,
                radius_m,
                vibe_id=payload.vibe_id,
                custom_query=payload.custom_query,
                preferences=prefs,
            )
            if len(raw_places) < 4 and payload.radius_m is None and radius_m < 10000:
                widened = min(12000, radius_m * 2)
                raw_places = await osm.fetch_places(
                    center_lat,
                    center_lon,
                    widened,
                    vibe_id=payload.vibe_id,
                    custom_query=payload.custom_query,
                    preferences=prefs,
                )
                used_radius_m = widened
        except Exception as exc:
            warning = str(exc)

        max_allowed_km = max(5.0, (used_radius_m / 1000.0) * 1.6)
        raw_places = [
            place
            for place in raw_places
            if haversine_km(center_lat, center_lon, float(place["lat"]), float(place["lon"])) <= max_allowed_km
        ]

        scored_places = []
        for place in raw_places:
            metrics = evaluate_location(
                place["lat"],
                place["lon"],
                center_lat,
                center_lon,
                geo_points,
                mode=payload.fairness_mode,
                metadata_bonus=place.get("metadata_bonus", 0.0),
            )
            scored_places.append({**place, **metrics})

        scored_places.sort(key=lambda item: (-item["rank_score"], item["max_km"], item["avg_km"]))
        candidates = scored_places[:25]

        async def _safe_route_matrix():
            if not hasattr(osm, "fetch_route_matrix"):
                return None
            origins = [(p.lat, p.lon) for p in geo_points]
            destinations = [(center_lat, center_lon)] + [
                (float(pl["lat"]), float(pl["lon"])) for pl in candidates
            ]
            try:
                return await osm.fetch_route_matrix(origins, destinations)
            except Exception:
                return None

        center_label, route_matrix = await asyncio.gather(
            osm.reverse_geocode(center_lat, center_lon),
            _safe_route_matrix(),
        )

        if route_matrix and len(route_matrix) == len(geo_points) and route_matrix[0] and len(route_matrix[0]) == len(candidates) + 1:
            center_legs = [route_matrix[p_idx][0] for p_idx in range(len(geo_points))]
            center_metrics = evaluate_location(
                center_lat,
                center_lon,
                center_lat,
                center_lon,
                geo_points,
                mode=payload.fairness_mode,
                route_legs=center_legs,
            )
            for c_idx, item in enumerate(candidates):
                legs = [route_matrix[p_idx][c_idx + 1] for p_idx in range(len(geo_points))]
                item.update(
                    evaluate_location(
                        item["lat"],
                        item["lon"],
                        center_lat,
                        center_lon,
                        geo_points,
                        mode=payload.fairness_mode,
                        metadata_bonus=item.get("metadata_bonus", 0.0),
                        route_legs=legs,
                    )
                )
            candidates.sort(key=lambda item: (-item["rank_score"], item["max_km"], item["avg_km"]))

        distance_mode = (
            "route"
            if any(p.get("distance_mode") == "route" for p in candidates)
            else center_metrics.get("distance_mode", "straight")
        )

        result = {
            "center": {
                "lat": round(center_lat, 6),
                "lon": round(center_lon, 6),
                "label": center_label,
                **center_metrics,
            },
            "search_radius_m": used_radius_m,
            "fairness_mode": payload.fairness_mode,
            "vibe_id": payload.vibe_id,
            "custom_query": payload.custom_query,
            "provider": getattr(osm, "active_provider", "osm"),
            "distance_mode": distance_mode,
            "places": candidates,
            "warning": warning,
        }
        if payload.room_id:
            updated_room = room_store.set_room_discovery(
                payload.room_id,
                result,
                vibe_id=payload.vibe_id,
                custom_query=payload.custom_query,
                fairness_mode=payload.fairness_mode,
                preferences=prefs,
            )
            if updated_room is not None:
                broadcaster.publish(payload.room_id, updated_room)
        return result

    @application.post("/api/rooms", dependencies=[limit_room])
    async def create_room(
        payload: RoomCreateRequest,
        x_participant_token: str | None = Header(default=None, alias="X-Participant-Token"),
    ) -> dict:
        room = room_store.create_room(
            title=payload.title,
            vibe_id=payload.vibe_id,
            custom_query=payload.custom_query,
            fairness_mode=payload.fairness_mode,
            participants=[p.model_dump() for p in payload.participants],
            preferences=payload.preferences.model_dump(),
            owner_token=payload.owner_token or x_participant_token,
            discovery=payload.discovery,
        )
        return {"room": room}

    @application.delete("/api/rooms/{room_id}", dependencies=[limit_room])
    async def close_room(
        room_id: str,
        x_participant_token: str | None = Header(default=None, alias="X-Participant-Token"),
    ) -> dict:
        try:
            closed = room_store.close_room(room_id, owner_token=x_participant_token)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        if not closed:
            raise HTTPException(status_code=404, detail="Room not found")
        broadcaster.publish_event(room_id, "room_closed", {"room_id": room_id})
        return {"closed": True, "room_id": room_id}

    async def _resolve_missing_vote_places(room: dict) -> dict:
        votes = room.get("votes") or {}
        vote_places = room.setdefault("vote_places", {})
        missing = [pid for pid in votes if not vote_places.get(pid)][:10]
        if not missing or not hasattr(osm, "lookup_place_name"):
            return room
        results = await asyncio.gather(
            *(osm.lookup_place_name(pid) for pid in missing),
            return_exceptions=True,
        )
        resolved: dict[str, str] = {}
        for pid, res in zip(missing, results):
            if isinstance(res, str) and res.strip():
                resolved[pid] = res.strip()[:120]
        if resolved:
            room_store.set_vote_place_names(room["id"], resolved)
            vote_places.update(resolved)
        return room

    @application.get("/api/rooms/{room_id}", dependencies=[limit_room])
    async def get_room(room_id: str) -> dict:
        room = room_store.get_room(room_id)
        if room is None:
            raise HTTPException(status_code=404, detail="Room not found")
        await _resolve_missing_vote_places(room)
        return {"room": room}

    @application.get("/api/rooms/{room_id}/events", dependencies=[limit_room])
    async def room_events(room_id: str, request: Request, once: bool = Query(False)) -> StreamingResponse:
        room = room_store.get_room(room_id)
        if room is None:
            raise HTTPException(status_code=404, detail="Room not found")
        await _resolve_missing_vote_places(room)

        queue = broadcaster.subscribe(room_id)

        async def event_stream():
            try:
                yield f"event: room\ndata: {json.dumps(room)}\n\n"
                if once:
                    return
                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        msg = await asyncio.wait_for(queue.get(), timeout=25.0)
                        yield msg
                    except asyncio.TimeoutError:
                        yield ": keepalive\n\n"
            except asyncio.CancelledError:
                pass
            finally:
                broadcaster.unsubscribe(room_id, queue)

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @application.patch("/api/rooms/{room_id}", dependencies=[limit_room])
    async def update_room(room_id: str, payload: RoomUpdateRequest) -> dict:
        room = room_store.update_room(
            room_id,
            title=payload.title,
            vibe_id=payload.vibe_id,
            custom_query=payload.custom_query,
            fairness_mode=payload.fairness_mode,
            preferences=payload.preferences.model_dump() if payload.preferences is not None else None,
        )
        if room is None:
            raise HTTPException(status_code=404, detail="Room not found")
        broadcaster.publish(room_id, room)
        return {"room": room}

    @application.post("/api/rooms/{room_id}/participants", dependencies=[limit_room])
    async def add_participant(
        room_id: str,
        payload: ParticipantIn,
        x_participant_token: str | None = Header(default=None, alias="X-Participant-Token"),
    ) -> dict:
        room = room_store.add_participant(
            room_id,
            name=payload.name,
            label=payload.label,
            lat=payload.lat,
            lon=payload.lon,
            color=payload.color or None,
            participant_id=payload.id or None,
            owner_token=payload.owner_token or x_participant_token,
        )
        if room is None:
            raise HTTPException(status_code=404, detail="Room not found")
        broadcaster.publish(room_id, room)
        return {"room": room}

    @application.patch("/api/rooms/{room_id}/participants/{participant_id}", dependencies=[limit_room])
    async def update_participant(
        room_id: str,
        participant_id: str,
        payload: ParticipantUpdateIn,
        x_participant_token: str | None = Header(default=None, alias="X-Participant-Token"),
    ) -> dict:
        try:
            room = room_store.update_participant(
                room_id,
                participant_id,
                name=payload.name,
                label=payload.label,
                lat=payload.lat,
                lon=payload.lon,
                owner_token=x_participant_token,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        if room is None:
            raise HTTPException(status_code=404, detail="Room or participant not found")
        broadcaster.publish(room_id, room)
        return {"room": room}

    @application.delete("/api/rooms/{room_id}/participants/{participant_id}", dependencies=[limit_room])
    async def remove_participant(
        room_id: str,
        participant_id: str,
        x_participant_token: str | None = Header(default=None, alias="X-Participant-Token"),
    ) -> dict:
        try:
            room = room_store.remove_participant(
                room_id,
                participant_id,
                owner_token=x_participant_token,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        if room is None:
            raise HTTPException(status_code=404, detail="Room not found")
        broadcaster.publish(room_id, room)
        return {"room": room}

    @application.post("/api/rooms/{room_id}/vote", dependencies=[limit_room])
    async def toggle_vote(room_id: str, payload: VoteRequest) -> dict:
        votes = room_store.toggle_vote(
            room_id,
            payload.place_id,
            payload.voter_name,
            place_name=payload.place_name,
        )
        if votes is None:
            raise HTTPException(status_code=404, detail="Room not found")
        room = room_store.get_room(room_id)
        if room is not None:
            broadcaster.publish(room_id, room)
        return {"votes": votes, "vote_places": room["vote_places"] if room else {}}

    return application


app = create_app()
