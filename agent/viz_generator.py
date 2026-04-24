import json
import re
import os
from pathlib import Path
import anthropic
from agent.fetcher import FetchedData
from agent.datasets import DataSource

_PROMPT_FILE = Path(__file__).parent / "prompts" / "viz_generator.txt"
_MODEL = "claude-opus-4-7"
_MAX_TOKENS = 8000

client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])


def generate(source: DataSource, data: FetchedData, date: str) -> str:
    system_prompt = _PROMPT_FILE.read_text(encoding="utf-8")
    user_prompt = _build_user_prompt(source, data, date)

    response = client.messages.create(
        model=_MODEL,
        max_tokens=_MAX_TOKENS,
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}],
    )

    raw = response.content[0].text
    html = _extract_html(raw)

    return _inject_data(html, data.raw_json)


def _extract_html(text: str) -> str:
    # Extract from ```html ... ``` fence
    m = re.search(r"```html\s*(<!DOCTYPE.*?)```", text, re.IGNORECASE | re.DOTALL)
    if m:
        return m.group(1).strip()
    # Fallback: find raw <!DOCTYPE if no fence
    m = re.search(r"(<!DOCTYPE\s+html.*)", text, re.IGNORECASE | re.DOTALL)
    if m:
        return m.group(1).strip()
    raise ValueError("No HTML found in Claude response")


def _build_user_prompt(source: DataSource, data: FetchedData, date: str) -> str:
    return f"""Date: {date}
Source: {source.name} ({source.id})
Data points: {data.data_points_count}

Dataset:
{data.summary}

Generate a stunning animated visualization for this data. Remember:
- Write `const DATA = __DATA_PLACEHOLDER__;` exactly — it will be replaced with the real JSON.
- The title should be poetic and 5–8 words.
- Dark background, glowing accents, staged entrance animation.
"""


def _inject_data(html: str, raw_json) -> str:
    json_str = json.dumps(raw_json, ensure_ascii=False, separators=(",", ":"))
    return html.replace("__DATA_PLACEHOLDER__", json_str, 1)


def extract_title(html: str) -> str:
    m = re.search(r"<title>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
    return m.group(1).strip() if m else "Untitled Visualization"


def extract_description(html: str) -> str:
    m = re.search(r'<meta\s+name=["\']description["\']\s+content=["\'](.*?)["\']', html, re.IGNORECASE)
    return m.group(1).strip() if m else ""


def extract_thumb_color(html: str) -> str:
    # Try to find first canvas fillStyle color that looks like a dark hex
    m = re.search(r'fillStyle\s*=\s*["\'](\#[0-9a-fA-F]{3,8})["\']', html)
    if m:
        return m.group(1)
    # Fallback: background-color in body/canvas CSS
    m = re.search(r'background(?:-color)?\s*:\s*(\#[0-9a-fA-F]{3,8})', html)
    if m:
        return m.group(1)
    return ""
