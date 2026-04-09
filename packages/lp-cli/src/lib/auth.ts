import { resolveToken } from "./credentials";
import type { ResolvedEnv } from "./config";

const LOCAL_BYPASS_TOKEN = "local-auth-bypass-token";

export async function requireTokenForEnv(env: ResolvedEnv): Promise<string> {
  const token = await resolveToken();
  if (token) return token;
  if (env.auth_optional) return LOCAL_BYPASS_TOKEN;
  throw new Error("Authentication token is missing. Run `localpulse auth login` or set LP_TOKEN.");
}
