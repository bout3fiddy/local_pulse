# Release Flow

`infra/scripts/release.sh` is the single CLI entrypoint that can run Terraform and deployment steps together.
It invokes deployment implementations from `infra/deploy/scripts/`.

## Default release

```bash
./infra/scripts/release.sh --environment prod
```

Behavior:
1. `terraform apply` for the environment.
2. preflight checks.
3. deploy order:
   - model-service
   - enrichment-worker
   - ingestion-api
   - frontend
   - admin-analytics
4. smoke checks:
   - public endpoints return 200
   - internal service endpoints return 401/403 unauthenticated

## Safer staged release

```bash
./infra/scripts/release.sh \
  --environment prod \
  --no-traffic \
  --promote-latest
```

Notes:
- `--no-traffic` deploys revisions without immediate cutover.
- `--promote-latest` shifts each service to latest revision after deploy.
- add `--no-smoke` if you need to skip smoke checks (not recommended).

## Useful flags

- `--skip-terraform`: use existing infra state, deploy app revisions only.
- `--skip-deploy`: infra apply only.
- `--skip-admin`: exclude admin analytics service.
- `--image-tag <tag>`: deploy images with a non-`latest` tag.
- `--service-prefix <prefix>`: deploy prefixed service names (staging style).

## Example staging release

```bash
./infra/scripts/release.sh \
  --environment staging \
  --service-prefix staging- \
  --image-tag staging-2026-02-06
```

## Frontend-only deploy

If only frontend code changed and no infra change is needed:

```bash
PROJECT_ID=<project> REGION=<region> \
  ./infra/deploy/scripts/frontend.sh
```

For staged cutover:

```bash
PROJECT_ID=<project> REGION=<region> CLOUD_RUN_NO_TRAFFIC=1 \
  ./infra/deploy/scripts/frontend.sh

gcloud run services update-traffic <frontend-service> \
  --region <region> \
  --project <project> \
  --to-latest
```
