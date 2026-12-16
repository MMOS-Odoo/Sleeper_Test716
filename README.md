# Sleeper_Test716

Stats and fun analytics for the Sleeper league **Rob's Fantasy Factory** (league `1394092533163761664`).

**Live page:** https://mmos-odoo.github.io/Sleeper_Test716/

## How it updates

A GitHub Actions job (`.github/workflows/publish.yml`) runs every day at 11:00 UTC. It:

1. pulls the league from the public Sleeper API (`fetch.py`)
2. calculates standings, luck, lineup regrets, draft value and the Fun tab (`compile.py`)
3. downloads and shrinks player headshots and team avatars (`images.py`)
4. publishes `site/` to GitHub Pages

To refresh right away: **Actions → Refresh and publish → Run workflow**.

## Run it locally

```
pip install -r requirements.txt
python fetch.py && python compile.py && python images.py
python -m http.server -d site 8000
```

Then open http://localhost:8000.
