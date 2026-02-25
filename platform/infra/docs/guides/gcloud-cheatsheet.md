# GCloud Command Cheat Sheet

## Logs (Cloud Run)

Tail enrichment worker logs:

```bash
gcloud logs tail \
  --project <project-id> \
  --service=enrichment-worker \
  --region=europe-west1
```

Tail unified frontend runtime logs (frontend + ingestion + MCP):

```bash
gcloud logs tail \
  --project <project-id> \
  --service=frontend \
  --region=europe-west1
```

Filter logs by poster_id:

```bash
gcloud logs read \
  "resource.type=cloud_run_revision \
   AND resource.labels.service_name=enrichment-worker \
   AND textPayload:\"<poster-id>\"" \
  --project <project-id> \
  --limit 100
```

## Pub/Sub

Trigger enrichment for a poster:

```bash
gcloud pubsub topics publish poster-enrichment \
  --project <project-id> \
  --attribute=poster_id=<poster-id> \
  --message=""
```

### Re-enrich a stuck poster (full flow, Local Pulse prod)

1) Confirm project + topic (Local Pulse prod):

```bash
gcloud config get-value project
gcloud pubsub topics list --project localpulse-469114
```

2) Reset the poster status (Supabase SQL editor):

```sql
UPDATE posters
SET status = 'pending_enrichment',
    enriched_at = NULL,
    failed_reason = NULL,
    updated_at = NOW()
WHERE poster_id = '<poster-id>';
```

3) Publish to Pub/Sub:

```bash
gcloud pubsub topics publish poster-enrichment \
  --project localpulse-469114 \
  --attribute=poster_id=<poster-id> \
  --message=""
```

4) Verify status (Supabase SQL editor):

```sql
SELECT status, failed_reason, enriched_at, compiled_at
FROM posters
WHERE poster_id = '<poster-id>';
```

## Secrets (safe, no value output)

Describe a secret (metadata only):

```bash
gcloud secrets describe TEXT_MODEL --project <project-id>
```

List versions:

```bash
gcloud secrets versions list TEXT_MODEL --project <project-id>
```

Describe a specific version (metadata only):

```bash
gcloud secrets versions describe <version> --secret=TEXT_MODEL --project <project-id>
```

Add a new secret version:

```bash
printf '%s' '<model-id>' | \
  gcloud secrets versions add TEXT_MODEL --data-file=- --project <project-id>
```
