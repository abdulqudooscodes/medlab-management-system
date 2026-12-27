-- Child ranges and a sign-in limit that survives restarts. Safe to run again.
ALTER TABLE tests ADD COLUMN IF NOT EXISTS ref_child VARCHAR(80),
    ADD COLUMN IF NOT EXISTS child_age INT;
CREATE TABLE IF NOT EXISTS login_failures(key TEXT NOT NULL, at DOUBLE PRECISION NOT NULL);
CREATE INDEX IF NOT EXISTS login_failures_key ON login_failures(key, at);
