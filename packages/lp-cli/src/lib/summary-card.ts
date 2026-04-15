import { auditEventDraftData } from "./event-draft-audit";
import type { AuditFinding } from "./event-draft-audit";
import type { EventDraftData } from "./event-draft-data";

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

export type SummaryCardOptions = {
  withSuggestions?: boolean;
  suggestionLimit?: number;
};

export function buildSummaryCard(
  data: EventDraftData,
  options: SummaryCardOptions = {},
): DraftSummaryCard {
  const { withSuggestions = true, suggestionLimit = 3 } = options;
  const paragraphs = data.description_paragraphs ?? [];
  const entities = data.entities ?? [];
  const embeds = data.embed_urls ?? [];

  const sentences = paragraphs.map(countSentences);
  const words = paragraphs.map(countWords);
  const chars = paragraphs.map((paragraph) => paragraph.trim().length);
  const withLinks = entities.filter((e) => (e.links?.length ?? 0) > 0).length;
  const suggestions = withSuggestions
    ? auditEventDraftData(data).findings.slice(0, suggestionLimit)
    : [];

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
    top_suggestions: suggestions,
  };
}

export type FormatSummaryCardOptions = {
  closer?: string;
};

export function formatSummaryCard(
  card: DraftSummaryCard,
  options: FormatSummaryCardOptions = {},
): string {
  const lines: string[] = ["", "Summary:"];
  lines.push(
    `  Paragraphs: ${card.paragraphs.count}` +
      (card.paragraphs.count > 0
        ? ` (max ${card.paragraphs.max_sentences} sentences / ${card.paragraphs.max_words} words / ${card.paragraphs.max_chars} chars)`
        : ""),
  );
  lines.push(
    `  Entities:   ${card.entities.count} (${card.entities.with_links}/${card.entities.count} have links)`,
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

function countSentences(paragraph: string): number {
  const matches = paragraph.match(/[.!?]+/g);
  return matches ? matches.length : 0;
}

function countWords(paragraph: string): number {
  const tokens = paragraph.trim().split(/\s+/).filter(Boolean);
  return tokens.length;
}
