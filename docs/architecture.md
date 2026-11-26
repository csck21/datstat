# Architecture

```mermaid
flowchart LR
    subgraph Sources
        E[ESPN scoreboard + box score API]
        C[Historical box-score CSV]
    end
    subgraph Pipeline["pipeline/ (Python)"]
        X[extract.py<br/>retry + backoff] --> R[(Raw JSON<br/>data/raw/espn<br/>with lineage)]
        R --> T[transform.py<br/>pure parsers]
        T --> L[load.py<br/>identity resolution<br/>idempotent upserts]
        C --> L
        L --> W[(DuckDB warehouse<br/>dim_team, dim_player, player_xref,<br/>fact_game, fact_player_game)]
        W --> Q[quality.py<br/>freshness, nulls, RI,<br/>ranges, reconciliation]
        Q --> D[(dq_results<br/>history)]
    end
    E --> X
    W --> M[(MotherDuck<br/>cloud warehouse)]
    M --> API[FastAPI backend<br/>projections, simulation]
    API --> UI[React dashboard]
```

## Layers

| Layer | Where | Rule |
|---|---|---|
| Raw | `data/raw/espn/...json` | Stored exactly as received, wrapped with `fetched_at`, `url`, `params`. Never edited. |
| Clean / modeled | DuckDB tables | Typed, deduplicated, keyed. Rebuildable from raw at any time (`ingest --from-raw`). |
| Quality | `dq_results` | Every run's check results are kept so quality can be trended. |
| Serving | FastAPI (`app/`) | Reads box scores from MotherDuck (cloud DuckDB), falling back to local CSVs for offline dev. |

## Key design decisions

- **Raw-first.** If the parser has a bug, fix it and replay from disk. No re-downloading, no lost data.
- **Idempotent loads.** Every load is an upsert on the table's primary key, so reruns and replays never duplicate rows
  (tested).
- **Natural game key** `YYYYMMDD_<teamA>_<teamB>` (teams alphabetical). ESPN and CSV rows for the same game collapse onto
  one key whichever team was home.
- **Source precedence.** Official ESPN rows overwrite CSV-derived ones, never the other way round (tested).
- **Entity resolution.** Players arrive with different ids per source. `player_xref` maps each (source, id) to one
  internal `player_key`; unseen ids are matched by normalized name (`Luka Dončić` = `Luka Doncic`).
  Known limitation: two different players with an identical normalized name would merge.
- **No DDL foreign keys.** DuckDB restricts updates and deletes on FK-linked tables, so referential integrity is enforced
  by quality checks that run after every load.
- **Failures are isolated.** One bad day or failed request is logged to `ingest_log` and skipped; it does not abort the run.

## Quality checks

| Dimension | Check | Severity |
|---|---|---|
| Completeness | tables are non-empty; null rate on team, minutes, pts, reb, ast ≤ 1% | error |
| Timeliness | newest completed game is ≤ 3 days old | warn (offseason is expected to warn) |
| Validity | no orphan rows between facts and dimensions | error |
| Accuracy | no impossible values (minutes > 70, made > attempted, ...) | error |
| Accuracy | summed player points equal the official final score, for every team-game | error |

## Snapshots (v2)

`python -m pipeline daily` also snapshots rosters (30 calls), injuries (1 call) and game odds (read from the scoreboard).
Each step is isolated: a failing team or endpoint is logged to `ingest_log` and the rest continue. Raw responses are saved
first, so `snapshot` / `ingest --from-raw` can replay without the network. `probe` fetches one of each endpoint and reports
which parsers produced rows, which is the first thing to run on a machine that can reach ESPN.

Extra checks: `csv_vs_espn_scores` (warn), roster coverage 30/30 and freshness (warn), odds value ranges (warn), injury class values (error).

## Not built yet

- Scheduler (Airflow or Prefect DAG calling `python -m pipeline daily`)
- Docker / docker compose
- API reading from the warehouse
