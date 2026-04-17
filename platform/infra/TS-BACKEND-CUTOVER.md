# TS Backend Cutover Runbook

Stage-by-stage checklist for flipping the `frontend` Railway service from
`Dockerfile.frontend` (Python / FastAPI) to `Dockerfile.backend`
(Hono on Bun). The service name stays `frontend`; only the image
changes.

## Pre-flight (on the deploy branch)

1. `bun run --cwd services/backend test` — all green.
2. `bun run --cwd services/public-runtime test:coverage` — all green.
3. `bun run --cwd packages/lp-cli test` — all green.
4. `uv run pytest` — still green (Python is being retired but hooks still
   live in-tree until WP-14 wrap-up).
5. `docker build -f platform/infra/deploy/dockerfiles/Dockerfile.backend .`
   builds locally and `docker run` boots to `/health`.
6. Local smoke via `scripts/local/start.sh`:
   - `GET /api/events` → 200.
   - `GET /api/events/<uuid>` → 200 detail.
   - `GET /api/events/not-a-uuid` → 404 (Python parity, not 400).
   - `POST draft → upload image` → preview URL present.
   - `POST draft → upload 5s mp4` → preview URL present, stored mp4 is
     transcoded (smaller, H.264/AAC via `ffprobe`).
   - `POST /api/drafts/<id>/publish` → 200 → retry → 409 with
     `{detail: {code: "duplicate", details: {poster_id}}}`.
   - `MCP initialize` → handshake; `tools/call search_events` → response
     matches `tests/golden/mcp/search-events.json`.
   - `GET /sitemap.xml` → 200.
   - `GET /robots.txt` → expected body.

## Deploy

```bash
./platform/infra/scripts/deploy.sh "cutover: frontend → Dockerfile.backend"
```

The script pins `build.dockerfilePath=platform/infra/deploy/dockerfiles/Dockerfile.backend`
before `railway up`.

## Post-deploy smoke

Run from a terminal with production DNS:

```bash
curl -fsS https://localpulse.nl/health
curl -fsS https://localpulse.nl/api/events | jq '.count'
curl -fsS "https://localpulse.nl/api/events/$(curl -s https://localpulse.nl/api/events | jq -r '.events[0].poster_id')" | jq '.event.title'
curl -fsS -X POST https://localpulse.nl/mcp -H 'content-type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize"}' | jq '.result.protocolVersion'
curl -fsS https://localpulse.nl/sitemap.xml | head
curl -fsS https://localpulse.nl/robots.txt
```

Watch `railway logs --service frontend --lines 200` for:
- `migrations: 0 pending` or `N applied`.
- `listening on port 8080`.
- no `Zod` / `ImageProcessing` / `VideoTranscode` errors in the first 60s.

## Rollback

```bash
railway environment edit --service-config frontend \
  build.dockerfilePath platform/infra/deploy/dockerfiles/Dockerfile.frontend
railway redeploy --service frontend --yes
```

Then re-run the smoke curls above.
