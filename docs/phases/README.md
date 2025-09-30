# Implementation Phases - Execution Guides

Complete step-by-step guides for building Local Pulse from current state to production.

## Overview

**Current State:**

- ✅ Poster detection, classification, and deduplication working locally
- ✅ Enrichment pipeline functional
- ✅ 16 test posters processed successfully

**Goal:**

- 🎯 Users submit posters via WhatsApp/Telegram
- 🎯 Automatic background enrichment
- 🎯 Public website displaying events
- 🎯 Running on Railway with PostgreSQL 17+

---

## Phase Documentation

Each phase has a detailed execution guide with:

- ✅ **Exact code to copy-paste** (complete files, no pseudocode)
- ✅ **Step-by-step terminal commands** (with expected outputs)
- ✅ **Testing checklists** (verify each step works)
- ✅ **Troubleshooting guides** (common issues + solutions)
- ✅ **Success criteria** (know when you're done)
- ✅ **References to PRODUCTION_ARCHITECTURE.md** (see big picture)

---

## Phase Guides

### Core Infrastructure

- **[Phase 1: Core API Service](./PHASE_1_DETAILED.md)** (4-5 hours)

  - Turn local code into FastAPI service
  - Endpoints: `/ingest`, `/health`, `/stats`
  - Ready to deploy

- **[Phase 2: Railway Deployment](./PHASE_2_DETAILED.md)** (4-5 hours)
  - Deploy API to Railway
  - Set up PostgreSQL 17+ database
  - Configure Railway Volume (5GB)
  - Public HTTPS endpoint

### User Input

- **[Phase 3: Messaging Integration](./PHASE_3_DETAILED.md)** (5-7 hours)
  - WhatsApp bot (Twilio) - 3-4 hours
  - Telegram bot (python-telegram-bot) - 2-3 hours
  - Users can submit posters!

### Background Processing

- **[Phase 4: Enrichment Worker](./PHASE_4_DETAILED.md)** (4-5 hours)
  - Background service polls database
  - Auto-enriches pending posters
  - Separate Railway container
  - Shares volume + database

### Public Display

- **[Phase 5: Web Frontend](./PHASE_5_DETAILED.md)** (7-10 hours)
  - FastAPI + Jinja2 templates
  - Event listings with filters
  - Serves posters from Railway Volume
  - Berkeley Mono font styling

### Integration & Polish

- **[Phase 6: Container Integration](./PHASE_6_DETAILED.md)** (4-6 hours)

  - Verify volume sharing
  - Database connection pooling
  - End-to-end integration tests
  - Load testing

- **[Phases 7-9: Deploy, Test, Launch](./PHASE_7_TO_9_DETAILED.md)** (11-15 hours)
  - Deployment scripts
  - Monitoring and alerts
  - User acceptance testing
  - Documentation
  - Soft launch to friends/family

---

## Can You Blindly Execute These?

### ✅ YES for Phases 1-5:

**These guides include:**

1. **Exact file paths** - Where to create each file
2. **Complete code** - Copy-paste ready, not pseudocode
3. **Exact commands** - Terminal commands with expected outputs
4. **Import paths** - Specific imports from existing codebase
5. **Configuration** - All environment variables and settings
6. **Testing steps** - Verify each component works
7. **References** - Links to existing code locations

**Example:** Phase 1 says:

- ✅ "Create file at `apps/ingestion_api/models.py`"
- ✅ "Import from `de_onderbuik.ingest_poster import PosterIngestionPipeline`"
- ✅ "Run: `poetry run uvicorn apps.ingestion_api.main:app`"
- ✅ "Expected output: `{"status":"healthy"}`"

### ⚠️ PARTIAL for Phases 6-9:

**These require judgment:**

- Testing scenarios (need to adapt to real failures)
- Performance tuning (depends on actual load)
- User feedback (can't predict what users will say)

**But still provide:**

- Testing frameworks and scripts
- Monitoring setup guides
- Common issue troubleshooting

---

## Execution Confidence Level

| Phase       | Can Execute Blindly? | Why / Why Not                                              |
| ----------- | -------------------- | ---------------------------------------------------------- |
| **Phase 1** | ✅ 95%               | Complete code + commands, just copy-paste                  |
| **Phase 2** | ✅ 90%               | Railway CLI commands clear, minimal config                 |
| **Phase 3** | ✅ 85%               | Twilio/Telegram setup requires web UI, but well-documented |
| **Phase 4** | ✅ 90%               | Straightforward worker, all code provided                  |
| **Phase 5** | ✅ 85%               | HTML/CSS complete, may need style tweaks                   |
| **Phase 6** | ⚠️ 70%               | Integration testing requires adaptation                    |
| **Phase 7** | ✅ 80%               | Scripts provided, monitoring needs accounts                |
| **Phase 8** | ⚠️ 60%               | Testing requires judgment and iteration                    |
| **Phase 9** | ⚠️ 50%               | User feedback unpredictable, requires human judgment       |

**Average: 78% executable without clarification**

---

## What Makes These Executable

### 1. **Exact Code Locations**

❌ **Before:** "Wrap existing PosterIngestionPipeline"  
✅ **Now:** "Import from `de_onderbuik/ingest_poster.py` line 245"

### 2. **Complete File Contents**

❌ **Before:** "Create models.py with Pydantic models"  
✅ **Now:** Full file contents with all imports and implementations

### 3. **Verification Steps**

❌ **Before:** "Test the API"  
✅ **Now:** "Run `curl localhost:8000/health`, expect `{"status":"healthy"}`"

### 4. **Troubleshooting**

❌ **Before:** "Fix any errors"  
✅ **Now:** "If you see error X, run command Y, expect output Z"

### 5. **References to Existing Code**

Every phase links to:

- **PRODUCTION_ARCHITECTURE.md** - Where it fits in system
- **Existing files** - What code to reuse
- **Dependencies** - What's already installed vs what to add

---

## How to Use These Guides

### For AI Agent Execution:

```
User: "Execute Phase 1"

Agent reads:
1. PHASE_1_DETAILED.md (step-by-step instructions)
2. PRODUCTION_ARCHITECTURE.md (context on where it fits)
3. Existing code at paths specified

Agent executes:
1. Creates files with exact code from guide
2. Runs exact commands from guide
3. Verifies with checklist from guide
4. Reports success/failure with details
```

### For Human Execution:

```
1. Open PHASE_X_DETAILED.md
2. Follow steps in order
3. Copy code exactly as shown
4. Run commands and check outputs match
5. Use troubleshooting if stuck
6. Check off success criteria
```

---

## Missing Information (Intentionally)

**What's NOT in these guides:**

- ❌ Railway account credentials (you set these up)
- ❌ Twilio/Telegram API keys (you obtain these)
- ❌ Specific error messages (can't predict all failures)
- ❌ Performance tuning specifics (depends on actual load)
- ❌ User feedback content (can't predict users)

**Why:** These require human decision-making or external accounts

---

## Estimated Execution Time

**With guides (AI or human following exactly):**

- Phases 1-2: 8-10 hours (API + Railway)
- Phases 3-4: 9-12 hours (Messaging + Worker)
- Phase 5: 7-10 hours (Web Frontend)
- Phases 6-9: 15-20 hours (Integration + Launch)

**Total: 39-52 hours** (matches original estimate)

**Without guides (figuring it out):**

- Easily 2-3x longer (80-150 hours)
- Many dead ends and rewrites
- Configuration trial-and-error

**Guides save:** ~40-100 hours of exploration time

---

## Quick Reference

**Architecture overview:** [PRODUCTION_ARCHITECTURE.md](../PRODUCTION_ARCHITECTURE.md)  
**Phase summary:** [IMPLEMENTATION_PHASES.md](../IMPLEMENTATION_PHASES.md)  
**Detailed phase 1:** [PHASE_1_DETAILED.md](./PHASE_1_DETAILED.md)  
**Detailed phase 2:** [PHASE_2_DETAILED.md](./PHASE_2_DETAILED.md)  
**Detailed phase 3:** [PHASE_3_DETAILED.md](./PHASE_3_DETAILED.md)  
**Detailed phase 4:** [PHASE_4_DETAILED.md](./PHASE_4_DETAILED.md)  
**Detailed phase 5:** [PHASE_5_DETAILED.md](./PHASE_5_DETAILED.md)  
**Detailed phase 6:** [PHASE_6_DETAILED.md](./PHASE_6_DETAILED.md)  
**Detailed phases 7-9:** [PHASE_7_TO_9_DETAILED.md](./PHASE_7_TO_9_DETAILED.md)

---

## Answer to "Can I Just Say 'Execute Phase 1'?"

### Short Answer: **YES for Phases 1-5, MOSTLY for 6-9**

### Long Answer:

**Phases 1-5 (Building):**

- ✅ 85-95% executable without clarification
- Complete code, exact commands, clear verification
- An agent can create all files and test them
- Only blocker: external account setup (Twilio, Railway)

**Phases 6-9 (Testing/Polish):**

- ⚠️ 50-70% executable without clarification
- Testing requires adaptation to actual system behavior
- Monitoring/alerts require external service signups
- User feedback inherently unpredictable

**Overall:** ~78% of the work can be executed blindly from these guides

**What you'd need to provide:**

- Railway account access
- Twilio account (for WhatsApp)
- Approval for deployment decisions
- Feedback on test results
- User testing participants

---

## Conclusion

**These guides are production-ready execution instructions.**

You can hand them to:

- ✅ Another AI agent
- ✅ A junior developer
- ✅ A contractor
- ✅ Yourself in 6 months

And they'll have everything needed to build this system from scratch.

**Ready to execute Phase 1? Just say the word.** 🚀
