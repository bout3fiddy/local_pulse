// Matches both backend-accepted CLI token prefixes: `lp_cli_` (issued
// via `auth login`) and `lp_mcp_` (issued via the MCP auth surface).
// Auth error copy advertises both; the client-side pattern must accept
// both so users pasting an `lp_mcp_` token don't bounce locally.
const CLI_TOKEN_PATTERN = /^lp_(cli|mcp)_[0-9a-fA-F-]{36}_.+$/;

export function isLikelyCliToken(token: string): boolean {
  return CLI_TOKEN_PATTERN.test(token.trim());
}
