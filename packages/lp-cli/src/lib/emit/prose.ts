// Human-mode prose rendering for failure envelopes. The CLI's
// stdout/JSON contract carries `next_action` as structured data; this
// module is the only place that converts that structure into a one-line
// English message for stderr.

import type { FailureEnvelope, NextAction } from "./types";

const ASK_HUMAN_REASON_PROSE: Record<string, string> = {
  id_unknown: "Resource ID not found. Ask the human to verify.",
  network: "Network unreachable. Ask the human about api_url / VPN.",
  pairing_limit:
    "Device pairing rejected. Ask the human to revoke an unused CLI token at https://localpulse.nl/dev.",
  usage: "Usage error. Run `localpulse --help` or `localpulse <cmd> --help`.",
  unexpected_status: "Request rejected by the backend; see `message`.",
};

/** Shared `next_action` for every code whose remedy is "pair via device flow". */
export function authLoginNextAction(): NextAction {
  return {
    action: "fix_auth",
    command: "auth login --device",
  };
}

/**
 * Render the one-line human-mode message for a failure envelope. Called
 * by `emitError` when no `humanText` override is passed. An unknown
 * `action` falls back to a generic pointer so a new variant never
 * silently prints a bare `message` with no repair hint.
 */
export function renderNextActionProse(envelope: FailureEnvelope): string {
  const na = envelope.next_action;
  return `Error: ${envelope.message}\n  -> ${describeAction(na)}\n`;
}

function describeAction(na: NextAction): string {
  switch (na.action) {
    case "skip": {
      const url = typeof na.existing_url === "string" ? na.existing_url : null;
      const reason = typeof na.reason === "string" ? na.reason : "skip";
      if (reason === "duplicate") {
        return url
          ? `Duplicate event — already at ${url}. Do not retry.`
          : `Duplicate event — already published. Do not retry.`;
      }
      return `Skip: ${reason}.`;
    }
    case "fix_input": {
      const field = typeof na.target_field === "string" ? na.target_field : "input";
      const section = typeof na.charter_section === "string" ? na.charter_section : null;
      return section
        ? `Fix field \`${field}\`. See \`localpulse drafts guide --section ${section}\`.`
        : `Fix field \`${field}\` and rerun.`;
    }
    case "fix_poster": {
      const reason = typeof na.reason === "string" ? na.reason : "invalid";
      return `Replace the poster image (${reason}) and rerun.`;
    }
    case "fix_audit": {
      return `Audit blocked. Fix the reported findings and rerun \`localpulse drafts lint\` before retrying publish.`;
    }
    case "fix_auth": {
      const cmd = typeof na.command === "string" ? na.command : "auth login --device";
      return `Authenticate first: run \`localpulse ${cmd}\`.`;
    }
    case "pair_device": {
      const url = typeof na.verification_uri_complete === "string" ? na.verification_uri_complete : "";
      return url
        ? `Share this URL with the human for approval, then rerun: ${url}`
        : `Share the device-code URL with the human for approval, then rerun.`;
    }
    case "retry": {
      const secs = typeof na.retry_after_seconds === "number" ? na.retry_after_seconds : null;
      return secs !== null
        ? `Transient failure — wait ${secs}s and retry once.`
        : `Transient failure — retry once after a short delay.`;
    }
    case "ask_human": {
      const reason = typeof na.reason === "string" ? na.reason : "unknown";
      return ASK_HUMAN_REASON_PROSE[reason] ?? `Ask the human: ${reason}.`;
    }
    case "fix_file": {
      const path = typeof na.path === "string" ? na.path : "file";
      const reason = typeof na.reason === "string" ? na.reason : "read_error";
      return `Cannot read ${path} (${reason}). Fix the file and rerun.`;
    }
    default: {
      // Exhaustiveness check: TypeScript flags any new NextActionType
      // that isn't handled above.
      const _exhaustive: never = na.action;
      void _exhaustive;
      return `See \`next_action\` for the next step.`;
    }
  }
}
