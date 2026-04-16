export function stripMarkdownForPlainText(text: string): string {
  return text
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/\*([^*]+)\*/g, '$1')
    .replace(/`([^`]+)`/g, '$1');
}

// Preserve emphasis and entity refs so renderInlineMarkdown can still style them.
export function normalizeRichTextParagraph(text: string): string {
  return text
    .replace(/\[([^\]]+)\]\((?!@)[^)]*\)/g, '$1')
    .replace(/`([^`]+)`/g, '$1');
}

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

export function renderInlineMarkdown(text: string): string {
  const entityRefs: string[] = [];
  const processed = text.replace(/\[([^\]]+)\]\(@(\w+)\)/g, (_, name, type) => {
    const idx = entityRefs.length;
    entityRefs.push(
      `<a class="event-page-entity-ref" href="#" role="button" tabindex="0" data-entity-name="${escapeHtml(name)}" data-entity-type="${escapeHtml(type)}">${escapeHtml(name)}</a>`
    );
    return `\x00EREF${idx}\x00`;
  });

  let html = escapeHtml(processed);

  // Strip markdown emphasis — render as plain text
  html = html.replace(/\*\*([^*]+)\*\*/g, '$1');
  html = html.replace(/\*([^*]+)\*/g, '$1');

  html = html.replace(/\x00EREF(\d+)\x00/g, (_, idx) => entityRefs[Number(idx)]);

  return html;
}
