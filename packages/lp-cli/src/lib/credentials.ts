import { chmod, mkdir, readFile, unlink, writeFile } from "node:fs/promises";
import { homedir } from "node:os";
import { dirname, join } from "node:path";

import { DEFAULT_API_URL, normalizeApiUrl } from "./api-url";

export type StoredCredentials = {
  token?: string;
  api_url: string;
};

export function getDefaultApiUrl(): string {
  return normalizeApiUrl(process.env.LP_API_URL?.trim());
}

export function getCredentialsPath(): string {
  return join(process.env.XDG_CONFIG_HOME?.trim() || join(homedir(), ".config"), "localpulse", "credentials.json");
}

export async function loadStoredCredentials(): Promise<StoredCredentials | null> {
  const path = getCredentialsPath();
  try {
    const raw = await readFile(path, "utf8");
    const parsed = JSON.parse(raw) as Partial<StoredCredentials>;
    if (!parsed.api_url || typeof parsed.api_url !== "string") {
      return null;
    }
    return {
      api_url: normalizeApiUrl(parsed.api_url),
      token: typeof parsed.token === "string" ? parsed.token.trim() || undefined : undefined,
    };
  } catch (error) {
    if (isMissingFileError(error)) {
      return null;
    }
    throw error;
  }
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

function isMissingFileError(error: unknown): error is NodeJS.ErrnoException {
  return Boolean(error && typeof error === "object" && "code" in error && error.code === "ENOENT");
}
