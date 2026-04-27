import { createInterface } from "node:readline/promises";
import { stdin, stdout, stderr } from "node:process";

import { EXIT } from "../docs/flags";
import {
  getColorEnabled,
  hasOption,
  readStringOption,
  validateFlags,
  type ResolvedEnv,
  type parseArgv,
} from "../lib/runtime";
import {
  AuthFormatError,
  authLoginNextAction,
  emitError,
  type SuccessEnvelope,
} from "../lib/emit";
import {
  buildPairingAwareAuthEnvelope,
  deleteCredentials,
  deletePendingDevice,
  getCredentialsPath,
  isLikelyCliToken,
  loginWithDeviceFlow,
  loginWithToken,
  resolveToken,
} from "../lib/auth";
import { verifyCliToken } from "../lib/wire";
import {
  formatAuthAnonymousLocal,
  formatAuthDevicePrompt,
  formatAuthLoggedOut,
  formatAuthLoginSuccess,
  formatAuthStatusFailure,
  formatAuthStatusOk,
  formatAuthStatusUnauthenticated,
  formatHumanPairingStatusBlock,
  makeStyles,
} from "../lib/render";
import { authHelp, authLoginHelp } from "../help";

// Every auth failure flows through the shared classifier or through
// `buildPairingAwareAuthEnvelope` — no command-local `NextAction`
// vocabulary. See AGENTS.md §envelope-contract for the `action` set.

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
  validateFlags(parsed, "auth/login", "auth login");

  const jsonOutput = hasOption(parsed, "json");
  const apiUrl = readStringOption(parsed, "api-url")?.trim() || env.api_url;

  if (hasOption(parsed, "device")) {
    await runAuthLoginDevice(apiUrl, jsonOutput);
    return;
  }

  const token = await resolveLoginToken(readStringOption(parsed, "token"));
  if (!isLikelyCliToken(token)) {
    throw new AuthFormatError(
      "Invalid token format. Expected lp_cli_<uuid>_<secret> or lp_mcp_<uuid>_<secret>.",
    );
  }

  const result = await loginWithToken(apiUrl, token);
  if (jsonOutput) {
    const envelope: SuccessEnvelope = {
      status: "success",
      code: "auth_ok",
      authenticated: true,
      credentials_path: result.credentials_path,
    };
    stdout.write(`${JSON.stringify(envelope)}\n`);
  } else {
    stdout.write(formatAuthLoginSuccess(result.credentials_path, makeStyles(getColorEnabled())));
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
            event: "device_code_issued",
            user_code: info.user_code,
            verification_uri: info.verification_uri,
            verification_uri_complete: info.verification_uri_complete,
            expires_in: info.expires_in,
            interval: info.interval,
            next_steps: [
              "Show `verification_uri_complete` to the human for approval in their browser.",
              "The CLI is blocking: it polls until approval lands, `expires_in` elapses, or the backend denies.",
              "On approval, a final JSON envelope with `status: \"success\"` arrives on stdout.",
            ],
          })}\n`,
        );
        return;
      }
      stdout.write(formatAuthDevicePrompt(info, makeStyles(getColorEnabled())));
    },
  });
  if (jsonOutput) {
    const envelope: SuccessEnvelope = {
      status: "success",
      code: "auth_ok",
      authenticated: true,
      credentials_path: result.credentials_path,
      flow: "device_code",
    };
    stdout.write(`${JSON.stringify(envelope)}\n`);
  } else {
    stdout.write(formatAuthLoginSuccess(result.credentials_path, makeStyles(getColorEnabled())));
  }
}

async function runAuthLogout(parsed: ReturnType<typeof parseArgv>): Promise<void> {
  validateFlags(parsed, "auth/logout", "auth logout");
  const jsonOutput = hasOption(parsed, "json");
  const deleted = await deleteCredentials();
  // Explicit logout is the operator's signal to invalidate any in-flight
  // device-code pairing — otherwise an approved-but-unconsumed pending
  // state could silently re-authenticate the next non-TTY command.
  const pendingCleared = await deletePendingDevice();
  if (jsonOutput) {
    const envelope: SuccessEnvelope = {
      status: "success",
      code: "auth_logged_out",
      logged_out: deleted,
      pending_cleared: pendingCleared,
    };
    stdout.write(`${JSON.stringify(envelope)}\n`);
  } else {
    stdout.write(formatAuthLoggedOut(deleted, makeStyles(getColorEnabled())));
  }
}

async function runAuthStatus(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  validateFlags(parsed, "auth/status", "auth status");
  const jsonOutput = hasOption(parsed, "json");
  const token = await resolveToken();
  const apiUrl = env.api_url;
  const credentialsPath = getCredentialsPath();
  const source = process.env.LP_TOKEN?.trim() ? "LP_TOKEN" : credentialsPath;

  const styles = makeStyles(getColorEnabled());
  if (!token) {
    if (env.auth_optional) {
      if (jsonOutput) {
        const envelope: SuccessEnvelope = {
          status: "success",
          code: "auth_anonymous",
          authenticated: false,
          auth_required: false,
          api_url: apiUrl,
        };
        stdout.write(`${JSON.stringify(envelope)}\n`);
      } else {
        stdout.write(formatAuthAnonymousLocal(apiUrl, styles));
      }
      return;
    }
    // Route through the shared helper so `auth status` returns the same
    // pairing envelope ensure-auth.ts emits mid-operation when a pending
    // pairing is live.
    const envelope = await buildPairingAwareAuthEnvelope(apiUrl, {
      authenticated: false,
      source: null,
      reason: "no_token",
    });
    emitError(envelope, {
      jsonOutput,
      humanText:
        envelope.code === "auth_device_pairing_required"
          ? formatHumanPairingStatusBlock(envelope, apiUrl, styles)
          : formatAuthStatusUnauthenticated(apiUrl, styles),
    });
    return;
  }

  try {
    const result = await verifyCliToken(apiUrl, token);
    if (jsonOutput) {
      const envelope: SuccessEnvelope = {
        status: "success",
        code: "auth_ok",
        authenticated: true,
        email: result.email,
        api_url: apiUrl,
        source,
      };
      stdout.write(`${JSON.stringify(envelope)}\n`);
    } else {
      stdout.write(formatAuthStatusOk({ email: result.email, apiUrl, source }, styles));
    }
  } catch (error) {
    const detail = error instanceof Error ? error.message : "Token verification failed";
    const humanText = formatAuthStatusFailure({ detail, apiUrl, source, styles });
    emitError(
      {
        status: "failure",
        code: "auth_token_invalid",
        message: `Authentication failed: ${detail}`,
        next_action: authLoginNextAction(),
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
    throw new AuthFormatError(
      `No token provided for non-interactive \`auth login\` (stdin is not a TTY). ` +
        `Prefer \`localpulse auth login --device\` — it pairs through a URL the human approves in their browser and works in any context. ` +
        `If you already have a token, pass it via --token or LP_TOKEN. ` +
        `Credentials path: ${getCredentialsPath()}`,
    );
  }

  stdout.write("Create or copy a token from https://localpulse.nl/dev\n");
  const readline = createInterface({ input: stdin, output: stdout });
  try {
    const token = await readline.question("Paste token: ");
    if (!token.trim()) {
      throw new AuthFormatError("Token is required.");
    }
    return token.trim();
  } finally {
    readline.close();
  }
}
