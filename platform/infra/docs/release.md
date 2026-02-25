# Release Flow

`platform/infra/scripts/release.sh` is the single release entrypoint used by operators.
It orchestrates Terraform, preflight, and deployment in one command and exposes command-specific subcommands.

Important:
- Terraform owns infrastructure topology and IAM.
- Deploy scripts own Cloud Run revision image/env/scaling/traffic controls.

## Subcommands

- `./platform/infra/scripts/release.sh staging ...`: create/update staging and write `platform/infra/generated/staging/staging-release-latest.json`.
- `./platform/infra/scripts/release.sh promote ...`: promote the latest staging image tag to production, defaulting to `--skip-build` and staging suspension.
- `./platform/infra/scripts/release.sh suspend-staging ...`: suspend staging Cloud Run services (min-instances 0, remove public frontend invoker binding) and remove staging LB forwarding rules by default.

## Staging release

```bash
./platform/infra/scripts/release.sh staging --image-tag "$(git rev-parse --short HEAD)"
```

Default staging behavior:
1. Detects changed services when `--services` is not provided.
2. Builds images through Cloud Build.
3. Runs Terraform for staging.
4. Runs preflight and deploy for selected services.
5. Writes `platform/infra/generated/staging/staging-release-latest.json` containing image/tag/service metadata.

### Staging options

- `--image-tag <tag>`: release image tag (default: current short git SHA)
- `--services <csv>`: deploy a service subset (`base,frontend,enrichment,admin`)
- `--base-ref <ref>`: base ref for changed-services detection
- `--secret-version-default <version>`: release-time secret version default (staging defaults to `latest`)
- `--no-traffic`: deploy without promoting traffic
- `--promote-latest`: promote all deployed services to latest
- `--skip-terraform`: skip staging Terraform apply
- `--keep-preview-overrides`: keep `platform/infra/environments/staging/secret_versions.auto.tfvars.json`
- `--skip-artifact-prune`: skip post-release Artifact Registry version pruning

## Promote to production

```bash
./platform/infra/scripts/release.sh promote
```

Default promotion behavior:
1. Resolves staging image tag from `platform/infra/generated/staging/staging-release-latest.json`.
2. Runs production release with Terraform reconciliation and `--no-traffic --promote-latest --skip-build`.
3. Suspends staging services after successful production release (mandatory).
4. Removes staging-generated override artifacts unless `--keep-artifacts` is set.

Promotion requires `platform/infra/environments/prod/terraform.tfvars`. If it is missing, the command fails fast instead of skipping Terraform.

### Promotion options

- `--summary-file <path>`: summary source path for image/tag/services metadata.
- `--image-tag <tag>`: override the tag from summary metadata.
- `--prod-project <id>`: explicit production project override.
- `--prod-region <region>`: explicit production region override.
- `--keep-artifacts`: keep release artifact files after promotion.
- `--skip-artifact-prune`: skip post-release Artifact Registry version pruning.

## Suspend staging explicitly

```bash
./platform/infra/scripts/release.sh suspend-staging
```

Suspend options:
- `--project <id>`: production project override
- `--region <region>`: project region override
- `--service-prefix <value>`: service prefix override for this environment
- `--lb-name-prefix <value>`: load balancer prefix override for this environment
- `--services <csv>`: limit suspension scope to selected services
- `--keep-lb-forwarding-rules`: keep staging LB forwarding rules instead of deleting them

## Example deployment sequence

1. Build and verify staging:
   - `./platform/infra/scripts/release.sh staging --image-tag "$(git rev-parse --short HEAD)"`
2. Promote after staging verification:
   - `./platform/infra/scripts/release.sh promote`

## MCP verification

After frontend is included in a release, verify MCP transport health from the unified runtime:

```bash
curl -fsS "$(./platform/infra/scripts/tf.sh staging output -json service_urls | jq -r '.frontend')/mcp/health"
```

Expected response:

```json
{"service":"mcp","status":"ok"}
```

## Frontend-only deploy

If only frontend code changed and no Terraform/app-wide deploy is needed:

```bash
PROJECT_ID=<project> REGION=<region> \
  ./platform/infra/deploy/scripts/frontend.sh
```

Use `CLOUD_RUN_NO_TRAFFIC=1` for staged frontend rollout and then promote traffic with `gcloud run services update-traffic`.

## Rotating secrets (recommended workflow)

This repo avoids mutable production aliases and defaults production release secret resolution to `prod`.

1. Add a new secret version:

```bash
printf '%s' "$NEW_VALUE" | gcloud secrets versions add <SECRET_NAME> \
  --project <project> \
  --data-file=-
```

2. Move alias locally:

```bash
./platform/infra/scripts/ensure_secret_aliases.sh \
  --project <project> \
  --alias staging \
  --secrets "<SECRET_NAME>"
```

3. Deploy staging with a per-secret override:

```bash
SECRET_VERSION_<SECRET_NAME>=staging \
  ./platform/infra/scripts/release.sh staging --image-tag "$(git rev-parse --short HEAD)"
```

4. Promote to prod after validation:

```bash
./platform/infra/scripts/ensure_secret_aliases.sh \
  --project <project> \
  --alias prod \
  --secrets "<SECRET_NAME>"

./platform/infra/scripts/release.sh promote
```
