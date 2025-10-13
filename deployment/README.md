# Local Pulse - GCP Deployment

**Status:** 95% Complete - Infrastructure operational, entity extraction needs refinement  
**Date:** October 13, 2025  
**Cost:** ~$10/month

---

## 🚀 Production Services

**Ingestion API:** https://ingestion-api-940133235587.europe-west1.run.app  
**Enrichment Worker:** https://enrichment-worker-940133235587.europe-west1.run.app

---

## 📋 Quick Reference

### 1. Trigger Enrichment (Manual)

```bash
python scripts/trigger_enrichment.py
python scripts/trigger_enrichment.py --wait  # Wait for completion
```

### 2. Query Enriched Data

```bash
# Get latest enriched poster as JSON
python scripts/compile_enriched_json.py --latest

# Get specific poster
python scripts/compile_enriched_json.py --poster-id <uuid>

# Save to file
python scripts/compile_enriched_json.py --latest --output result.json
```

### 3. Test Ingestion

```bash
curl -X POST https://ingestion-api-940133235587.europe-west1.run.app/api/v1/ingest \
  -F "file=@images/poster.jpg" | jq
```

### 4. Check Database

```bash
python query_gcp_db.py
```

---

## 📖 Documentation

- `FINAL_STATUS_OCT_13.md` - Complete status and what's working/not working
- `GCP_CURRENT_STATUS.md` - Detailed technical documentation
- `GCP_DEPLOYMENT_GUIDE.md` - Original deployment guide
- `RESUME_HERE.md` - Quick start for next session

---

## ✅ What Works

- Poster ingestion (detection, cropping, deduplication)
- Cloud Storage uploads
- Instant Cloud Tasks triggering
- Text extraction from posters
- Database updates

## ⚠️ Needs Work

- Entity extraction and storage
- Event extraction and storage

See `FINAL_STATUS_OCT_13.md` for details.

---

## 💰 Cost: ~$10/month

Cheaper than Railway and actually functional!

