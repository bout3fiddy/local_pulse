import { chmod, mkdir, readFile, unlink, writeFile } from "node:fs/promises";
import { homedir } from "node:os";
import { dirname, join } from "node:path";

import { DEFAULT_API_URL, normalizeApiUrl } from "../wire/api-url";
import { emitWarning } from "../emit";

export type StoredCredentials = {
  token?: string;
  api_url: string;
};

export function getCredentialsPath(): string {
  return join(process.env.XDG_CONFIG_HOME?.trim() || join(homedir(), ".config"), "localpulse", "credentials.json");
}

export async function loadStoredCredentials(): Promise<StoredCredentials | null> {
  const path = getCredentialsPath();
  let raw: string;
  try {
    raw = await readFile(path, "utf8");
  } catch (error) {
    if (isMissingFileError(error)) {
      return null;
    }
    throw error;
  }

  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    emitWarning(
      "credentials_corrupted",
      { path },
      {
        humanText: `Warning: credentials file is corrupted (${path}). Run \`localpulse auth login --device\` to re-authenticate.\n`,
      },
    );
    return null;
  }

  const creds = parsed as Partial<StoredCredentials>;
  if (!creds.api_url || typeof creds.api_url !== "string") {
    emitWarning(
      "credentials_missing_api_url",
      { path },
      {
        humanText: `Warning: credentials file is missing api_url (${path}). Run \`localpulse auth login --device\` to re-authenticate.\n`,
      },
    );
    return null;
  }

  return {
    api_url: normalizeApiUrl(creds.api_url),
    token: typeof creds.token === "string" ? creds.token.trim() || undefined : undefined,
  };
}

export async function saveCredentials(credentials: StoredCredentials): Promise<string> {
  const path = getCredentialsPath();
  await mkdir(dirname(path), { recursive: true });
  await writeFile(
    path,
    JSON.stringify(
      {
        api_url: normalizeApiUrl(credentials.api_url),
        token: credentials.token?.trim() || undefined,
      },
      null,
      2,
    ) + "\n",
    {
      encoding: "utf8",
      mode: 0o600,
    },
  );
  await chmod(path, 0o600);
  return path;
}

export async function deleteCredentials(): Promise<boolean> {
  const path = getCredentialsPath();
  try {
    await unlink(path);
    return true;
  } catch (error) {
    if (isMissingFileError(error)) {
      return false;
    }
    throw error;
  }
}

export async function resolveApiUrl(): Promise<string> {
  const envApiUrl = process.env.LP_API_URL?.trim();
  if (envApiUrl) {
    return normalizeApiUrl(envApiUrl);
  }

  const stored = await loadStoredCredentials();
  return stored?.api_url ?? DEFAULT_API_URL;
}

export async function resolveToken(): Promise<string | undefined> {
  const envToken = process.env.LP_TOKEN?.trim();
  if (envToken) {
    return envToken;
  }

  const stored = await loadStoredCredentials();
  return stored?.token?.trim() || undefined;
}

export function isMissingFileError(error: unknown): error is NodeJS.ErrnoException {
  return Boolean(error && typeof error === "object" && "code" in error && error.code === "ENOENT");
}
