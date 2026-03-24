import { resolveToken } from "./credentials";

export async function requireToken(): Promise<string> {
  const token = await resolveToken();
  if (!token) {
    throw new Error("Authentication token is missing. Run `localpulse auth login` or set LP_TOKEN.");
  }
  return token;
}
