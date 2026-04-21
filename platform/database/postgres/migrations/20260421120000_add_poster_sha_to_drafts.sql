-- Fix 5 — dedupe active drafts by (user, primary-poster sha256).
--
-- The webapp Create-draft form and `localpulse drafts create` both POST
-- /api/drafts blind-inserts a new row every time they're called. Uploading
-- the same poster twice produces two parallel drafts (see the "Beware of
-- Banshees" case). The collision should route the client to the existing
-- draft instead.
--
-- `primary_poster_sha256` is nullable so legacy rows keep working; new
-- inserts populate it from the uploaded poster bytes. The partial unique
-- index fires only on non-null shas for drafts that are still actionable —
-- published or archived drafts are allowed to share a sha with a new
-- draft (someone might ingest a 2026 event and then the same poster for
-- the 2027 sequel).

ALTER TABLE poster_drafts
    ADD COLUMN IF NOT EXISTS primary_poster_sha256 TEXT;

-- Active statuses per DRAFT_STATUSES in libs/api-contracts:
-- uploading / processing / ready. 'failed' is deliberately excluded —
-- a user retrying a failed upload should get a fresh row, not collide
-- with the dead one.
CREATE UNIQUE INDEX IF NOT EXISTS idx_poster_drafts_user_poster_sha_active
    ON poster_drafts (user_email, primary_poster_sha256)
    WHERE primary_poster_sha256 IS NOT NULL
      AND status IN ('uploading', 'processing', 'ready');

COMMENT ON COLUMN poster_drafts.primary_poster_sha256 IS
    'SHA-256 hex of the primary poster file bytes. Used by POST /api/drafts to collapse duplicate active drafts for the same user.';
