const CLI_TOKEN_PATTERNS = [
  /^lp_cli_[0-9a-fA-F-]{36}_.+$/,
  /^lp_mcp_[0-9a-fA-F-]{36}_.+$/,
];

export function isLikelyCliToken(token: string): boolean {
  return CLI_TOKEN_PATTERNS.some((pattern) => pattern.test(token.trim()));
}
