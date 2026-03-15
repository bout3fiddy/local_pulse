const TAG_COLORS = ['#3A5A6B', '#B2491F', '#7A4F9A', '#2D5A3D', '#8A6E2F', '#4A6B5A'];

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
  let tagIdx = 0;
  let emIdx = 0;

  const entityRefs: string[] = [];
  const processed = text.replace(/\[([^\]]+)\]\(@(\w+)\)/g, (_, name, type) => {
    const idx = entityRefs.length;
    entityRefs.push(
      `<a class="event-page-entity-ref" href="#" role="button" tabindex="0" data-entity-name="${escapeHtml(name)}" data-entity-type="${escapeHtml(type)}">${escapeHtml(name)}</a>`
    );
    return `\x00EREF${idx}\x00`;
  });

  let html = escapeHtml(processed);

  html = html.replace(/\*\*([^*]+)\*\*/g, (_, content) => {
    const color = TAG_COLORS[tagIdx % TAG_COLORS.length];
    tagIdx++;
    return `<span class="event-page-inline-tag" style="color:${color}">${content}</span>`;
  });

  html = html.replace(/\*([^*]+)\*/g, (_, content) => {
    const color = TAG_COLORS[emIdx % TAG_COLORS.length];
    emIdx++;
    return `<span class="event-page-inline-em" style="color:${color}">${content}</span>`;
  });

  html = html.replace(/\x00EREF(\d+)\x00/g, (_, idx) => entityRefs[Number(idx)]);

  return html;
}
