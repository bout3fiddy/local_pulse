import { mkdir, readFile, unlink, writeFile } from "node:fs/promises";
import { homedir } from "node:os";
import { dirname, join } from "node:path";

import { isLocalUrl, normalizeApiUrl } from "../wire/api-url";
import { isMissingFileError, resolveApiUrl } from "../auth/credentials";
import { emitWarning } from "../emit";

export type CliConfig = {
  api_url?: string;
};

export type ResolvedEnv = {
  api_url: string;
  auth_optional: boolean;
};

export function getConfigPath(): string {
  return join(process.env.XDG_CONFIG_HOME?.trim() || join(homedir(), ".config"), "localpulse", "config.json");
}

export async function loadConfig(): Promise<CliConfig> {
  const path = getConfigPath();
  let raw: string;
  try {
    raw = await readFile(path, "utf8");
  } catch (error) {
    if (isMissingFileError(error)) return {};
    throw error;
  }

  try {
    const parsed = JSON.parse(raw);
    if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
      emitWarning(
        "config_not_object",
        { path },
        {
          humanText: `Warning: config file is not a JSON object (${path}). Using defaults.\n`,
        },
      );
      return {};
    }
    return parsed as CliConfig;
  } catch {
    emitWarning(
      "config_corrupted",
      { path },
      {
        humanText: `Warning: config file is corrupted (${path}). Using defaults.\n`,
      },
    );
    return {};
  }
}

export async function saveConfig(config: CliConfig): Promise<string> {
  const path = getConfigPath();
  await mkdir(dirname(path), { recursive: true });
  await writeFile(path, JSON.stringify(config, null, 2) + "\n", { encoding: "utf8", mode: 0o644 });
  return path;
}

export async function deleteConfig(): Promise<boolean> {
  const path = getConfigPath();
  try {
    await unlink(path);
    return true;
  } catch (error) {
    if (isMissingFileError(error)) return false;
    throw error;
  }
}

export async function resolveEnvContext(preloadedConfig?: CliConfig): Promise<ResolvedEnv> {
  const envApiUrl = process.env.LP_API_URL?.trim();
  if (envApiUrl) {
    const url = normalizeApiUrl(envApiUrl);
    return { api_url: url, auth_optional: isLocalUrl(url) };
  }

  const config = preloadedConfig ?? await loadConfig();
  if (config.api_url?.trim()) {
    const url = normalizeApiUrl(config.api_url);
    return { api_url: url, auth_optional: isLocalUrl(url) };
  }

  const url = await resolveApiUrl();
  return { api_url: url, auth_optional: isLocalUrl(url) };
}
