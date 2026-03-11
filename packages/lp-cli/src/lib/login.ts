import { saveCredentials } from "./credentials";
import { fetchCliInfo } from "./cli-read-client";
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
  cli_api_version: string | null;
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
    cli_api_version: await fetchCliInfoVersion(apiUrl),
    next: LOGIN_NEXT_COMMANDS,
  };
}

async function fetchCliInfoVersion(apiUrl: string): Promise<string | null> {
  try {
    const info = await fetchCliInfo(apiUrl);
    return info.version ?? null;
  } catch (error) {
    if (error instanceof Error) {
      return null;
    }
    throw error;
  }
}
