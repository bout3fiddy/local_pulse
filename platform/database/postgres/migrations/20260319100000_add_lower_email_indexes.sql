-- Functional indexes for case-insensitive email lookups used by CLI token
-- resolution (cli_token_routes._resolve_auth_user_id_for_cli).
-- Without these, lower(email) queries full-scan both tables.

CREATE INDEX IF NOT EXISTS idx_user_profiles_lower_email
    ON user_profiles (lower(email));

CREATE INDEX IF NOT EXISTS idx_user_identity_map_lower_email
    ON user_identity_map (lower(email));
