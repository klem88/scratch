# Plan: Daily Animated Data Visualization Website

## Context
Build a website that publishes a new animated data visualization every day. An AI agent (Claude API) picks a free online dataset, fetches it, and generates a beautiful self-contained animation. A human reviews via GitHub PR before it goes live. The aesthetic bar is `plant.html` — polished canvas animations with easing, gradients, particles, and staged timelines.

---

## Architecture Overview

```
scratch/
├── docs/                          ← GitHub Pages root
│   ├── index.html                 ← SPA shell: featured viz + archive gallery
│   ├── manifest.json              ← master index of all past entries
│   ├── assets/
│   │   ├── style.css
│   │   └── gallery.js             ← manifest loader + gallery/routing logic
│   └── viz/
│       └── YYYY-MM-DD/
│           ├── viz.html           ← self-contained animation (data inlined)
│           └── data.json          ← raw dataset snapshot (audit/reproducibility)
├── agent/
│   ├── main.py                    ← CLI entrypoint; --date flag for backfill
│   ├── datasets.py                ← DataSource registry (12 curated sources)
│   ├── dataset_picker.py          ← calls Claude to choose today's source
│   ├── fetcher.py                 ← HTTP fetch + normalize + truncate to ~3k tokens
│   ├── viz_generator.py           ← builds prompt, calls Claude, extracts HTML
│   ├── manifest_updater.py        ← reads/writes docs/manifest.json
│   ├── pr_publisher.py            ← git branch + commit + push + gh pr create
│   └── prompts/
│       ├── dataset_picker.txt
│       └── viz_generator.txt
├── .github/workflows/
│   └── daily_viz.yml              ← cron 07:30 UTC + workflow_dispatch
├── requirements.txt               ← anthropic, requests
└── plant.html                     ← aesthetic reference (stays in root)
```

---

## Critical Design Decision: Data Inlining

**Problem**: `docs/viz/YYYY-MM-DD/viz.html` is loaded in an `<iframe sandbox="allow-scripts">`. Without `allow-same-origin`, the iframe has an opaque origin. GitHub Pages does not set CORS headers, so `fetch('./data.json')` will fail at runtime.

**Solution**: The agent embeds data directly into `viz.html` as a JS variable:
```js
const DATA = { /* full JSON inline */ };
```
`data.json` is still written alongside it for auditing and reproducibility, but the visualization never fetches it at runtime.

---

## Component Details

### 1. `docs/index.html` — SPA Shell
- Header with site title + current date chip
- `<section id="featured">`: `<iframe id="featured-frame" sandbox="allow-scripts" style="width:100%;height:70vh">` + metadata panel (title, description, source name)
- `<section id="archive">`: responsive CSS grid of `.archive-card` divs
- Loads `gallery.js` at bottom of body

### 2. `docs/assets/gallery.js`
```js
async function init() {
  const { entries } = await fetch('/manifest.json').then(r => r.json());
  renderFeatured(entries[0]);
  renderArchiveGrid(entries.slice(1));
}
function renderFeatured(entry) { /* set iframe.src, title, desc, source */ }
function renderArchiveGrid(entries) { /* build card HTML, wire click → renderFeatured */ }
```
Clicking an archive card swaps the featured iframe src and scrolls to top — no page reload.

### 3. `docs/manifest.json` schema
```json
{
  "version": 2,
  "entries": [{
    "date": "2025-04-24",
    "title": "The Trembling Crust",
    "description": "317 earthquakes in 24 hours...",
    "source_id": "usgs_earthquakes",
    "source_name": "USGS Earthquake Feed",
    "thumb_color": "#1a0a2e",
    "data_points_count": 317,
    "pr_number": 42,
    "pr_url": "https://github.com/owner/repo/pull/42"
  }]
}
```
`thumb_color` (dominant background color) is extracted from viz.html by regex on the first canvas fill. Fallback: `hsl(hash(date) % 360, 60%, 15%)`.

### 4. `agent/datasets.py` — 12 Curated Sources
| id | Name | Notes |
|----|------|-------|
| `usgs_earthquakes` | USGS Earthquake Feed | No auth, GeoJSON, truncate to 80 events |
| `open_meteo` | Open-Meteo Weather | No auth, hourly forecast for Paris |
| `nasa_apod` | NASA APOD | `DEMO_KEY` works, 7-day batch |
| `spacex_launches` | SpaceX Launch Data | No auth, last 50 launches |
| `wikipedia_pageviews` | Wikimedia Top Pages | No auth, yesterday's top 50 |
| `worldbank_indicator` | World Bank Indicators | No auth, GDP/CO2/population |
| `open_library_stats` | Open Library Search | No auth, random classic subject |
| `coindesk_bpi` | Bitcoin Price Index | No auth, 30-day history |
| `met_museum` | Met Museum API | No auth, random department artworks |
| `air_quality_openaq` | OpenAQ Air Quality | No auth, PM2.5 last 24h |
| `iss_position` | ISS Position | No auth, 90 min of positions |
| `github_trending` | GitHub Trending Repos | `GITHUB_TOKEN` optional |

