export function stripMarkdownForPlainText(text: string): string {
  return text
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/\*([^*]+)\*/g, '$1')
    .replace(/`([^`]+)`/g, '$1');
}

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
  const entityNames: string[] = [];
  const processed = text.replace(/\[([^\]]+)\]\(@(\w+)\)/g, (_, name: string) => {
    const idx = entityNames.length;
    entityNames.push(escapeHtml(name));
    return `\x00EREF${idx}\x00`;
  });

  let html = escapeHtml(processed);

  // Strip markdown emphasis — render as plain text
  html = html.replace(/\*\*([^*]+)\*\*/g, '$1');
  html = html.replace(/\*([^*]+)\*/g, '$1');

  html = html.replace(/\x00EREF(\d+)\x00/g, (_, idx) => entityNames[Number(idx)] ?? '');

  return html;
}
