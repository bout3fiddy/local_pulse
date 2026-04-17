import {
  auditEventDraftData,
  countTerminalPunctuation,
  wordCount,
} from "./event-draft-audit";
import type { AuditFinding } from "./event-draft-audit";
import type { EventDraftData } from "@localpulse/api-contracts";

const TOP_SUGGESTIONS_LIMIT = 3;

export type DraftSummaryCard = {
  paragraphs: {
    count: number;
    max_sentences: number;
    max_words: number;
    max_chars: number;
  };
  entities: {
    count: number;
    with_links: number;
  };
  embeds: number;
  top_suggestions: AuditFinding[];
};

/**
 * Build a summary card for a draft. If `findings` is supplied, we reuse it
 * instead of re-running the audit — callers that already audited (create,
 * lint) should pass it. `publish.ts` passes `[]` to suppress post-publish
 * suggestions since the event is already live.
 */
export function buildSummaryCard(
  data: EventDraftData,
  findings?: AuditFinding[],
): DraftSummaryCard {
  const paragraphs = data.description_paragraphs ?? [];
  const entities = data.entities ?? [];
  const embeds = data.embed_urls ?? [];

  const sentences = paragraphs.map(countTerminalPunctuation);
  const words = paragraphs.map(wordCount);
  const chars = paragraphs.map((paragraph) => paragraph.trim().length);
  const withLinks = entities.filter((e) => (e.links?.length ?? 0) > 0).length;
  const resolvedFindings = findings ?? auditEventDraftData(data).findings;

  return {
    paragraphs: {
      count: paragraphs.length,
      max_sentences: sentences.length ? Math.max(...sentences) : 0,
      max_words: words.length ? Math.max(...words) : 0,
      max_chars: chars.length ? Math.max(...chars) : 0,
    },
    entities: {
      count: entities.length,
      with_links: withLinks,
    },
    embeds: embeds.length,
    top_suggestions: resolvedFindings.slice(0, TOP_SUGGESTIONS_LIMIT),
  };
}

export function formatSummaryCard(
  card: DraftSummaryCard,
  options: { closer?: string } = {},
): string {
  const lines: string[] = ["", "Summary:"];
  lines.push(
    `  Paragraphs: ${card.paragraphs.count}` +
      (card.paragraphs.count > 0
        ? ` (max ${card.paragraphs.max_sentences} sentences / ${card.paragraphs.max_words} words / ${card.paragraphs.max_chars} chars)`
        : ""),
  );
  lines.push(
    `  Entities:   ${card.entities.count}` +
      (card.entities.count > 0
        ? ` (${card.entities.with_links}/${card.entities.count} have links)`
        : ""),
  );
  lines.push(`  Embeds:     ${card.embeds}`);
  if (card.top_suggestions.length > 0) {
    lines.push("Top suggestions:");
    for (const f of card.top_suggestions) {
      lines.push(`  • ${f.field}: ${f.action}`);
    }
    lines.push("Run `localpulse drafts guide` for the full charter.");
  }
  if (options.closer) {
    lines.push(options.closer);
  }
  lines.push("");
  return lines.join("\n");
}
