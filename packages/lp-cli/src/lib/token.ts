const CLI_TOKEN_PATTERN = /^lp_cli_[0-9a-fA-F-]{36}_.+$/;

export function isLikelyCliToken(token: string): boolean {
  return CLI_TOKEN_PATTERN.test(token.trim());
}
