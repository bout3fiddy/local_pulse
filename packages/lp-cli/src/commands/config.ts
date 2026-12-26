import { stdout } from "node:process";

import {
  deleteConfig,
  getConfigPath,
  hasOption,
  loadConfig,
  resolveEnvContext,
  saveConfig,
  validateFlags,
  type parseArgv,
} from "../lib/runtime";
import type { SuccessEnvelope } from "../lib/emit";
import {
  formatConfig,
  formatConfigReset,
  formatConfigUpdated,
  currentStyles,
} from "../lib/render";
import { configHelp } from "../help";

export async function runConfig(
  parsed: ReturnType<typeof parseArgv>,
): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(configHelp());
    return;
  }

  const subcommand = parsed.positionals[0];
  const jsonOutput = hasOption(parsed, "json");

  const configKey =
    subcommand === "set"
      ? "config/set"
      : subcommand === "reset"
        ? "config/reset"
        : "config";
  validateFlags(
    parsed,
    configKey,
    subcommand ? `config ${subcommand}` : "config",
  );

  const styles = currentStyles();

  if (!subcommand) {
    const config = await loadConfig();
    const env = await resolveEnvContext(config);
    if (jsonOutput) {
      const envelope: SuccessEnvelope = {
        status: "success",
        code: "config_printed",
        config,
        resolved: { api_url: env.api_url },
      };
      stdout.write(`${JSON.stringify(envelope)}\n`);
    } else {
      stdout.write(
        formatConfig({ apiUrl: env.api_url, configPath: getConfigPath() }, styles),
      );
    }
    return;
  }

  if (subcommand === "set") {
    const key = parsed.positionals[1];
    const value = parsed.positionals[2];
    if (key !== "api-url" || !value?.trim()) {
      throw new Error(
        "Usage: localpulse config set api-url <url>\n\nExample:\n  localpulse config set api-url http://localhost:8000",
      );
    }
    const config = await loadConfig();
    config.api_url = value.trim();
    const path = await saveConfig(config);
    if (jsonOutput) {
      const envelope: SuccessEnvelope = {
        status: "success",
        code: "config_updated",
        api_url: config.api_url,
        config_path: path,
      };
      stdout.write(`${JSON.stringify(envelope)}\n`);
    } else {
      stdout.write(formatConfigUpdated(config.api_url, path, styles));
    }
    return;
  }

  if (subcommand === "reset") {
    const deleted = await deleteConfig();
    if (jsonOutput) {
      const envelope: SuccessEnvelope = {
        status: "success",
        code: "config_reset",
        reset: deleted,
      };
      stdout.write(`${JSON.stringify(envelope)}\n`);
    } else {
      stdout.write(formatConfigReset(deleted, styles));
    }
    return;
  }

  throw new Error(
    `Unknown config command: ${subcommand}. Run \`localpulse config --help\` for usage.`,
  );
}
