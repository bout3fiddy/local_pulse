const MCP_TOKEN_PATTERN = /^lp_mcp_[0-9a-fA-F-]{36}_.+$/;

export function isLikelyMcpToken(token: string): boolean {
  return MCP_TOKEN_PATTERN.test(token.trim());
}
