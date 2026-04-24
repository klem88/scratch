"""
Daily Viz Agent — orchestrates dataset picking, fetching, generation, and PR creation.

Usage:
  python -m agent.main                   # uses today's date
  python -m agent.main --date 2025-04-24 # backfill a specific date
  python -m agent.main --dry-run         # generate files but skip git/PR steps
"""

import argparse
import datetime
import sys
import json
from pathlib import Path

from agent import datasets, dataset_picker, fetcher, viz_generator, manifest_updater, pr_publisher


def _next_run_id(date_str: str) -> str:
    base = Path("docs") / "viz" / date_str
    if not base.exists():
        return date_str
    n = 2
    while (Path("docs") / "viz" / f"{date_str}-{n}").exists():
        n += 1
    return f"{date_str}-{n}"


def run(date: datetime.date, dry_run: bool = False) -> None:
    date_str = date.isoformat()
    run_id = _next_run_id(date_str)
    print(f"[daily-viz] Running for date: {date_str} (run_id: {run_id})")

    # 1. Pick dataset
    recent = manifest_updater.recent_source_ids(14)
    print(f"[daily-viz] Recent sources (last 14): {recent}")
    source_id = dataset_picker.pick(date, recent)
    source = datasets.SOURCES[source_id]
    print(f"[daily-viz] Picked source: {source_id} ({source.name})")

    # 2. Fetch data (retry with fallback sources on failure)
    tried = [source_id]
    data = None
    while data is None:
        print(f"[daily-viz] Fetching data from {source.name}…")
        try:
            data = fetcher.fetch(source, date)
            print(f"[daily-viz] Fetched {data.data_points_count} data points ({len(data.summary)} chars)")
        except Exception as e:
            print(f"[daily-viz] Fetch failed for {source_id}: {e}")
            fallback = next((s for s in datasets.SOURCES if s not in tried), None)
            if fallback is None:
                raise RuntimeError("All sources failed to fetch") from e
            source_id = fallback
            source = datasets.SOURCES[source_id]
            tried.append(source_id)
            print(f"[daily-viz] Falling back to: {source_id}")

    # 3. Write data.json
    out_dir = Path("docs") / "viz" / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    data_path = out_dir / "data.json"
    data_path.write_text(
        json.dumps(data.raw_json, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"[daily-viz] Wrote {data_path}")

    # 4. Generate visualization
    print("[daily-viz] Generating visualization with Claude…")
    html = viz_generator.generate(source, data, date_str)
    title = viz_generator.extract_title(html)
    description = viz_generator.extract_description(html)
    thumb_color = viz_generator.extract_thumb_color(html)
    print(f"[daily-viz] Title: {title!r}")

    viz_path = out_dir / "viz.html"
    viz_path.write_text(html, encoding="utf-8")
    print(f"[daily-viz] Wrote {viz_path} ({len(html)} chars)")

    # 5. Update manifest (without PR info yet)
    entry = manifest_updater.build_entry(
        date=run_id,
        title=title,
        description=description,
        source_id=source_id,
        source_name=source.name,
        thumb_color=thumb_color,
        data_points_count=data.data_points_count,
    )
    manifest_updater.prepend(entry)
    print("[daily-viz] Updated manifest.json")

    if dry_run:
        print("[daily-viz] --dry-run: skipping git/PR steps. Done.")
        return

    # 6. Create PR
    print("[daily-viz] Creating GitHub PR…")
    pr_number, pr_url = pr_publisher.publish(
        run_id=run_id,
        title=title,
        description=description,
        source_name=source.name,
        data_points_count=data.data_points_count,
    )
    print(f"[daily-viz] PR created: {pr_url}")

    # 7. Back-fill PR info into manifest
    if pr_number:
        entry["pr_number"] = pr_number
        entry["pr_url"] = pr_url
        manifest_updater.prepend(entry)
        print("[daily-viz] Manifest updated with PR info")

    print(f"[daily-viz] Done! {run_id}: {title!r}")


def main():
    parser = argparse.ArgumentParser(description="Daily Viz Agent")
    parser.add_argument("--date", help="Date to generate (YYYY-MM-DD). Defaults to today.")
    parser.add_argument("--dry-run", action="store_true", help="Skip git/PR steps.")
    args = parser.parse_args()

    if args.date:
        try:
            date = datetime.date.fromisoformat(args.date)
        except ValueError:
            print(f"Invalid date: {args.date!r}. Use YYYY-MM-DD format.", file=sys.stderr)
            sys.exit(1)
    else:
        date = datetime.date.today()

    try:
        run(date, dry_run=args.dry_run)
    except Exception as e:
        print(f"[daily-viz] ERROR: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
