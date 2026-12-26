import type { FailureEnvelope, NextAction } from "../emit/types";

const ASK_HUMAN_REASON_PROSE: Record<string, string> = {
  id_unknown: "Resource ID not found. Verify with `localpulse events list --json`.",
  city_unknown: "City not found. Run `localpulse cities` to see available cities.",
  network: "Network unreachable. Check your connection or LP_API_URL.",
  usage: "Usage error. Run `localpulse --help` or `localpulse <cmd> --help`.",
  unexpected_status: "Request rejected by the backend; see `message`.",
};

export function formatNextActionProse(envelope: FailureEnvelope): string {
  return `Error: ${envelope.message}\n  -> ${describeAction(envelope.next_action)}\n`;
}

function describeAction(na: NextAction): string {
  switch (na.action) {
    case "fix_input": {
      const field = typeof na.target_field === "string" ? na.target_field : "input";
      return `Fix parameter \`${field}\` and rerun.`;
    }
    case "retry": {
      const secs = typeof na.retry_after_seconds === "number" ? na.retry_after_seconds : null;
      return secs !== null
        ? `Transient failure — wait ${secs}s and retry.`
        : `Transient failure — retry after a short delay.`;
    }
    case "ask_human": {
      const reason = typeof na.reason === "string" ? na.reason : "unknown";
      return ASK_HUMAN_REASON_PROSE[reason] ?? `Check input: ${reason}.`;
    }
    default: {
      const _exhaustive: never = na.action;
      void _exhaustive;
      return "See `next_action` for details.";
    }
  }
}
