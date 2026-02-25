# Architecture

## Design split

- Terraform (`platform/infra/`) defines and reconciles platform shape:
  - Cloud Run services
  - service accounts + IAM
  - Secret Manager accessor grants
  - Pub/Sub topic + push subscription
  - HTTPS load balancer + path routing
  - admin Cloud Run domain mapping
- Deploy scripts (`platform/infra/deploy/`) handle image build/push and runtime rollout actions.
- Deploy scripts should not mutate Terraform-owned infra resources (LB/PubSub/IAM/domain mapping).

This split keeps stateful infrastructure declarative while leaving app revision rollout strategy in release automation.

## Layout

```text
platform/infra/
  modules/              # Reusable primitives
  stacks/local_pulse/   # App-level composition
  environments/
    prod/               # prod root
    staging/            # staging root
  deploy/
    scripts/            # runtime deploy scripts
    dockerfiles/        # image build definitions
    guides/             # deploy runbooks
  scripts/
    tf.sh               # terraform wrapper
    export_runtime_config.sh
    release.sh
    # release.sh (staging | promote | suspend-staging)
  docs/
```

## Environment model

- Each environment has its own:
  - backend state path (`backend.hcl`)
  - variables (`terraform.tfvars`)
  - root module invocation
- `service_name_prefix` and `service_account_prefix` are used to isolate staging names.

## Service topology (managed)

- Public services:
  - frontend
    - includes frontend routes + ingestion API + MCP transport
  - admin-analytics (optional, controlled by `enable_admin_analytics`)
- Internal-only services:
  - enrichment-worker
- Messaging:
  - topic `poster-enrichment` (+ env-specific names if overridden)
  - push subscription to `enrichment-worker` `/pubsub-push`

## Routing model

- HTTPS LB maps:
  - default traffic -> frontend
  - `/ingestion/*` and `/mcp*` -> frontend (unified public runtime)
- Admin domain mapping is separate (Cloud Run domain mapping).
- MCP domain mapping is optional and separate (Cloud Run domain mapping to frontend).
