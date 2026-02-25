# Variables

## Where values are stored

Non-secret variables:
- `platform/infra/environments/<env>/terraform.tfvars`
- Common examples:
  - `project_id`
  - `region`
  - `domain_names`
  - `site_url`
  - `service_name_prefix`
  - `enable_admin_analytics`
  - `enable_mcp_domain_mapping`
  - `mcp_domain`
  - `admin_analytics_env_vars`

Secret values:
- Secret payloads remain in Google Secret Manager.
- Terraform stores only references and IAM grants (not secret contents).
- Release/deploy scripts read secret references from Cloud Run flags; they do not read runtime secrets from local `.env`.
- Secret version selection is controlled by:
  - `secret_versions` map in `terraform.tfvars` (defaults to `latest`).
  - rollout-time default `SECRET_VERSION_DEFAULT` (set via `platform/infra/scripts/release.sh --secret-version-default <version>`).
  - optional per-secret rollout overrides like `SECRET_VERSION_SUPABASE_DATABASE_URL=5`.

Recommended production default:
- use a Secret Manager version alias (e.g. `prod`) instead of `latest`.
- one-time setup: `./platform/infra/scripts/ensure_secret_aliases.sh --alias prod`
- when you rotate a secret (create a new version), `prod` does not move automatically; update the alias explicitly (then redeploy).

Image references:
- `service_images` map in `terraform.tfvars`.
- Service keys: `frontend`, `enrichment`, `admin`.
- Defaults are computed from Artifact Registry path and `:latest`.

## Auto-discovery from live GCP

Use this to bootstrap tfvars from current Cloud Run configuration:

```bash
./platform/infra/scripts/export_runtime_config.sh \
  --environment prod \
  --project localpulse-469114 \
  --region europe-west1
```

Outputs:
- `platform/infra/generated/<env>/runtime-config.json`
  - per-service:
    - current image
    - service account
    - plain env vars
    - secret env mappings + versions
- `platform/infra/generated/<env>/terraform.discovered.auto.tfvars.json`
  - starter `service_images`
  - starter `secret_versions`
  - starter `admin_analytics_env_vars`
  - basic environment settings

## Recommended process

1. Run `export_runtime_config.sh` for the target environment.
2. Review generated tfvars JSON.
3. Copy approved values into `platform/infra/environments/<env>/terraform.tfvars`.
4. Run `./platform/infra/scripts/tf.sh <env> plan`.
5. Apply only after plan is clean and expected.

## Staging defaults in this repo

`platform/infra/environments/staging/terraform.tfvars` is prefilled for:
- `project_id = "localpulse-469114"`
- prefixed service/service-account names (`staging-`)
- `staging.localpulse.nl` routing
- `enable_admin_analytics = false` (no admin service/domain mapping)

Ephemeral staging releases may also write:
- `platform/infra/environments/staging/secret_versions.auto.tfvars.json`
  - contains only secret version numbers (not secret values)
  - used to pin staging secrets when required for a specific rollout.
- `platform/infra/environments/staging/service_images.auto.tfvars.json`
  - contains bootstrap image refs discovered from live services
  - sets `enable_artifact_registry = false` for shared-project staging runs.
- `platform/infra/generated/staging/staging-release-latest.json`
  - contains staging release metadata used by `platform/infra/scripts/release.sh promote`.

Default staging releases using shared prod DB should run:

```bash
./platform/infra/scripts/release.sh staging
```

That command removes `secret_versions.auto.tfvars.json` unless `--keep-preview-overrides` is set, so shared-prod DB staging uses version alias `prod`.

## Existing production bootstrap note

If an environment already exists in GCP but is not yet in Terraform state:
- First `plan` may show creates for resources that already exist.
- Either:
  - import existing resources into state (preferred for zero recreation), or
  - create a fresh/prefixed environment and cut over.