### 5. `agent/dataset_picker.py`
- Calls Claude with: today's date, day-of-week (for seasonal hints), list of last 14 source IDs (to avoid repetition), full source registry descriptions
- Model: `claude-haiku-4-5-20251001` (fast, cheap for this one-shot choice)
- Expected response: exactly one source ID string

### 6. `agent/fetcher.py`
- Fetches from source endpoint with appropriate params (date substitution, etc.)
- `post_process` callable on DataSource normalizes to a clean JSON shape
- `_summarize()` truncates to ~3,000 tokens of data (≈12,000 chars) for the viz prompt

### 7. `agent/viz_generator.py`
```python
def generate(self, source, data, date) -> str:
    # Prefill assistant turn with ```html\n<!DOCTYPE to force direct HTML output
    response = client.messages.create(
        model="claude-opus-4-7",   # best quality for the creative generation step
        max_tokens=8000,
        system=VIZ_SYSTEM_PROMPT,
        messages=[
            {"role": "user", "content": build_user_prompt(source, data, date)},
            {"role": "assistant", "content": "```html\n<!DOCTYPE html>"},
        ]
    )
    html = "<!DOCTYPE html>" + response.content[0].text.split("```")[0]
    return inject_inline_data(html, data.raw_json)  # replaces fetch with const DATA=
```
Two-pass extraction + prefill fallback ensures reliable HTML output.

### 8. `agent/pr_publisher.py`
```python
# branch: viz/YYYY-MM-DD
# commit: "viz(YYYY-MM-DD): <title>"
# PR title: "[viz] YYYY-MM-DD: <title>"
# PR body: title, description, source, data_points_count, preview instructions
subprocess.run(["gh", "pr", "create", "--title", ..., "--body", ...])
```

### 9. Viz Generator System Prompt (`prompts/viz_generator.txt`)
Key requirements for Claude:
- Full `<!DOCTYPE html>` output in one ```html``` fence, nothing else
- Data available as `const DATA = {...};` already inline — no fetch needed
- Canvas 2D, D3 (CDN), or SVG — AI chooses based on data shape
- Seeded RNG (xorshift32) for deterministic layout
- All animations use `requestAnimationFrame` + explicit `t0`/`duration` timing
- Ease-out/ease-in-out on all animated values; no snapping
- `<title>` with 5–8 word poetic title; `<meta name="description">` with one sentence
- `sandbox="allow-scripts"` safe: no `window.parent`, no storage, no external fetches
- max output ~650 lines

### 10. `.github/workflows/daily_viz.yml`
```yaml
on:
  schedule: [{cron: '30 7 * * *'}]
  workflow_dispatch:
    inputs:
      date_override: {required: false, default: ''}

permissions: {contents: write, pull-requests: write}

jobs:
  generate:
    runs-on: ubuntu-latest
    timeout-minutes: 15
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: {python-version: '3.12', cache: pip}
      - run: pip install -r requirements.txt
      - run: git config user.name "daily-viz[bot]" && git config user.email "..."
      - run: python -m agent.main ${DATE_OVERRIDE:+--date "$DATE_OVERRIDE"}
        env:
          ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
      - uses: actions/upload-artifact@v4
        if: always()
        with: {name: viz-${{ github.run_id }}, path: docs/viz/, retention-days: 7}
```

---

## Required GitHub Secrets
| Secret | Purpose |
|--------|---------|
| `ANTHROPIC_API_KEY` | Claude API calls |
| `NASA_API_KEY` | Optional; `DEMO_KEY` works at low rate |

`GITHUB_TOKEN` is auto-injected by Actions.

---

## Implementation Order

1. **`docs/`** — `index.html` + `assets/style.css` + `assets/gallery.js` + empty `manifest.json`
2. **`agent/datasets.py`** — DataSource dataclass + all 12 source definitions
3. **`agent/fetcher.py`** — HTTP fetch + normalize + truncate
4. **`agent/prompts/viz_generator.txt`** — system prompt (most critical piece)
5. **`agent/viz_generator.py`** — Claude call + HTML extraction + data injection
6. **`agent/dataset_picker.py`** — Claude call for source selection
7. **`agent/manifest_updater.py`** — read/write/prepend manifest
8. **`agent/pr_publisher.py`** — git ops + gh pr create
9. **`agent/main.py`** — orchestrator wiring all steps
10. **`.github/workflows/daily_viz.yml`** — CI workflow
11. **`requirements.txt`**

---

## Verification
1. **Local dry run**: `python -m agent.main --date 2025-04-24` → should create `docs/viz/2025-04-24/viz.html` + update `manifest.json`
2. **Manual HTML check**: Open `docs/viz/2025-04-24/viz.html` directly in browser — animation should play without errors
3. **SPA check**: Serve `docs/` locally (`python -m http.server 8000 --directory docs`) → `index.html` should load, feature today's viz in iframe, show gallery card
4. **Sandbox check**: Verify iframe loads correctly with DevTools Network — no failed fetch requests (data is inline)
5. **GitHub Actions**: `workflow_dispatch` with a date to trigger manually and verify PR creation
