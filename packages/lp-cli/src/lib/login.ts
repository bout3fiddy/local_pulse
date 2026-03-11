import { saveCredentials } from "./credentials";
import { callMcpTool } from "./mcp-client";
import { verifyCliToken } from "./upload-client";

const LOGIN_NEXT_COMMANDS = [
  "lp directives",
  'lp search "amsterdam events"',
  "lp ingest ./poster.jpg",
];

export async function loginWithToken(
  apiUrl: string,
  token: string,
): Promise<Record<string, unknown>> {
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

async function fetchCapabilitiesVersion(apiUrl: string): Promise<unknown> {
  try {
    const capabilities = await callMcpTool<Record<string, unknown>>(apiUrl, "lp.capabilities.get", {});
    return capabilities.version ?? null;
  } catch {
    return null;
  }
}
