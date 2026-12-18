"""Lightweight SQLite persistence for shareable group meetup rooms and votes."""

from __future__ import annotations

import json
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

PARTICIPANT_COLORS = (
    "#ef4444",
    "#3b82f6",
    "#10b981",
    "#f59e0b",
    "#8b5cf6",
    "#ec4899",
    "#06b6d4",
    "#f97316",
    "#6366f1",
    "#14b8a6",
)


class RoomStore:
    """Manages shareable group meetup rooms in a local SQLite database."""

    def __init__(self, db_path: str | Path = "data/rooms.db", room_ttl_days: int = 1) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.room_ttl_days = max(0, int(room_ttl_days))
        self._init_db()
        if self.room_ttl_days > 0:
            self.cleanup_expired_rooms(self.room_ttl_days)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 5000")
        conn.execute("PRAGMA synchronous = NORMAL")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS rooms (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    vibe_id TEXT NOT NULL DEFAULT 'talk',
                    custom_query TEXT NOT NULL DEFAULT '',
                    fairness_mode TEXT NOT NULL DEFAULT 'balanced',
                    preferences_json TEXT NOT NULL DEFAULT '{}',
                    discovery_json TEXT NOT NULL DEFAULT '',
                    owner_token TEXT NOT NULL DEFAULT '',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_rooms_updated_at ON rooms(updated_at);

                CREATE TABLE IF NOT EXISTS participants (
                    id TEXT PRIMARY KEY,
                    room_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    label TEXT NOT NULL DEFAULT '',
                    lat REAL NOT NULL,
                    lon REAL NOT NULL,
                    color TEXT NOT NULL,
                    owner_token TEXT NOT NULL DEFAULT '',
                    created_at REAL NOT NULL,
                    FOREIGN KEY (room_id) REFERENCES rooms(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS votes (
                    room_id TEXT NOT NULL,
                    place_id TEXT NOT NULL,
                    voter_name TEXT NOT NULL,
                    place_name TEXT NOT NULL DEFAULT '',
                    created_at REAL NOT NULL,
                    PRIMARY KEY (room_id, place_id, voter_name),
                    FOREIGN KEY (room_id) REFERENCES rooms(id) ON DELETE CASCADE
                );
                """
            )
            cols = {row["name"] for row in conn.execute("PRAGMA table_info(rooms)").fetchall()}
            if "preferences_json" not in cols:
                conn.execute("ALTER TABLE rooms ADD COLUMN preferences_json TEXT NOT NULL DEFAULT '{}'")
            if "discovery_json" not in cols:
                conn.execute("ALTER TABLE rooms ADD COLUMN discovery_json TEXT NOT NULL DEFAULT ''")
            if "owner_token" not in cols:
                conn.execute("ALTER TABLE rooms ADD COLUMN owner_token TEXT NOT NULL DEFAULT ''")
            p_cols = {row["name"] for row in conn.execute("PRAGMA table_info(participants)").fetchall()}
            if "owner_token" not in p_cols:
                conn.execute("ALTER TABLE participants ADD COLUMN owner_token TEXT NOT NULL DEFAULT ''")
            v_cols = {row["name"] for row in conn.execute("PRAGMA table_info(votes)").fetchall()}
            if "place_name" not in v_cols:
                conn.execute("ALTER TABLE votes ADD COLUMN place_name TEXT NOT NULL DEFAULT ''")

    @staticmethod
    def _normalize_preferences(prefs: dict[str, Any] | None) -> dict[str, Any]:
        raw = prefs or {}
        return {
            "budget": str(raw.get("budget") or ""),
            "place_types": [str(x) for x in (raw.get("place_types") or [])][:8],
            "seating": [str(x) for x in (raw.get("seating") or [])][:6],
            "ambience": [str(x) for x in (raw.get("ambience") or [])][:6],
            "occasion": str(raw.get("occasion") or ""),
            "open_now": bool(raw.get("open_now")),
        }

    def health_check(self) -> bool:
        """Verify SQLite connection is readable."""
        with self._connect() as conn:
            conn.execute("SELECT 1").fetchone()
        return True

    def cleanup_expired_rooms(self, max_age_days: int = 1) -> int:
        """Delete inactive rooms older than max_age_days and return count removed."""
        if max_age_days <= 0:
            return 0
        cutoff = time.time() - (max_age_days * 86400)
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM rooms WHERE updated_at < ?", (cutoff,))
            return int(cur.rowcount or 0)

    def create_room(
        self,
        title: str = "Group Meetup",
        vibe_id: str = "talk",
        custom_query: str = "",
        fairness_mode: str = "balanced",
        participants: list[dict[str, Any]] | None = None,
        preferences: dict[str, Any] | None = None,
        owner_token: str | None = None,
        discovery: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        room_id = secrets.token_urlsafe(9).replace("-", "x").replace("_", "y")[:12]
        now = time.time()
        clean_title = (title or "Group Meetup").strip()[:80]
        clean_prefs = self._normalize_preferences(preferences)
        clean_owner = (owner_token or "").strip()[:64]
        discovery_json = json.dumps(discovery) if isinstance(discovery, dict) else ""

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO rooms (id, title, vibe_id, custom_query, fairness_mode, preferences_json, discovery_json, owner_token, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    room_id,
                    clean_title,
                    vibe_id,
                    custom_query.strip(),
                    fairness_mode,
                    json.dumps(clean_prefs),
                    discovery_json,
                    clean_owner,
                    now,
                    now,
                ),
            )
            for idx, p in enumerate(participants or []):
                pid = (p.get("id") or f"p-{secrets.token_hex(4)}")[:24]
                color = p.get("color") or PARTICIPANT_COLORS[idx % len(PARTICIPANT_COLORS)]
                conn.execute(
                    """
                    INSERT INTO participants (id, room_id, name, label, lat, lon, color, owner_token, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        pid,
                        room_id,
                        (p.get("name") or f"Friend {idx + 1}").strip()[:40],
                        (p.get("label") or "").strip()[:100],
                        float(p["lat"]),
                        float(p["lon"]),
                        color,
                        str(p.get("owner_token") or "").strip()[:64],
                        now + idx * 0.001,
                    ),
                )

        room = self.get_room(room_id)
        assert room is not None
        return room

    def get_room(self, room_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM rooms WHERE id = ?", (room_id,)).fetchone()
            if row is None:
                return None

            if self.room_ttl_days > 0:
                cutoff = time.time() - (self.room_ttl_days * 86400)
                if float(row["updated_at"]) < cutoff:
                    conn.execute("DELETE FROM rooms WHERE id = ?", (room_id,))
                    return None

            p_rows = conn.execute(
                "SELECT id, name, label, lat, lon, color FROM participants WHERE room_id = ? ORDER BY created_at ASC",
                (room_id,),
            ).fetchall()

            v_rows = conn.execute(
                "SELECT place_id, voter_name, place_name FROM votes WHERE room_id = ? ORDER BY created_at ASC",
                (room_id,),
            ).fetchall()

        votes: dict[str, list[str]] = {}
        vote_places: dict[str, str] = {}
        for vr in v_rows:
            votes.setdefault(vr["place_id"], []).append(vr["voter_name"])
            pname = (vr["place_name"] or "").strip()
            if pname:
                vote_places[vr["place_id"]] = pname

        try:
            stored_prefs = json.loads(row["preferences_json"] or "{}")
        except (KeyError, TypeError, ValueError):
            stored_prefs = {}

        stored_discovery: dict[str, Any] | None = None
        raw_discovery = row["discovery_json"] or ""
        if raw_discovery:
            try:
                parsed_discovery = json.loads(raw_discovery)
                if isinstance(parsed_discovery, dict):
                    stored_discovery = parsed_discovery
            except (KeyError, TypeError, ValueError):
                stored_discovery = None

        return {
            "id": row["id"],
            "title": row["title"],
            "vibe_id": row["vibe_id"],
            "custom_query": row["custom_query"],
            "fairness_mode": row["fairness_mode"],
            "preferences": self._normalize_preferences(stored_prefs),
            "discovery": stored_discovery,
            "participants": [dict(p) for p in p_rows],
            "votes": votes,
            "vote_places": vote_places,
        }

    def update_room(
        self,
        room_id: str,
        title: str | None = None,
        vibe_id: str | None = None,
        custom_query: str | None = None,
        fairness_mode: str | None = None,
        preferences: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        room = self.get_room(room_id)
        if room is None:
            return None

        next_prefs = self._normalize_preferences(preferences) if preferences is not None else room["preferences"]

        with self._connect() as conn:
            conn.execute(
                """
                UPDATE rooms
                SET title = ?, vibe_id = ?, custom_query = ?, fairness_mode = ?, preferences_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    (title if title is not None else room["title"]).strip()[:80],
                    vibe_id if vibe_id is not None else room["vibe_id"],
                    (custom_query if custom_query is not None else room["custom_query"]).strip(),
                    fairness_mode if fairness_mode is not None else room["fairness_mode"],
                    json.dumps(next_prefs),
                    time.time(),
                    room_id,
                ),
            )
        return self.get_room(room_id)

    def set_room_discovery(
        self,
        room_id: str,
        discovery: dict[str, Any],
        vibe_id: str | None = None,
        custom_query: str | None = None,
        fairness_mode: str | None = None,
        preferences: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Persist the latest spot search results (and active search settings) on a room."""
        room = self.get_room(room_id)
        if room is None:
            return None

        next_prefs = self._normalize_preferences(preferences) if preferences is not None else room["preferences"]
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE rooms
                SET vibe_id = ?, custom_query = ?, fairness_mode = ?, preferences_json = ?, discovery_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    vibe_id if vibe_id is not None else room["vibe_id"],
                    (custom_query if custom_query is not None else room["custom_query"]).strip(),
                    fairness_mode if fairness_mode is not None else room["fairness_mode"],
                    json.dumps(next_prefs),
                    json.dumps(discovery),
                    time.time(),
                    room_id,
                ),
            )
        return self.get_room(room_id)

    def add_participant(
        self,
        room_id: str,
        name: str,
        label: str,
        lat: float,
        lon: float,
        color: str | None = None,
        participant_id: str | None = None,
        owner_token: str | None = None,
    ) -> dict[str, Any] | None:
        room = self.get_room(room_id)
        if room is None:
            return None

        pid = (participant_id or f"p-{secrets.token_hex(4)}").strip()[:24]
        if not pid:
            pid = f"p-{secrets.token_hex(4)}"
        chosen_color = color or PARTICIPANT_COLORS[len(room["participants"]) % len(PARTICIPANT_COLORS)]
        clean_owner = (owner_token or "").strip()[:64]
        now = time.time()

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO participants (id, room_id, name, label, lat, lon, color, owner_token, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pid,
                    room_id,
                    (name or "Friend").strip()[:40],
                    (label or "").strip()[:100],
                    float(lat),
                    float(lon),
                    chosen_color,
                    clean_owner,
                    now,
                ),
            )
            conn.execute("UPDATE rooms SET updated_at = ? WHERE id = ?", (now, room_id))

        return self.get_room(room_id)

    def set_room_discovery(
        self,
        room_id: str,
        discovery: dict[str, Any],
        vibe_id: str | None = None,
        custom_query: str | None = None,
        fairness_mode: str | None = None,
        preferences: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Persist the latest spot search results (and active search settings) on a room."""
        room = self.get_room(room_id)
        if room is None:
            return None

        next_prefs = self._normalize_preferences(preferences) if preferences is not None else room["preferences"]
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE rooms
                SET vibe_id = ?, custom_query = ?, fairness_mode = ?, preferences_json = ?, discovery_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    vibe_id if vibe_id is not None else room["vibe_id"],
                    (custom_query if custom_query is not None else room["custom_query"]).strip(),
                    fairness_mode if fairness_mode is not None else room["fairness_mode"],
                    json.dumps(next_prefs),
                    json.dumps(discovery),
                    time.time(),
                    room_id,
                ),
            )
        return self.get_room(room_id)

    @staticmethod
    def _verify_owner_token(stored_token: str, provided_token: str | None) -> None:
        if stored_token and not secrets.compare_digest(stored_token, (provided_token or "").strip()):
            raise PermissionError("You can only modify your own location.")

    def update_participant(
        self,
        room_id: str,
        participant_id: str,
        name: str | None = None,
        label: str | None = None,
        lat: float | None = None,
        lon: float | None = None,
        owner_token: str | None = None,
    ) -> dict[str, Any] | None:
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id, name, label, lat, lon, owner_token FROM participants WHERE room_id = ? AND id = ?",
                (room_id, participant_id),
            ).fetchone()
            if existing is None:
                return None
            self._verify_owner_token(existing["owner_token"] or "", owner_token)

            next_name = (name if name is not None else existing["name"]).strip()[:40] or existing["name"]
            next_label = (label if label is not None else existing["label"]).strip()[:100]
            next_lat = float(lat) if lat is not None else float(existing["lat"])
            next_lon = float(lon) if lon is not None else float(existing["lon"])
            now = time.time()

            conn.execute(
                """
                UPDATE participants
                SET name = ?, label = ?, lat = ?, lon = ?
                WHERE room_id = ? AND id = ?
                """,
                (next_name, next_label, next_lat, next_lon, room_id, participant_id),
            )
            conn.execute("UPDATE rooms SET updated_at = ? WHERE id = ?", (now, room_id))

        return self.get_room(room_id)

    def set_room_discovery(
        self,
        room_id: str,
        discovery: dict[str, Any],
        vibe_id: str | None = None,
        custom_query: str | None = None,
        fairness_mode: str | None = None,
        preferences: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Persist the latest spot search results (and active search settings) on a room."""
        room = self.get_room(room_id)
        if room is None:
            return None

        next_prefs = self._normalize_preferences(preferences) if preferences is not None else room["preferences"]
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE rooms
                SET vibe_id = ?, custom_query = ?, fairness_mode = ?, preferences_json = ?, discovery_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    vibe_id if vibe_id is not None else room["vibe_id"],
                    (custom_query if custom_query is not None else room["custom_query"]).strip(),
                    fairness_mode if fairness_mode is not None else room["fairness_mode"],
                    json.dumps(next_prefs),
                    json.dumps(discovery),
                    time.time(),
                    room_id,
                ),
            )
        return self.get_room(room_id)

    def remove_participant(
        self,
        room_id: str,
        participant_id: str,
        owner_token: str | None = None,
    ) -> dict[str, Any] | None:
        room = self.get_room(room_id)
        if room is None:
            return None

        with self._connect() as conn:
            existing = conn.execute(
                "SELECT owner_token FROM participants WHERE room_id = ? AND id = ?",
                (room_id, participant_id),
            ).fetchone()
            if existing is not None:
                self._verify_owner_token(existing["owner_token"] or "", owner_token)
            conn.execute(
                "DELETE FROM participants WHERE room_id = ? AND id = ?",
                (room_id, participant_id),
            )
            conn.execute("UPDATE rooms SET updated_at = ? WHERE id = ?", (time.time(), room_id))

        return self.get_room(room_id)

    def set_room_discovery(
        self,
        room_id: str,
        discovery: dict[str, Any],
        vibe_id: str | None = None,
        custom_query: str | None = None,
        fairness_mode: str | None = None,
        preferences: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Persist the latest spot search results (and active search settings) on a room."""
        room = self.get_room(room_id)
        if room is None:
            return None

        next_prefs = self._normalize_preferences(preferences) if preferences is not None else room["preferences"]
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE rooms
                SET vibe_id = ?, custom_query = ?, fairness_mode = ?, preferences_json = ?, discovery_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    vibe_id if vibe_id is not None else room["vibe_id"],
                    (custom_query if custom_query is not None else room["custom_query"]).strip(),
                    fairness_mode if fairness_mode is not None else room["fairness_mode"],
                    json.dumps(next_prefs),
                    json.dumps(discovery),
                    time.time(),
                    room_id,
                ),
            )
        return self.get_room(room_id)

    def set_vote_place_names(self, room_id: str, names_by_place: dict[str, str]) -> None:
        if not names_by_place:
            return
        with self._connect() as conn:
            for pid, pname in names_by_place.items():
                clean_place = (pname or "").strip()[:120]
                if not clean_place:
                    continue
                conn.execute(
                    """
                    UPDATE votes
                    SET place_name = ?
                    WHERE room_id = ? AND place_id = ? AND (place_name = '' OR place_name IS NULL)
                    """,
                    (clean_place, room_id, pid),
                )

    def close_room(self, room_id: str, owner_token: str | None = None) -> bool:
        with self._connect() as conn:
            row = conn.execute("SELECT owner_token FROM rooms WHERE id = ?", (room_id,)).fetchone()
            if row is None:
                return False
            stored_owner = row["owner_token"] or ""
            if stored_owner and not secrets.compare_digest(stored_owner, (owner_token or "").strip()):
                raise PermissionError("Only the room creator can close this room.")
            conn.execute("DELETE FROM rooms WHERE id = ?", (room_id,))
            return True

    def toggle_vote(
        self,
        room_id: str,
        place_id: str,
        voter_name: str,
        place_name: str = "",
    ) -> dict[str, list[str]] | None:
        room = self.get_room(room_id)
        if room is None:
            return None

        clean_voter = (voter_name or "Guest").strip()[:40]
        clean_place = (place_name or "").strip()[:120]
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT 1 FROM votes WHERE room_id = ? AND place_id = ? AND voter_name = ?",
                (room_id, place_id, clean_voter),
            ).fetchone()
            if existing:
                conn.execute(
                    "DELETE FROM votes WHERE room_id = ? AND place_id = ? AND voter_name = ?",
                    (room_id, place_id, clean_voter),
                )
            else:
                conn.execute(
                    "INSERT INTO votes (room_id, place_id, voter_name, place_name, created_at) VALUES (?, ?, ?, ?, ?)",
                    (room_id, place_id, clean_voter, clean_place, time.time()),
                )
            if clean_place:
                conn.execute(
                    """
                    UPDATE votes
                    SET place_name = ?
                    WHERE room_id = ? AND place_id = ? AND (place_name = '' OR place_name IS NULL)
                    """,
                    (clean_place, room_id, place_id),
                )
            conn.execute("UPDATE rooms SET updated_at = ? WHERE id = ?", (time.time(), room_id))

        updated = self.get_room(room_id)
        return updated["votes"] if updated else None
