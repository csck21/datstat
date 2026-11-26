# DATSTAT!

[![CI](https://github.com/csck21/datstat/actions/workflows/ci.yml/badge.svg)](https://github.com/csck21/datstat/actions/workflows/ci.yml)

**NBA player and game predictions, built on a tested data pipeline and a cloud warehouse.**

DATSTAT! projects player stat lines and game outcomes for tonight's NBA slate. It blends recent form, the specific
opponent, defensive strength and team momentum with a custom machine learning model, then checks its picks against
the betting market.

> **Status: V1, actively in development.** See the [roadmap](#roadmap).

![Power Score: tonight's top players](docs/screenshots/power-score.png)

| Moneyline predictions | Player stat lines |
|---|---|
| ![Moneyline predictions](docs/screenshots/ml-predictions.png) | ![Player stat lines](docs/screenshots/player-lines.png) |

| Player averages | Live box score |
|---|---|
| ![Player averages](docs/screenshots/player-averages.png) | ![Box score](docs/screenshots/box-score.png) |

## Features

- **Player projections**: points, rebounds and assists for every player on tonight's slate
- **Monte Carlo game simulator**: win probabilities and projected scores from thousands of simulated games
- **Market comparison**: model predictions side by side with sportsbook lines and moneylines
- **Daily Power Score**: a ranking of the players most likely to have a big night
- **Live games**: box scores, play-by-play, and who's on the court right now
- **Pre-game rosters** with injury and active status

## Architecture

```mermaid
flowchart LR
    E[ESPN APIs] --> P[Python pipeline<br/>extract, transform, load]
    C[Historical box-score CSV] --> P
    P --> W[(DuckDB warehouse)]
    W --> Q[Data quality checks]
    W --> M[(MotherDuck<br/>cloud warehouse)]
    M --> API[FastAPI backend<br/>projections + simulation]
    API --> UI[React dashboard]
```

- **Raw-first ingestion**: ESPN responses are saved exactly as received, so the warehouse can be rebuilt any time
- **Idempotent loads**: re-running a load never duplicates rows
- **Player identity resolution** across data sources (`Luka Dončić` = `Luka Doncic`)
- **Automated data quality checks**: freshness, completeness, referential integrity, valid ranges, and a check that
  summed player points match every official final score
- **Daily snapshots** of rosters, injuries and odds, to track line movement over time

More detail in [docs/architecture.md](docs/architecture.md) and [docs/data_dictionary.md](docs/data_dictionary.md).

## Tech stack

| Layer | Tools |
|---|---|
| Data pipeline | Python, pandas, DuckDB |
| Cloud warehouse | MotherDuck |
| Backend | FastAPI |
| Modeling | Custom ML model, Monte Carlo simulation |
| Frontend | React, Vite, Tailwind CSS |
| Testing & CI | pytest, GitHub Actions |

## Run it locally

**Backend**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
copy .env.example .env          # add your MOTHERDUCK_TOKEN (optional, local CSVs work without it)
uvicorn app.main:app --reload --port 8000
```

**Frontend**

```powershell
cd frontend
npm install
npm run dev
```

**Data pipeline**

```powershell
python -m scripts.refresh --start 2026-10-17  # first run: load this season from ESPN, rebuild, upload
python -m scripts.refresh                     # after that: catch up since the last run
python -m pipeline check                      # run data quality checks only
```

Historical seasons come from a Kaggle box-score dump; the current season comes from ESPN box scores, matched to
NBA player ids by name. When both sources have the same player-game, ESPN wins.

**Tests**

```powershell
python -m pytest -q
```

## Roadmap

- [ ] Live hosted demo
- [ ] Scheduled daily pipeline runs with GitHub Actions
- [ ] Track prediction accuracy over time
- [ ] NHL support

## Author

Built by **Caroline Ekuajomi**, Computer Science at Wilfrid Laurier University.
[LinkedIn](https://www.linkedin.com/in/caroline-ekuajomi)
