from dataclasses import dataclass, field
from typing import Callable, Any
import requests


@dataclass
class DataSource:
    id: str
    name: str
    description: str          # shown to Claude for dataset picking
    url_template: str         # may contain {date}, {yesterday}, etc.
    params: dict = field(default_factory=dict)
    headers: dict = field(default_factory=dict)
    post_process: Callable[[Any], Any] = field(default=lambda x: x)
    max_items: int = 100


def _first(data, key, n):
    items = data if isinstance(data, list) else data.get(key, [])
    return items[:n]


SOURCES: dict[str, DataSource] = {}

def _reg(src: DataSource):
    SOURCES[src.id] = src
    return src


_reg(DataSource(
    id="usgs_earthquakes",
    name="USGS Earthquake Feed",
    description="Real-time earthquake events worldwide from USGS. GeoJSON with magnitude, depth, location, time. Ideal for geographic scatter or magnitude timeline animations.",
    url_template="https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson",
    post_process=lambda d: [
        {
            "mag": f["properties"]["mag"],
            "place": f["properties"]["place"],
            "time": f["properties"]["time"],
            "depth": f["geometry"]["coordinates"][2],
            "lon": f["geometry"]["coordinates"][0],
            "lat": f["geometry"]["coordinates"][1],
        }
        for f in d.get("features", [])[:80]
        if f["properties"]["mag"] is not None
    ],
    max_items=80,
))

_reg(DataSource(
    id="open_meteo",
    name="Open-Meteo Weather Forecast",
    description="Hourly weather forecast for Paris: temperature, wind speed, precipitation. Good for wave/curve animations over 7-day timeline.",
    url_template="https://api.open-meteo.com/v1/forecast",
    params={
        "latitude": 48.8566,
        "longitude": 2.3522,
        "hourly": "temperature_2m,windspeed_10m,precipitation",
        "forecast_days": 7,
    },
    post_process=lambda d: {
        "times": d["hourly"]["time"],
        "temperature": d["hourly"]["temperature_2m"],
        "wind": d["hourly"]["windspeed_10m"],
        "precipitation": d["hourly"]["precipitation"],
    },
))

_reg(DataSource(
    id="nasa_apod",
    name="NASA Astronomy Picture of the Day",
    description="Last 7 NASA APOD entries with titles, dates, explanations. Good for text-driven reveal or constellation-style layout.",
    url_template="https://api.nasa.gov/planetary/apod",
    params={"api_key": "DEMO_KEY", "count": 7},
    post_process=lambda d: [
        {"date": x["date"], "title": x["title"], "explanation": x.get("explanation", "")[:300]}
        for x in (d if isinstance(d, list) else [d])
    ],
))

_reg(DataSource(
    id="spacex_launches",
    name="SpaceX Launch Data",
    description="Last 50 SpaceX launches with name, date, success status, rocket. Good for timeline or success-rate bar animations.",
    url_template="https://api.spacexdata.com/v4/launches/past",
    post_process=lambda d: [
        {
            "name": x["name"],
            "date_utc": x["date_utc"],
            "success": x.get("success"),
            "rocket": x.get("rocket"),
            "flight_number": x.get("flight_number"),
        }
        for x in d[-50:]
    ],
))

_reg(DataSource(
    id="wikipedia_pageviews",
    name="Wikimedia Top Pages",
    description="Yesterday's top 50 most-viewed Wikipedia articles with view counts. Great for ranked bar chart race or bubble animations.",
    url_template="https://wikimedia.org/api/rest_v1/metrics/pageviews/top/en.wikipedia/all-access/{yesterday}",
    headers={"User-Agent": "daily-viz-bot/1.0 (https://github.com/klem88/scratch; educational project)"},
    post_process=lambda d: [
        {"article": x["article"], "views": x["views"], "rank": x["rank"]}
        for x in d.get("items", [{}])[0].get("articles", [])[:50]
    ],
))

