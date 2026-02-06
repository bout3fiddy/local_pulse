# Release Flow

`infra/scripts/release.sh` is the single CLI entrypoint that can run Terraform and deployment steps together.
It invokes deployment implementations from `infra/deploy/scripts/`.

Important:
- Terraform owns infra shape and IAM wiring.
- Deploy scripts own Cloud Run runtime templates (image/env/resources/scaling/traffic).
- For non-prod environments, `release.sh` sets `MODEL_SERVICE_URL_OVERRIDE` to that environment's model service URL when available.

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
   - latest created revision is `Ready` for each deployed service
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
- In `--no-traffic` mode without `--promote-latest`, smoke checks validate latest revision readiness plus currently routed endpoints.
- `--promote-latest` shifts each service to latest revision after deploy.
- add `--no-smoke` if you need to skip smoke checks (not recommended).

## Useful flags

- `--skip-terraform`: use existing infra state, deploy app revisions only.
- `--skip-deploy`: infra apply only.
- `--skip-admin`: exclude admin analytics service.
  - release auto-skips admin when `enable_admin_analytics=false` in environment tfvars.
- `--image-tag <tag>`: deploy images with a non-`latest` tag.
- `--secret-version-default <version>`: pin deploy-time secret version default (instead of `latest`).
- `--service-prefix <prefix>`: deploy prefixed service names (staging style).
- `--service-account-prefix <prefix>`: override service account prefix if it differs from service prefix.

## Example staging release

```bash
./infra/scripts/release.sh \
  --environment staging \
  --image-tag staging-2026-02-06
```

For this repo, staging tfvars already sets `service_name_prefix = "staging-"`, `service_account_prefix = "staging-"`, and `enable_admin_analytics = false`.

## Default staging release (shared prod DB)

Use this as the default staging command:

```bash
./infra/scripts/staging_release.sh --image-tag "$(git rev-parse --short HEAD)"
```

What it does:
1. removes `infra/environments/staging/secret_versions.auto.tfvars.json` unless `--keep-preview-overrides` is set,
2. runs `release.sh --environment staging`,
3. keeps staging DB secrets on `latest` (shared prod DB credentials),
4. sets `MODEL_SERVICE_URL` for staging ingestion via direct env override to the staging model service URL.
5. writes `infra/generated/staging/staging-release-latest.json` (image tag only).

## Ephemeral staging with Supabase preview branch

Use this to create/refresh staging against a non-persistent Supabase branch from CLI:

```bash
./infra/scripts/staging_preview_release.sh --image-tag "$(git rev-parse --short HEAD)"
```

Safety note:
- If staging shares a GCP project with prod and prod services use `secret:latest`, this workflow can break prod by creating new `latest` Secret Manager versions.
- `staging_preview_release.sh` refuses to run in a shared project unless `ALLOW_SHARED_SECRET_CHURN=1` is set.

What it does:
1. creates (or reuses) a Supabase preview branch,
2. runs `supabase db push` against the branch,
3. writes new GCP Secret Manager versions for staging Supabase credentials and `MODEL_SERVICE_URL`,
4. writes `infra/environments/staging/secret_versions.auto.tfvars.json`,
5. applies staging Terraform,
6. deploys staging services (admin excluded by staging config).

Safe output artifacts:
- `infra/generated/staging/preview-release-latest.json` (branch metadata, secret version numbers, LB IP)
- no secret values are printed.

## Promote staging to prod + teardown staging

After staging verification, run:

```bash
./infra/scripts/promote_preview_release.sh
```

Default behavior:
1. reads image tag from:
   - `infra/generated/staging/preview-release-latest.json` (preview-branch staging), or
   - `infra/generated/staging/staging-release-latest.json` (shared-DB staging),
2. runs prod release with `--no-traffic --promote-latest`,
3. runs smoke checks (unless `--no-smoke`),
4. destroys staging Terraform resources,
5. deletes the Supabase preview branch (only when branch metadata exists),
6. removes staging generated override files.

Useful overrides:
- `--image-tag <tag>`: promote a specific tag.
- `--skip-staging-destroy`: keep staging infra running.
- `--keep-supabase-branch`: keep preview branch alive.
- `--keep-artifacts`: keep summary/auto-tfvars files.

## Frontend-only deploy

If only frontend code changed and no infra change is needed:

```bash
PROJECT_ID=<project> REGION=<region> \
  ./infra/deploy/scripts/frontend.sh
```

`frontend.sh` builds `apps/frontend/dist` locally with Bun before building the runtime image.

For staged cutover:

```bash
PROJECT_ID=<project> REGION=<region> CLOUD_RUN_NO_TRAFFIC=1 \
  ./infra/deploy/scripts/frontend.sh

gcloud run services update-traffic <frontend-service> \
  --region <region> \
  --project <project> \
  --to-latest
```

## Deprecated imperative infra scripts

Infra shape is Terraform-owned. These scripts are deprecated and blocked unless `ALLOW_IMPERATIVE_INFRA=1`:
- `infra/deploy/scripts/create-lb.sh`
- `infra/deploy/scripts/setup-pubsub.sh`
- `infra/deploy/scripts/setup-service-accounts.sh`
- `infra/deploy/scripts/admin_domain.sh`
