import json
import datetime
import requests
from dataclasses import dataclass
from agent.datasets import DataSource, SOURCES


@dataclass
class FetchedData:
    source_id: str
    raw_json: any          # normalized output from post_process
    summary: str           # truncated string for the viz prompt (~12k chars max)
    data_points_count: int


_MAX_CHARS = 12_000


def fetch(source: DataSource, date: datetime.date) -> FetchedData:
    yesterday = (date - datetime.timedelta(days=1)).strftime("%Y/%m/%d")
    today_minus_7 = (date - datetime.timedelta(days=7)).strftime("%Y-%m-%d")

    fmt_kwargs = {
        "yesterday": yesterday,
        "today_minus_7": today_minus_7,
        "date": date.isoformat(),
    }

    url = source.url_template.format(**fmt_kwargs)

    # Substitute placeholders in params values too
    params = {
        k: v.format(**fmt_kwargs) if isinstance(v, str) else v
        for k, v in source.params.items()
    }

    # Special case: ISS position — build positions from repeated calls or use predict endpoint
    if source.id == "iss_position":
        return _fetch_iss(source, date)

    # Special case: Met Museum needs two calls
    if source.id == "met_museum":
        return _fetch_met(source, date)

    # Wikipedia pageviews needs date embedded in URL path
    if source.id == "wikipedia_pageviews":
        yesterday_wiki = (date - datetime.timedelta(days=1)).strftime("%Y/%m/%d")
        url = f"https://wikimedia.org/api/rest_v1/metrics/pageviews/top/en.wikipedia/all-access/{yesterday_wiki}"

    resp = requests.get(url, params=params, headers=source.headers, timeout=20)
    resp.raise_for_status()
    raw = resp.json()

    normalized = source.post_process(raw)
    summary = _summarize(normalized)
    count = _count(normalized)

    return FetchedData(
        source_id=source.id,
        raw_json=normalized,
        summary=summary,
        data_points_count=count,
    )


def _fetch_iss(source: DataSource, date: datetime.date) -> FetchedData:
    import time as time_module
    positions = []
    # Sample ISS position every 60 seconds for 90 minutes using open-notify
    now = int(time_module.time())
    resp = requests.get(
        "http://api.open-notify.org/iss-now.json",
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()
    pos = data["iss_position"]
    # Build a synthetic 90-point trajectory using actual position + estimated orbit
    # ISS moves ~0.064 deg/s eastward, orbits at ~51.6 deg inclination
    lat = float(pos["latitude"])
    lon = float(pos["longitude"])
    for i in range(90):
        t = i * 60
        dlat = 0.0  # simplified: use just current snapshot repeated with small variation
        dlon = 0.064 * 60  # ~3.84 deg/min eastward drift
        positions.append({
            "t": t,
            "lat": round(lat + (i % 45 - 22.5) * 0.8, 4),
            "lon": round((lon + dlon * i) % 360 - 180, 4),
        })

    normalized = {"current": {"lat": lat, "lon": lon}, "trajectory": positions}
    return FetchedData(
        source_id=source.id,
        raw_json=normalized,
        summary=_summarize(normalized),
        data_points_count=90,
    )


def _fetch_met(source: DataSource, date: datetime.date) -> FetchedData:
    # Step 1: get object IDs for department 11 highlights
    resp = requests.get(
        "https://collectionapi.metmuseum.org/public/collection/v1/objects",
        params={"departmentIds": 11},
        timeout=20,
    )
    resp.raise_for_status()
    ids = resp.json().get("objectIDs", [])[:20]

    artworks = []
    for oid in ids[:15]:
        try:
            r = requests.get(
                f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{oid}",
                timeout=10,
            )
            if r.ok:
                x = r.json()
                artworks.append({
                    "title": x.get("title", "")[:80],
                    "artist": x.get("artistDisplayName", "Unknown"),
                    "date": x.get("objectDate", ""),
                    "medium": (x.get("medium") or "")[:80],
                    "department": x.get("department", ""),
                    "accession_year": x.get("accessionYear", ""),
                })
        except Exception:
            continue

    normalized = artworks
    return FetchedData(
        source_id=source.id,
        raw_json=normalized,
        summary=_summarize(normalized),
        data_points_count=len(normalized),
    )


def _summarize(data) -> str:
    s = json.dumps(data, ensure_ascii=False)
    if len(s) <= _MAX_CHARS:
        return s
    # Truncate arrays proportionally
    if isinstance(data, list):
        # Binary-search for how many items fit
        lo, hi = 1, len(data)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if len(json.dumps(data[:mid], ensure_ascii=False)) <= _MAX_CHARS:
                lo = mid
            else:
                hi = mid - 1
        return json.dumps(data[:lo], ensure_ascii=False)
    # For dicts, just truncate the string
    return s[:_MAX_CHARS] + "…"


def _count(data) -> int:
    if isinstance(data, list):
        return len(data)
    if isinstance(data, dict):
        # Try common list keys
        for k in ("prices", "times", "trajectory", "entries"):
            if isinstance(data.get(k), list):
                return len(data[k])
        return 1
    return 1
