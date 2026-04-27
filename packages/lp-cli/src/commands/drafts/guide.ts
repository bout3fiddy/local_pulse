import { stdout } from "node:process";

import { CHARTER_MD, CHARTER_SECTIONS, extractCharterSection } from "../../docs/charter-text";
import { hasOption, readStringOption, validateFlags, type parseArgv } from "../../lib/runtime";
import { draftsGuideHelp } from "../../help";

function emitGuideEnvelope(payload: Record<string, unknown>): void {
  stdout.write(
    `${JSON.stringify(
      { status: "success", code: "guide_emitted", format: "markdown", ...payload },
      null,
      2,
    )}\n`,
  );
}

export function runDraftsGuide(parsed: ReturnType<typeof parseArgv>): void {
  if (hasOption(parsed, "help")) {
    stdout.write(draftsGuideHelp());
    return;
  }
  validateFlags(parsed, "drafts/guide", "drafts guide");

  const jsonOutput = hasOption(parsed, "json");
  const section = readStringOption(parsed, "section");

  if (!section) {
    if (jsonOutput) {
      const sections = CHARTER_SECTIONS.map(({ id, label }) => ({
        id,
        label,
        body: extractCharterSection(id) ?? "",
      }));
      emitGuideEnvelope({ sections });
      return;
    }
    stdout.write(CHARTER_MD);
    if (!CHARTER_MD.endsWith("\n")) stdout.write("\n");
    return;
  }

  const extracted = extractCharterSection(section);
  if (!extracted) {
    const available = CHARTER_SECTIONS.map((s) => s.id).join(", ");
    throw new Error(
      `Unknown guide section: \`${section}\`. Available: ${available}. Run \`localpulse drafts guide\` for the full charter.`,
    );
  }
  if (jsonOutput) {
    // `extracted` is non-null, so the heading matched a CHARTER_SECTIONS entry
    // under the same `name.trim().toLowerCase()` normalization both sides use.
    const normalized = section.trim().toLowerCase();
    const meta = CHARTER_SECTIONS.find((s) => s.id === normalized)!;
    emitGuideEnvelope({ section: { id: meta.id, label: meta.label, body: extracted } });
    return;
  }
  stdout.write(extracted);
  if (!extracted.endsWith("\n")) stdout.write("\n");
}
