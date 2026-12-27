-- Anonymous daily totals: what happened, in which city, through which source.
-- Holds no visitor data. Written by the backend, read by scripts/counts.ts.
CREATE TABLE IF NOT EXISTS daily_counts (
    day DATE NOT NULL,
    action TEXT NOT NULL,
    city TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL,
    total INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, action, city, source)
);

COMMENT ON TABLE daily_counts IS 'Anonymous daily totals per action, city and source';
