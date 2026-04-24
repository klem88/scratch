import os
import datetime
from pathlib import Path
import anthropic
from agent.datasets import SOURCES

_PROMPT_FILE = Path(__file__).parent / "prompts" / "dataset_picker.txt"
_MODEL = "claude-haiku-4-5-20251001"

client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])


def pick(date: datetime.date, recent_ids: list[str]) -> str:
    template = _PROMPT_FILE.read_text(encoding="utf-8")

    sources_list = "\n".join(
        f"- {s.id}: {s.name} — {s.description}"
        for s in SOURCES.values()
    )
    recent_str = ", ".join(recent_ids) if recent_ids else "(none)"

    prompt = template.format(
        date=date.isoformat(),
        day_of_week=date.strftime("%A"),
        recent_ids=recent_str,
        sources_list=sources_list,
    )

    response = client.messages.create(
        model=_MODEL,
        max_tokens=64,
        messages=[{"role": "user", "content": prompt}],
    )

    source_id = response.content[0].text.strip().strip("`").strip()

    if source_id not in SOURCES:
        # Fallback: pick first source not in recent list
        for sid in SOURCES:
            if sid not in recent_ids:
                return sid
        return next(iter(SOURCES))

    return source_id
