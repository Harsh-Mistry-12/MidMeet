"""Geographic fairness calculations and travel metrics."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable

EARTH_RADIUS_KM = 6371.0088


@dataclass(frozen=True)
class GeoPoint:
    """A labeled geographic coordinate."""

    lat: float
    lon: float
    name: str = ""
    id: str = ""
    color: str = ""


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return great-circle distance in kilometers between two WGS84 coordinates."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_KM * c


def estimate_eta_minutes(distance_km: float) -> int:
    """Estimate rough urban travel time in minutes from straight-line distance."""
    if distance_km <= 0.2:
        return 3
    if distance_km <= 1.0:
        # Walking pace (~4.8 km/h with 1.25x street detour factor)
        return max(4, round((distance_km * 1.25 / 4.8) * 60))
    if distance_km <= 3.0:
        # Short bike / transit / urban hop (~14 km/h effective)
        return max(8, round((distance_km * 1.3 / 14.0) * 60))
    # Urban car / metro (~26 km/h effective with 1.3x route factor)
    return max(12, round((distance_km * 1.3 / 26.0) * 60))


def spherical_centroid(points: Iterable[GeoPoint]) -> tuple[float, float]:
    """Compute the 3D spherical centroid projected back to (lat, lon)."""
    pts = list(points)
    if not pts:
        raise ValueError("At least one point is required.")
    if len(pts) == 1:
        return pts[0].lat, pts[0].lon

    x = y = z = 0.0
    for p in pts:
        lat_r = math.radians(p.lat)
        lon_r = math.radians(p.lon)
        x += math.cos(lat_r) * math.cos(lon_r)
        y += math.cos(lat_r) * math.sin(lon_r)
        z += math.sin(lat_r)

    n = float(len(pts))
    x /= n
    y /= n
    z /= n

    norm = math.sqrt(x * x + y * y + z * z)
    if norm < 1e-12:
        return pts[0].lat, pts[0].lon

    hyp = math.sqrt(x * x + y * y)
    lat = math.degrees(math.atan2(z, hyp))
    lon = math.degrees(math.atan2(y, x))
    return lat, lon


def _to_local_km(
    lat: float, lon: float, ref_lat: float, ref_lon: float
) -> tuple[float, float]:
    """Project (lat, lon) onto a local tangent plane in kilometers."""
    cos_ref = max(0.1, math.cos(math.radians(ref_lat)))
    d_lat = math.radians(lat - ref_lat)
    d_lon = _wrap_rad(math.radians(lon - ref_lon))
    x = EARTH_RADIUS_KM * d_lon * cos_ref
    y = EARTH_RADIUS_KM * d_lat
    return x, y


def _from_local_km(
    x: float, y: float, ref_lat: float, ref_lon: float
) -> tuple[float, float]:
    """Convert local tangent plane kilometers back to (lat, lon)."""
    cos_ref = max(0.1, math.cos(math.radians(ref_lat)))
    lat = ref_lat + math.degrees(y / EARTH_RADIUS_KM)
    lon = ref_lon + math.degrees(x / (EARTH_RADIUS_KM * cos_ref))
    lon = ((lon + 180.0) % 360.0) - 180.0
    lat = max(-89.9, min(89.9, lat))
    return lat, lon


def _wrap_rad(rad: float) -> float:
    return ((rad + math.pi) % (2.0 * math.pi)) - math.pi


def geometric_median(
    points: list[GeoPoint], max_iter: int = 200, tol: float = 1e-5
) -> tuple[float, float]:
    """Compute the geometric median minimizing total travel distance (Weiszfeld)."""
    if len(points) == 1:
        return points[0].lat, points[0].lon
    if len(points) == 2:
        return spherical_centroid(points)

    ref_lat, ref_lon = spherical_centroid(points)
    local_pts = [_to_local_km(p.lat, p.lon, ref_lat, ref_lon) for p in points]

    cx, cy = 0.0, 0.0
    for _ in range(max_iter):
        num_x = num_y = den = 0.0
        exact_hit = False
        for px, py in local_pts:
            dist = math.hypot(cx - px, cy - py)
            if dist < 1e-7:
                exact_hit = True
                continue
            w = 1.0 / dist
            num_x += w * px
            num_y += w * py
            den += w

        if den == 0.0:
            break
        if exact_hit:
            # Check subgradient condition when sitting directly on a participant
            rx = sum((cx - px) / max(1e-7, math.hypot(cx - px, cy - py)) for px, py in local_pts if math.hypot(cx - px, cy - py) >= 1e-7)
            ry = sum((cy - py) / max(1e-7, math.hypot(cx - px, cy - py)) for px, py in local_pts if math.hypot(cx - px, cy - py) >= 1e-7)
            if math.hypot(rx, ry) <= 1.0:
                break

        nx, ny = num_x / den, num_y / den
        step = math.hypot(nx - cx, ny - cy)
        cx, cy = nx, ny
        if step < tol:
            break

    return _from_local_km(cx, cy, ref_lat, ref_lon)


def minimax_center(points: list[GeoPoint], steps: int = 250) -> tuple[float, float]:
    """Compute a minimax center minimizing the longest single-person distance."""
    if len(points) == 1:
        return points[0].lat, points[0].lon
    if len(points) == 2:
        return spherical_centroid(points)

    ref_lat, ref_lon = spherical_centroid(points)
    local_pts = [_to_local_km(p.lat, p.lon, ref_lat, ref_lon) for p in points]

    # Bounding-box scale for step sizing
    xs = [p[0] for p in local_pts]
    ys = [p[1] for p in local_pts]
    scale = max(1.0, math.hypot(max(xs) - min(xs), max(ys) - min(ys)))

    cx, cy = 0.0, 0.0
    best_x, best_y = cx, cy
    best_max = max(math.hypot(cx - px, cy - py) for px, py in local_pts)

    for k in range(1, steps + 1):
        farthest_idx = max(
            range(len(local_pts)),
            key=lambda i: math.hypot(cx - local_pts[i][0], cy - local_pts[i][1]),
        )
        fx, fy = local_pts[farthest_idx]
        dist = math.hypot(fx - cx, fy - cy)
        if dist < 1e-7:
            break
        if dist < best_max:
            best_max = dist
            best_x, best_y = cx, cy

        step_size = (scale * 0.45) / math.sqrt(k)
        cx += step_size * ((fx - cx) / dist)
        cy += step_size * ((fy - cy) / dist)

    return _from_local_km(best_x, best_y, ref_lat, ref_lon)


def compute_fair_center(
    points: list[GeoPoint], mode: str = "balanced"
) -> tuple[float, float]:
    """Compute the ideal meeting coordinate according to the chosen fairness mode."""
    if not points:
        raise ValueError("At least one participant location is required.")
    if mode == "min_total":
        return geometric_median(points)
    if mode == "min_max":
        return minimax_center(points)

    # Default "balanced": blends outlier resistance (median) with max-commute equity
    gm_lat, gm_lon = geometric_median(points)
    mm_lat, mm_lon = minimax_center(points)
    ref_lat, ref_lon = gm_lat, gm_lon
    mm_x, mm_y = _to_local_km(mm_lat, mm_lon, ref_lat, ref_lon)
    return _from_local_km(0.35 * mm_x, 0.35 * mm_y, ref_lat, ref_lon)


def suggest_search_radius_m(points: list[GeoPoint], center_lat: float, center_lon: float) -> int:
    """Pick an appropriate venue search radius in meters from group spread."""
    if len(points) <= 1:
        return 2500
    distances = [haversine_km(p.lat, p.lon, center_lat, center_lon) for p in points]
    max_km = max(distances)
    if max_km <= 3.0:
        return 1800
    if max_km <= 10.0:
        return 3000
    if max_km <= 30.0:
        return 5000
    return 8000


def evaluate_location(
    target_lat: float,
    target_lon: float,
    center_lat: float,
    center_lon: float,
    participants: list[GeoPoint],
    mode: str = "balanced",
    metadata_bonus: float = 0.0,
    route_legs: list[tuple[float | None, float | None]] | None = None,
) -> dict:
    """Evaluate per-person distances (route-based when available) and a 0-100 fairness score."""
    per_person = []
    distances: list[float] = []
    routed_count = 0
    for idx, p in enumerate(participants):
        leg = route_legs[idx] if route_legs and idx < len(route_legs) else None
        leg_dist = leg[0] if leg else None
        leg_dur = leg[1] if leg else None
        if leg_dist is not None and leg_dist >= 0:
            d_km = float(leg_dist)
            eta_min = max(1, round(float(leg_dur))) if leg_dur is not None and leg_dur > 0 else estimate_eta_minutes(d_km)
            dist_source = "route"
            routed_count += 1
        else:
            d_km = haversine_km(p.lat, p.lon, target_lat, target_lon)
            eta_min = estimate_eta_minutes(d_km)
            dist_source = "straight"

        distances.append(d_km)
        per_person.append(
            {
                "id": p.id or f"p-{idx + 1}",
                "name": p.name or f"Person {idx + 1}",
                "color": p.color,
                "distance_km": round(d_km, 2),
                "eta_min": eta_min,
                "distance_source": dist_source,
            }
        )

    n = len(distances)
    total_km = sum(distances)
    avg_km = total_km / n
    max_km = max(distances)
    min_km = min(distances)
    spread_km = max_km - min_km
    variance = sum((d - avg_km) ** 2 for d in distances) / n
    std_km = math.sqrt(variance)

    center_offset_km = haversine_km(target_lat, target_lon, center_lat, center_lon)

    # Equity: penalizes large travel imbalance across friends
    scale = max(avg_km, 2.0)
    imbalance_ratio = (0.6 * std_km + 0.4 * spread_km) / (scale * 1.4)
    equity_score = max(0.0, 1.0 - min(1.0, imbalance_ratio))

    # Centrality: prefers venues near the mathematically fair center
    centrality_score = math.exp(-center_offset_km / max(2.5, scale * 0.9))

    if mode == "min_max":
        raw_score = 0.65 * equity_score + 0.35 * centrality_score
    elif mode == "min_total":
        raw_score = 0.35 * equity_score + 0.65 * centrality_score
    else:
        raw_score = 0.50 * equity_score + 0.50 * centrality_score

    fairness_score = max(1, min(100, round(raw_score * 100)))
    rank_score = fairness_score + metadata_bonus

    return {
        "fairness_score": fairness_score,
        "rank_score": round(rank_score, 2),
        "avg_km": round(avg_km, 2),
        "max_km": round(max_km, 2),
        "min_km": round(min_km, 2),
        "total_km": round(total_km, 2),
        "spread_km": round(spread_km, 2),
        "center_offset_km": round(center_offset_km, 2),
        "distance_mode": "route" if routed_count == len(participants) and routed_count > 0 else "straight",
        "per_person": per_person,
    }
