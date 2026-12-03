# 🤖 Agent Pet

A little orange robot that lives on your Windows desktop, quietly keeps track of what you do on your computer all day, and gives you an AI‑written summary of your day.

## What it does

- **Lives on your screen** – a small animated robot that stays on top of other windows. It blinks, walks around, waves when you click it, sleeps when you're away, and turns grey when paused.
- **Watches your day (lightly)** – every 5 seconds it notes which app is in front and its window title (e.g. `VS Code – main.py`). No screenshots, no keylogging.
- **Knows when you're away** – no mouse/keyboard input for 5 minutes counts as "Away".
- **Summarizes your day** – sends a compact log to Google Gemini and shows a friendly summary: what you worked on, time per app, focus vs distractions, a timeline and a tip for tomorrow.
- **Keeps a history** – every summary is saved as a Markdown file in `data/summaries/`.

## Requirements

- Windows 10/11
- Python 3.10+
- A Google Gemini API key (free from [Google AI Studio](https://aistudio.google.com/apikey))

## Setup

```bash
git clone https://github.com/Shubham-047/Agent-Pet.git
cd Agent-Pet
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

Create a file named `.env` in the project folder:

```env
GEMINI_API_KEY=your-gemini-api-key-here
GEMINI_MODEL=gemini-3.5-flash-lite
SUMMARY_TIME=21:00
```

| Setting | Meaning |
|---|---|
| `GEMINI_API_KEY` | Your Gemini API key |
| `GEMINI_MODEL` | Model that writes the summary (a cheap "lite" model is plenty) |
| `SUMMARY_TIME` | Time of day (24h) when the pet makes your summary automatically. Leave empty to turn off |

## Run it

Double‑click **`start_pet.bat`** (runs without a console window), or:

```bash
.venv\Scripts\python -m agentpet
```

**Start with Windows:** press `Win + R`, type `shell:startup`, and put a shortcut to `start_pet.bat` in that folder.

## Using the pet

| Action | What happens |
|---|---|
| Drag | Move the pet anywhere |
| Click | Shows how long you've been active today |
| Double‑click | Generates today's summary |
| Right‑click | Menu: today's summary, pause/resume watching, open past summaries, quit |

To print today's summary in the terminal instead:

```bash
.venv\Scripts\python -m agentpet.summarizer
```

## Privacy

- All activity data is stored **only on your computer** in `data/activity.db`.
- Only when a summary is made is a short text log (app names, window titles, times) sent to Gemini.
- Window titles containing words like `bank`, `password` or `incognito`, and password‑manager apps, are saved only as `[private]`. Edit `PRIVATE_KEYWORDS` / `PRIVATE_APPS` in `agentpet/config.py` to change this.
- Use **Pause watching** from the right‑click menu any time.
- `.env` and `data/` are in `.gitignore`, so your key and activity never get pushed.

## Project structure

```
agentpet/
├── __main__.py    # starts the app
├── config.py      # settings
├── tracker.py     # the watcher: active window + idle detection
├── storage.py     # the diary: SQLite database
├── summarizer.py  # the brain: builds the log and asks Gemini
└── pet.py         # the robot, speech bubble and summary window
start_pet.bat      # launcher without a console window
```

## Known limitations

- Watching a long video without touching the mouse/keyboard is counted as "Away" after 5 minutes.
- Windows only (uses Windows APIs to read the active window).
