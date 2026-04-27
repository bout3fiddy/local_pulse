import { formatUserCodeForDisplay } from "@localpulse/api-contracts";

import type { FailureEnvelope } from "../emit";
import { safeText } from "./format-value";
import type { Styles } from "./styles";

export type AuthAuthenticated = {
  email: string;
  apiUrl: string;
  source: string;
};

export type AuthAnonymous = {
  apiUrl: string;
};

export type DeviceCodeInfo = {
  user_code: string;
  verification_uri: string;
  verification_uri_complete: string;
};

export function formatAuthLoginSuccess(credentialsPath: string, styles: Styles): string {
  return `${styles.icon("✓")} ${styles.ok("Authenticated.")} Credentials saved to ${styles.dim(safeText(credentialsPath))}\n`;
}

export function formatAuthDevicePrompt(info: DeviceCodeInfo, styles: Styles): string {
  return [
    "",
    `${styles.icon("🔑")}  ${styles.title("Authorize this CLI:")}`,
    `     Open ${styles.url(safeText(info.verification_uri_complete))}`,
    `     ${styles.dim(`(the URL already carries code ${formatUserCodeForDisplay(info.user_code)} — verify it matches before approving)`)}`,
    `${styles.hint("Waiting for approval...")}`,
    "",
  ].join("\n");
}

export function formatAuthAnonymousLocal(apiUrl: string, styles: Styles): string {
  return `${styles.dim("Auth not required")} (local server at ${styles.url(safeText(apiUrl))}).\n`;
}

export function formatAuthStatusOk(state: AuthAuthenticated, styles: Styles): string {
  return [
    `${styles.icon("✓")} ${styles.ok("Authenticated as")} ${styles.title(safeText(state.email))}`,
    `  API:         ${styles.url(safeText(state.apiUrl))}`,
    `  Credentials: ${styles.dim(safeText(state.source))}`,
    "",
  ].join("\n");
}

export function formatAuthStatusUnauthenticated(apiUrl: string, styles: Styles): string {
  return `${styles.err("Not authenticated.")} Run \`${styles.code("localpulse auth login --device")}\`.\n  API: ${styles.url(safeText(apiUrl))}\n`;
}

export function formatAuthStatusFailure(args: {
  detail: string;
  apiUrl: string;
  source: string;
  styles: Styles;
}): string {
  const { detail, apiUrl, source, styles } = args;
  return [
    `${styles.err("Authentication failed:")} ${safeText(detail)}`,
    `  API:         ${styles.url(safeText(apiUrl))}`,
    `  Credentials: ${styles.dim(safeText(source))}`,
    `  Run \`${styles.code("localpulse auth login --device")}\`.`,
    "",
  ].join("\n");
}

export function formatAuthLoggedOut(deleted: boolean, styles: Styles): string {
  return deleted
    ? `${styles.ok("Logged out.")} Credentials removed.\n`
    : `${styles.dim("No credentials found.")}\n`;
}

export function formatHumanPairingStatusBlock(
  envelope: FailureEnvelope,
  apiUrl: string,
  styles: Styles,
): string {
  const userCode = typeof envelope.user_code === "string" ? envelope.user_code : "";
  const uri =
    typeof envelope.verification_uri_complete === "string"
      ? envelope.verification_uri_complete
      : typeof envelope.verification_uri === "string"
        ? envelope.verification_uri
        : "";
  // "" entries are paragraph separators — do not filter.
  return [
    "",
    `${styles.warn("Local Pulse CLI has a pending pairing")} that the human still needs to approve.`,
    "",
    `  Open ${styles.url(safeText(uri))}`,
    ...(userCode ? [`  ${styles.dim(`(the URL already carries code ${safeText(userCode)})`)}`] : []),
    "",
    `${styles.hint("Rerun the original command once approval happens.")} The CLI resumes from the pending pairing automatically.`,
    `  API: ${styles.url(safeText(apiUrl))}`,
    "",
  ].join("\n");
}
