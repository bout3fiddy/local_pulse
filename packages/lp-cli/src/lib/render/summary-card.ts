import type { DraftSummaryCard } from "../audit/summary-card";

const SUGGESTIONS_FOOTER =
  "Each finding's `inline_rule` carries the violated rule; the full charter prose lives on the `/dev` devdocs page.";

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
    lines.push(SUGGESTIONS_FOOTER);
  }
  if (options.closer) {
    lines.push(options.closer);
  }
  lines.push("");
  return lines.join("\n");
}
