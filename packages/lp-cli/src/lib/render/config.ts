import type { Styles } from "./styles";

export type ConfigState = {
  apiUrl: string;
  configPath: string;
};

export function formatConfig(state: ConfigState, styles: Styles): string {
  return [
    `API URL: ${styles.url(state.apiUrl)}`,
    `Config:  ${styles.dim(state.configPath)}`,
    "",
  ].join("\n");
}

export function formatConfigUpdated(
  apiUrl: string,
  configPath: string,
  styles: Styles,
): string {
  return [
    `${styles.ok("API URL set to")} ${styles.url(apiUrl)}`,
    `Config saved to ${styles.dim(configPath)}`,
    "",
  ].join("\n");
}

export function formatConfigReset(deleted: boolean, styles: Styles): string {
  return deleted
    ? `${styles.ok("Config reset to defaults.")}\n`
    : `${styles.dim("No config file found (already using defaults).")}\n`;
}
