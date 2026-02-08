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

Secret versioning:
- Production releases default to Secret Manager version alias `prod` (instead of `latest`).
- Non-prod releases default to `latest` unless overridden.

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

## Useful flags

- `--skip-terraform`: use existing infra state, deploy app revisions only.
- `--skip-deploy`: infra apply only.
- `--skip-preflight`: skip release preflight checks (advanced; normally keep enabled).
- `--skip-admin`: exclude admin analytics service.
  - release auto-skips admin when `enable_admin_analytics=false` in environment tfvars.
- `--services <csv>`: deploy only selected services (`base,frontend,ingestion,enrichment,model,admin`).
- `--image-tag <tag>`: deploy images with a non-`latest` tag.
- `--secret-version-default <version>`: pin deploy-time secret version default (instead of the environment default).
  - `prod` is recommended for production (version alias).
  - one-time setup: `./infra/scripts/ensure_secret_aliases.sh --alias prod`
- `--build-cloudbuild`: build selected services via Cloud Build (fast parallel amd64 build + push), then deploy.
- `--skip-build`: deploy-only (assumes images already exist in Artifact Registry for the selected `--image-tag`).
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
3. keeps staging DB secrets on `prod` (shared prod DB credentials; version alias),
4. sets `MODEL_SERVICE_URL` for staging ingestion via direct env override to the staging model service URL.
5. writes `infra/generated/staging/staging-release-latest.json` (image tag only).

## Ephemeral staging with Supabase preview branch

Use this to create/refresh staging against a non-persistent Supabase branch from CLI:

```bash
./infra/scripts/staging_preview_release.sh --image-tag "$(git rev-parse --short HEAD)"
```

Safety note:
- `staging_preview_release.sh` creates new Secret Manager versions for shared secret names.
  - If prod services reference `secret:latest`, that can break prod by changing what `latest` points to.
  - If prod services reference an alias like `secret:prod`, preview secret churn will not affect prod unless you update the alias.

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

## Promote staging to prod

After staging verification, run:

```bash
./infra/scripts/promote_preview_release.sh
```

Default behavior:
1. reads image tag from:
   - `infra/generated/staging/preview-release-latest.json` (preview-branch staging), or
   - `infra/generated/staging/staging-release-latest.json` (shared-DB staging),
2. runs prod release with `--no-traffic --promote-latest --skip-build` (reuses staging-built images),
3. suspends staging Cloud Run services (keeps LB/static IP; avoids staging DNS/IP churn),
4. deletes the Supabase preview branch (only when branch metadata exists),
5. removes staging generated override files.

Useful overrides:
- `--image-tag <tag>`: promote a specific tag.
- `--keep-staging-running`: keep staging services running after promotion.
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

## Rotating secrets (recommended workflow)

This repo avoids `secret:latest` in production by pinning to a Secret Manager version alias (default: `prod`).

When you add a new secret version, **production will not change** until you move the `prod` alias and roll a new
Cloud Run revision.

Suggested flow:

1. Add a new secret version (example shown; do not paste secrets into shell history):

```bash
printf '%s' "$NEW_VALUE" | gcloud secrets versions add <SECRET_NAME> \
  --project <project> \
  --data-file=-
```

2. Point a staging alias at the newest ENABLED version:

```bash
./infra/scripts/ensure_secret_aliases.sh \
  --project <project> \
  --alias staging \
  --secrets "<SECRET_NAME>"
```

3. Deploy staging with an override for that one secret:

```bash
SECRET_VERSION_<SECRET_NAME>=staging \
  ./infra/scripts/staging_release.sh --image-tag "$(git rev-parse --short HEAD)"
```

4. After verifying staging, promote the alias to prod and deploy prod:

```bash
./infra/scripts/ensure_secret_aliases.sh \
  --project <project> \
  --alias prod \
  --secrets "<SECRET_NAME>"

./infra/scripts/release.sh --environment prod --no-traffic --promote-latest
```
