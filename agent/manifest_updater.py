import json
from pathlib import Path

_MANIFEST = Path(__file__).parent.parent / "docs" / "manifest.json"


def read() -> dict:
    if not _MANIFEST.exists():
        return {"version": 2, "entries": []}
    return json.loads(_MANIFEST.read_text(encoding="utf-8"))


def recent_source_ids(n: int = 14) -> list[str]:
    manifest = read()
    return [e["source_id"] for e in manifest["entries"][:n]]


def prepend(entry: dict) -> None:
    manifest = read()
    # Remove any existing entry for the same date (idempotent re-runs)
    manifest["entries"] = [e for e in manifest["entries"] if e.get("date") != entry["date"]]
    manifest["entries"].insert(0, entry)
    _MANIFEST.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def build_entry(
    date: str,
    title: str,
    description: str,
    source_id: str,
    source_name: str,
    thumb_color: str,
    data_points_count: int,
    pr_number: int | None = None,
    pr_url: str | None = None,
) -> dict:
    entry = {
        "date": date,
        "title": title,
        "description": description,
        "source_id": source_id,
        "source_name": source_name,
        "thumb_color": thumb_color or _color_from_date(date),
        "data_points_count": data_points_count,
    }
    if pr_number is not None:
        entry["pr_number"] = pr_number
        entry["pr_url"] = pr_url
    return entry


def _color_from_date(date: str) -> str:
    h = 0
    for c in date:
        h = (h * 31 + ord(c)) & 0xFFFF
    return f"hsl({h % 360}, 60%, 15%)"
