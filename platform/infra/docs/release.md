# Release Flow

`platform/infra/scripts/release.sh` is the operator entrypoint.

## Subcommands

- `release.sh staging`: build/deploy staging and write `platform/infra/generated/staging/staging-release-latest.json`
- `release.sh promote`: promote latest staging image tag to prod and suspend staging
- `release.sh suspend-staging`: suspend staging services directly

## Staging

```bash
./platform/infra/scripts/release.sh staging --image-tag "$(git rev-parse --short HEAD)"
```

Default behavior:
1. Detect changed services when `--services` is not provided.
2. Build via Cloud Build.
3. Run OpenTofu apply for staging.
4. Preflight + deploy selected services.
5. Write staging summary file.

Options:
- `--image-tag <tag>`
- `--services <csv>` (`base,frontend,enrichment,admin`)
- `--base-ref <ref>`
- `--secret-version-default <version>` (default in staging wrapper: `prod`)
- `--no-traffic`
- `--promote-latest`
- `--skip-tofu`
- `--skip-artifact-prune`
- `--keep-preview-overrides`
- `--skip-dns-check` (break-glass)

## Promote

```bash
./platform/infra/scripts/release.sh promote
```

Default behavior:
1. Resolve image tag from `platform/infra/generated/staging/staging-release-latest.json`.
2. Run production release with `--no-traffic --promote-latest --skip-build`.
3. Run production OpenTofu apply (mandatory).
4. Suspend staging services.

Options:
- `--summary-file <path>`
- `--image-tag <tag>`
- `--prod-project <id>`
- `--prod-region <region>`
- `--keep-artifacts`
- `--skip-artifact-prune`
- `--keep-staging-lb-forwarding-rules`

## Suspend staging

```bash
./platform/infra/scripts/release.sh suspend-staging
```

Options:
- `--project <id>` (target/staging project override)
- `--region <region>`
- `--service-prefix <value>`
- `--lb-name-prefix <value>`
- `--services <csv>`
- `--keep-lb-forwarding-rules`

## Frontend-only deploy

```bash
PROJECT_ID=<project> REGION=<region> ./platform/infra/deploy/scripts/frontend.sh
```

Use `CLOUD_RUN_NO_TRAFFIC=1` for staged rollout.
