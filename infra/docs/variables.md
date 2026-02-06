# Variables

## Where values are stored

Non-secret variables:
- `infra/environments/<env>/terraform.tfvars`
- Common examples:
  - `project_id`
  - `region`
  - `domain_names`
  - `site_url`
  - `service_name_prefix`
  - `admin_analytics_env_vars`

Secret values:
- Secret payloads remain in Google Secret Manager.
- Terraform stores only references and IAM grants (not secret contents).
- Secret version selection is controlled by:
  - `secret_versions` map in `terraform.tfvars` (defaults to `latest`).

Image references:
- `service_images` map in `terraform.tfvars`.
- Defaults are computed from Artifact Registry path and `:latest`.

## Auto-discovery from live GCP

Use this to bootstrap tfvars from current Cloud Run configuration:

```bash
./infra/scripts/export_runtime_config.sh \
  --environment prod \
  --project localpulse-469114 \
  --region europe-west1
```

Outputs:
- `infra/generated/<env>/runtime-config.json`
  - per-service:
    - current image
    - service account
    - plain env vars
    - secret env mappings + versions
- `infra/generated/<env>/terraform.discovered.auto.tfvars.json`
  - starter `service_images`
  - starter `secret_versions`
  - starter `admin_analytics_env_vars`
  - basic environment settings

## Recommended process

1. Run `export_runtime_config.sh` for the target environment.
2. Review generated tfvars JSON.
3. Copy approved values into `infra/environments/<env>/terraform.tfvars`.
4. Run `./infra/scripts/tf.sh <env> plan`.
5. Apply only after plan is clean and expected.

## Existing production bootstrap note

If an environment already exists in GCP but is not yet in Terraform state:
- First `plan` may show creates for resources that already exist.
- Either:
  - import existing resources into state (preferred for zero recreation), or
  - create a fresh/prefixed environment and cut over.
