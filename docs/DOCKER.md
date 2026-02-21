# Docker Guide

## Prerequisites

- Docker Desktop installed and running
- Optional: copy `.env.example` to `.env` and set secure values

## Option A: Root compose file

From repo root:

```powershell
docker compose up -d
```

This uses `docker-compose.yml` and starts:
- API on `http://localhost:8000` (or `PORT` override)
- Persistent data volume `perfeto_data` mounted at `/app/.perfeto`

Stop:

```powershell
docker compose down
```

## Option B: Quickstart preset

```powershell
docker compose -f compose/quickstart.yml up -d
docker compose -f compose/quickstart.yml down
```

## Option C: Multi-node load preset

```powershell
docker compose -f compose/multi-node-load.yml up -d
docker compose -f compose/multi-node-load.yml down
```

## Important environment variables

- `PERFETO_ENV` (default `production`)
- `PERFETO_SECRET_KEY` (set to a strong random value)
- `PERFETO_CORS_ORIGINS`
- `PERFETO_MAX_VUS`
- `PERFETO_MAX_DURATION`
- `PERFETO_MAX_TIMEOUT`

Example secret generation:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```