_reg(DataSource(
    id="worldbank_indicator",
    name="World Bank GDP Indicators",
    description="GDP per capita for 30 countries over 20 years from World Bank. Good for animated line chart or country race.",
    url_template="https://api.worldbank.org/v2/country/all/indicator/NY.GDP.PCAP.CD",
    params={"format": "json", "per_page": 500, "mrv": 20},
    post_process=lambda d: [
        {"country": x["country"]["value"], "year": x["date"], "value": x["value"]}
        for x in (d[1] if isinstance(d, list) and len(d) > 1 else [])
        if x.get("value") is not None
    ][:200],
))

_reg(DataSource(
    id="open_library_stats",
    name="Open Library — Classic Books",
    description="Search results for classic literature subjects from Open Library: titles, authors, first publish year. Good for timeline scatter or author bubble chart.",
    url_template="https://openlibrary.org/search.json",
    params={"subject": "classic literature", "limit": 80, "fields": "title,author_name,first_publish_year,edition_count"},
    post_process=lambda d: [
        {
            "title": x.get("title", "")[:60],
            "author": (x.get("author_name") or ["Unknown"])[0],
            "year": x.get("first_publish_year"),
            "editions": x.get("edition_count", 1),
        }
        for x in d.get("docs", [])
        if x.get("first_publish_year")
    ][:80],
))

_reg(DataSource(
    id="coindesk_bpi",
    name="CoinGecko Bitcoin Price",
    description="Bitcoin price in USD over last 30 days (daily OHLC). Good for candlestick or smooth price curve animation.",
    url_template="https://api.coingecko.com/api/v3/coins/bitcoin/market_chart",
    params={"vs_currency": "usd", "days": 30, "interval": "daily"},
    post_process=lambda d: {
        "prices": [{"timestamp": p[0], "price": p[1]} for p in d.get("prices", [])],
        "volumes": [{"timestamp": v[0], "volume": v[1]} for v in d.get("total_volumes", [])],
    },
))

_reg(DataSource(
    id="met_museum",
    name="Met Museum Collection",
    description="Random sample of artworks from the Metropolitan Museum (department 11 = European Paintings). Has title, artist, date, medium. Good for card reveal or timeline scatter.",
    url_template="https://collectionapi.metmuseum.org/public/collection/v1/objects",
    params={"departmentIds": 11, "isHighlight": True},
    post_process=lambda d: d,  # fetcher handles multi-step for Met
))

_reg(DataSource(
    id="air_quality_openaq",
    name="OpenAQ Air Quality (PM2.5)",
    description="PM2.5 air quality readings from sensors worldwide in the last 24 hours. Good for geographic heatmap or time-series animation.",
    url_template="https://api.openaq.org/v2/measurements",
    params={"parameter": "pm25", "limit": 200, "order_by": "datetime", "sort": "desc"},
    headers={"Accept": "application/json"},
    post_process=lambda d: [
        {
            "city": x.get("city", ""),
            "country": x.get("country", ""),
            "value": x["value"],
            "unit": x["unit"],
            "lat": (x.get("coordinates") or {}).get("latitude"),
            "lon": (x.get("coordinates") or {}).get("longitude"),
            "date": x["date"]["utc"],
        }
        for x in d.get("results", [])
        if x.get("value", -1) >= 0
    ][:150],
))

_reg(DataSource(
    id="iss_position",
    name="ISS Position Tracker",
    description="90 minutes of ISS orbital positions (lat/lon sampled every 60s). Perfect for animated globe-trace or sine-wave latitude animation.",
    url_template="http://api.open-notify.org/iss-pass.json",
    params={},  # fetcher special-cases this source
    post_process=lambda d: d,
))

_reg(DataSource(
    id="github_trending",
    name="GitHub Trending Repositories",
    description="Top trending GitHub repos today: name, stars, language, description. Good for animated bar or bubble chart by language.",
    url_template="https://api.github.com/search/repositories",
    params={"q": "created:>{today_minus_7}", "sort": "stars", "order": "desc", "per_page": 30},
    headers={"Accept": "application/vnd.github+json"},
    post_process=lambda d: [
        {
            "name": x["full_name"],
            "stars": x["stargazers_count"],
            "language": x.get("language", "Unknown"),
            "description": (x.get("description") or "")[:120],
            "created_at": x["created_at"],
        }
        for x in d.get("items", [])
    ],
))
