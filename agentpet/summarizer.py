"""The brain: squeeze the day's log into a short digest and ask Gemini to summarize it."""
from collections import defaultdict
from datetime import date

from . import config

MIN_BLOCK_SECONDS = 120  # timeline hides blocks shorter than this (still counted in totals)
MAX_TIMELINE_LINES = 120
MAX_TITLES = 40

PROMPT = """You are a friendly little robot desktop pet. Below is a log of how your human
spent their day on the computer, built from the names of the apps and window titles
they had in front of them. "Away" means no mouse/keyboard input.

Write a warm, concise day summary in Markdown with these sections:
## Your day in a nutshell   (2-3 sentences)
## What you worked on       (bullets grouped by project/topic, with approximate time)
## Time by app              (short bullet list)
## Focus vs distractions    (your honest estimate, with a rough split)
## Timeline                 (a few key moments, not every line)
## Tip for tomorrow         (one line)

Only use what is in the log; do not invent activities. Keep it under 400 words.

LOG:
"""


def fmt_duration(seconds: float) -> str:
    minutes = int(seconds) // 60
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes}m" if hours else f"{minutes}m"


def _secs(item) -> float:
    return (item["end"] - item["start"]).total_seconds()


def build_digest(sessions: list[dict], day: date) -> str | None:
    active = [s for s in sessions if not s["idle"]]
    if not active:
        return None

    by_app = defaultdict(float)
    by_title = defaultdict(float)
    for s in active:
        by_app[s["app"]] += _secs(s)
        if s["title"]:
            by_title[(s["app"], s["title"])] += _secs(s)

    # Timeline: merge consecutive sessions of the same app into blocks.
    blocks = []
    for s in sessions:
        name = "Away" if s["idle"] else s["app"]
        if blocks and blocks[-1]["name"] == name:
            blocks[-1]["end"] = s["end"]
        else:
            blocks.append({"name": name, "start": s["start"], "end": s["end"], "titles": defaultdict(float)})
        if s["title"] and not s["idle"]:
            blocks[-1]["titles"][s["title"]] += _secs(s)
    merged = []
    for b in (b for b in blocks if _secs(b) >= MIN_BLOCK_SECONDS):
        if merged and merged[-1]["name"] == b["name"]:
            merged[-1]["end"] = b["end"]
            for t, d in b["titles"].items():
                merged[-1]["titles"][t] += d
        else:
            merged.append(b)

    lines = [
        f"Date: {day:%A, %d %B %Y}",
        f"Active computer time: {fmt_duration(sum(by_app.values()))}",
        f"Away time: {fmt_duration(sum(_secs(s) for s in sessions if s['idle']))}",
        f"First activity: {active[0]['start']:%H:%M}, last activity: {active[-1]['end']:%H:%M}",
        "",
        "TIME BY APP:",
    ]
    for app, secs in sorted(by_app.items(), key=lambda kv: -kv[1]):
        if secs >= 60:
            lines.append(f"- {app}: {fmt_duration(secs)}")

    lines += ["", "TOP WINDOW TITLES:"]
    for (app, title), secs in sorted(by_title.items(), key=lambda kv: -kv[1])[:MAX_TITLES]:
        if secs >= 60:
            lines.append(f"- [{app}] {title[:120]} ({fmt_duration(secs)})")

    lines += ["", "TIMELINE:"]
    for b in merged[:MAX_TIMELINE_LINES]:
        top = sorted(b["titles"].items(), key=lambda kv: -kv[1])[:3]
        detail = "; ".join(t[:80] for t, _ in top)
        lines.append(
            f"- {b['start']:%H:%M}-{b['end']:%H:%M} {b['name']} ({fmt_duration(_secs(b))})"
            + (f": {detail}" if detail else "")
        )
    return "\n".join(lines)


def _ask_gemini(digest: str) -> str:
    """Try the chosen model first; if it is busy or missing, fall back to the backups."""
    from google import genai
    from google.genai import errors, types

    # Retry each model only briefly so a busy model quickly hands over to the next one.
    client = genai.Client(
        api_key=config.GEMINI_API_KEY,
        http_options=types.HttpOptions(
            timeout=60_000,
            retry_options=types.HttpRetryOptions(attempts=2, initial_delay=2, max_delay=5),
        ),
    )
    models = [config.GEMINI_MODEL] + [m for m in config.GEMINI_FALLBACK_MODELS if m != config.GEMINI_MODEL]
    last_error = None
    for model in models:
        try:
            response = client.models.generate_content(model=model, contents=PROMPT + digest)
            return (response.text or "").strip() or "Gemini returned an empty answer."
        except errors.APIError as exc:
            if exc.code not in (404, 429, 500, 503):  # e.g. a bad API key: no point retrying
                raise
            last_error = exc
    raise last_error


def summarize_day(storage, day: date | None = None) -> str:
    """Build the summary for `day` (default today), save it to data/summaries, return Markdown."""
    day = day or date.today()
    digest = build_digest(storage.sessions_for_day(day), day)
    if digest is None:
        return "I haven't seen you do anything on the computer yet today. Check back later! 🤖"

    header = f"# Your day – {day:%A, %d %B %Y}\n\n"
    if config.has_api_key():
        text = header + _ask_gemini(digest)
    else:
        text = (
            header
            + "> Add your Gemini API key to the `.env` file to get an AI-written summary. "
            "For now, here are the raw stats.\n\n```\n" + digest + "\n```\n"
        )

    config.SUMMARY_DIR.mkdir(parents=True, exist_ok=True)
    (config.SUMMARY_DIR / f"{day.isoformat()}.md").write_text(text, encoding="utf-8")
    return text


if __name__ == "__main__":  # python -m agentpet.summarizer  -> print today's summary
    import sys

    from .storage import Storage

    sys.stdout.reconfigure(encoding="utf-8")
    print(summarize_day(Storage(config.DB_PATH)))
