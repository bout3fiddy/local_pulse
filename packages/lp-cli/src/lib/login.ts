import { saveCredentials } from "./credentials";
import { callMcpTool, McpToolError } from "./mcp-client";
import type { CapabilitiesResult } from "./mcp-tool-types";
import { verifyCliToken } from "./upload-client";

const LOGIN_NEXT_COMMANDS = [
  "lp directives",
  'lp search "amsterdam events"',
  "lp ingest ./poster.jpg",
];

export type LoginResult = {
  saved: true;
  validation: "authenticated_cli_probe";
  api_url: string;
  credentials_path: string;
  capabilities_version: string | null;
  next: string[];
};

export async function loginWithToken(
  apiUrl: string,
  token: string,
): Promise<LoginResult> {
  await verifyCliToken(apiUrl, token);
  const credentialsPath = await saveCredentials({
    api_url: apiUrl,
    token,
  });

  return {
    saved: true,
    validation: "authenticated_cli_probe",
    api_url: apiUrl,
    credentials_path: credentialsPath,
    capabilities_version: await fetchCapabilitiesVersion(apiUrl),
    next: LOGIN_NEXT_COMMANDS,
  };
}

async function fetchCapabilitiesVersion(apiUrl: string): Promise<string | null> {
  try {
    const capabilities = await callMcpTool<CapabilitiesResult>(
      apiUrl,
      "lp.capabilities.get",
      {},
    );
    return capabilities.version ?? null;
  } catch (error) {
    if (error instanceof McpToolError || error instanceof TypeError) {
      return null;
    }
    throw error;
  }
}
