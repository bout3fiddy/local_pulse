import { createInterface } from "node:readline/promises";
import { stdin, stdout, stderr } from "node:process";

import { formatUserCodeForDisplay } from "@localpulse/api-contracts";

import { EXIT } from "../docs/flags";
import { hasOption, readStringOption, type parseArgv } from "../lib/argv";
import { emitError } from "../lib/emit";
import { getCredentialsPath, deleteCredentials, resolveToken } from "../lib/credentials";
import { loginWithDeviceFlow } from "../lib/device-flow";
import { loginWithToken } from "../lib/login";
import { deletePendingDevice } from "../lib/pending-device";
import { isLikelyCliToken } from "../lib/token";
import { verifyCliToken } from "../lib/upload-client";
import type { ResolvedEnv } from "../lib/config";
import { authHelp, authLoginHelp } from "../help";

export async function runAuth(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  if (hasOption(parsed, "help") && parsed.positionals.length === 0) {
    stdout.write(authHelp());
    return;
  }

  const subcommand = parsed.positionals[0];
  if (!subcommand || !["login", "logout", "status"].includes(subcommand)) {
    throw new Error("Usage: localpulse auth <login|logout|status>. Run `localpulse auth --help` for details.");
  }

  if (subcommand === "login") {
    await runAuthLogin(parsed, env);
  } else if (subcommand === "status") {
    await runAuthStatus(parsed, env);
  } else {
    await runAuthLogout(parsed);
  }
}

async function runAuthLogin(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(authLoginHelp());
    return;
  }

  const jsonOutput = hasOption(parsed, "json");
  const apiUrl = readStringOption(parsed, "api-url")?.trim() || env.api_url;

  if (hasOption(parsed, "device")) {
    await runAuthLoginDevice(apiUrl, jsonOutput);
    return;
  }

  const token = await resolveLoginToken(readStringOption(parsed, "token"));
  if (!isLikelyCliToken(token)) {
    throw new Error("Invalid token format. Expected lp_cli_<uuid>_<secret> or lp_mcp_<uuid>_<secret>.");
  }

  const result = await loginWithToken(apiUrl, token);
  if (jsonOutput) {
    stdout.write(`${JSON.stringify({ authenticated: true, credentials_path: result.credentials_path })}\n`);
  } else {
    stdout.write(`Authenticated. Credentials saved to ${result.credentials_path}\n`);
  }
}

async function runAuthLoginDevice(apiUrl: string, jsonOutput: boolean): Promise<void> {
  const result = await loginWithDeviceFlow(apiUrl, {
    onCodeIssued: (info) => {
      if (jsonOutput) {
        // In --json mode, stdout stays a single parseable JSON document
        // (the final success payload below). The issued-code info goes
        // to stderr so automation that wraps the CLI can still surface
        // the verification URL to its user without breaking JSON.parse
        // on stdout.
        stderr.write(
          `${JSON.stringify({
            kind: "device_code_issued",
            user_code: info.user_code,
            verification_uri: info.verification_uri,
            verification_uri_complete: info.verification_uri_complete,
            expires_in: info.expires_in,
            interval: info.interval,
          })}\n`,
        );
        return;
      }
      stdout.write("\n");
      stdout.write("🔑  Authorize this CLI:\n");
      stdout.write(`     Open ${info.verification_uri_complete}\n`);
      stdout.write(
        `     (the URL already carries code ${formatUserCodeForDisplay(info.user_code)} — verify it matches before approving)\n`,
      );
      stdout.write("Waiting for approval...\n");
    },
  });
  if (jsonOutput) {
    stdout.write(
      `${JSON.stringify({
        authenticated: true,
        credentials_path: result.credentials_path,
        flow: "device_code",
      })}\n`,
    );
  } else {
    stdout.write(`✓ Authenticated. Credentials saved to ${result.credentials_path}\n`);
  }
}

async function runAuthLogout(parsed: ReturnType<typeof parseArgv>): Promise<void> {
  const jsonOutput = hasOption(parsed, "json");
  const deleted = await deleteCredentials();
  // Explicit logout is the operator's signal to invalidate any in-flight
  // device-code pairing — otherwise an approved-but-unconsumed pending
  // state could silently re-authenticate the next non-TTY command.
  const pendingCleared = await deletePendingDevice();
  if (jsonOutput) {
    stdout.write(`${JSON.stringify({ logged_out: deleted, pending_cleared: pendingCleared })}\n`);
  } else if (deleted) {
    stdout.write("Logged out. Credentials removed.\n");
  } else {
    stdout.write("No credentials found.\n");
  }
}

async function runAuthStatus(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  const jsonOutput = hasOption(parsed, "json");
  const token = await resolveToken();
  const apiUrl = env.api_url;
  const credentialsPath = getCredentialsPath();
  const source = process.env.LP_TOKEN?.trim() ? "LP_TOKEN" : credentialsPath;

  if (!token) {
    if (env.auth_optional) {
      if (jsonOutput) {
        stdout.write(`${JSON.stringify({ authenticated: false, auth_required: false, api_url: apiUrl })}\n`);
      } else {
        stdout.write(`Auth not required (local server at ${apiUrl}).\n`);
      }
      return;
    }
    emitError(
      {
        ok: false,
        kind: "auth_failed",
        message: "Not authenticated.",
        remedy: "Run `localpulse auth login` or set LP_TOKEN.",
        exit_code: EXIT.auth,
        authenticated: false,
        source: null,
        reason: "no_token",
      },
      {
        jsonOutput,
        humanText: "Not authenticated. Run `localpulse auth login` or set LP_TOKEN.\n",
      },
    );
    return;
  }

  try {
    const result = await verifyCliToken(apiUrl, token);
    if (jsonOutput) {
      stdout.write(`${JSON.stringify({ authenticated: true, email: result.email, api_url: apiUrl, source })}\n`);
    } else {
      stdout.write(`Authenticated as ${result.email}\n`);
      stdout.write(`  API:         ${apiUrl}\n`);
      stdout.write(`  Credentials: ${source}\n`);
    }
  } catch (error) {
    const detail = error instanceof Error ? error.message : "Token verification failed";
    const humanText = `Authentication failed: ${detail}\n  API:         ${apiUrl}\n  Credentials: ${source}\n`;
    emitError(
      {
        ok: false,
        kind: "auth_failed",
        message: `Authentication failed: ${detail}`,
        remedy: "Verify the token at https://localpulse.nl/dev, then rerun `localpulse auth login`.",
        exit_code: EXIT.auth,
        authenticated: false,
        api_url: apiUrl,
        source,
        error: detail,
      },
      { jsonOutput, humanText },
    );
  }
}

async function resolveLoginToken(explicitToken?: string): Promise<string> {
  if (explicitToken?.trim()) {
    return explicitToken.trim();
  }

  if (!stdin.isTTY || !stdout.isTTY) {
    throw new Error(
      `No token provided. Visit https://localpulse.nl/dev and rerun with --token, or set LP_TOKEN. Credentials path: ${getCredentialsPath()}`,
    );
  }

  stdout.write("Create or copy a token from https://localpulse.nl/dev\n");
  const readline = createInterface({ input: stdin, output: stdout });
  try {
    const token = await readline.question("Paste token: ");
    if (!token.trim()) {
      throw new Error("Token is required.");
    }
    return token.trim();
  } finally {
    readline.close();
  }
}
