-- Rename workos_user_id to provider_user_id for provider-agnostic auth layer.
-- Existing mappings remain valid; new logins via Hanko will create new rows
-- using the Hanko user UUID as provider_user_id.

ALTER TABLE user_identity_map RENAME COLUMN workos_user_id TO provider_user_id;
