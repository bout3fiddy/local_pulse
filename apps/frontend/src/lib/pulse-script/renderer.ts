import type { Tokens, Renderer } from 'marked';
import {
  escapeHtml,
  highlightNumbers,
  isCTA,
  isTagKey,
  KEY_VALUE_PATTERN,
  sanitizeUrl,
  EXTERNAL_LINK_REL,
} from './utils';
import {
  detectEmbed,
  normalizeSoundCloudUrl,
  normalizeSpotifyUrl,
  renderSoundCloudEmbed,
  renderSpotifyEmbed,
  renderYouTubeEmbed,
  EMBED_PATTERNS,
  SOCIAL_PATTERNS,
  SOCIAL_ICONS,
} from './embeds';
import { renderTags, renderInlineVenueCard, type VenueInlineOverride } from './entities';
import { formatPricingPayloadJson } from '../../utils/pricing';

type InlineParser = (tokens: Tokens.Generic[]) => string;
type BlockParser = (tokens: Tokens.Generic[]) => string;
type InlineRendererThis = { parser: { parseInline: InlineParser } };
type BlockRendererThis = { parser: { parse: BlockParser } };

interface KeyValueItemMatch {
  key: string;
  keyLower: string;
  value: string;
}

interface TagEntry {
  value: string;
  category: string;
}

const BARE_URL_PATTERN = /^https?:\/\/[^\s]+$/;
const WEBSITE_LINK_PATTERN = /^(official\s*site|website|site|homepage|home\s*page|official)$/i;

function formatJsonPrice(value: string): string | null {
  return formatPricingPayloadJson(value);
}

export interface RenderOptions {
  /**
   * Compact mode for featured cards:
   * - Only renders the first Spotify embed
   * - Uses native compact player (152px) with prev/next track controls
   */
  compact?: boolean;
  venueOverride?: VenueInlineOverride;
}

export interface RenderContext {
  options: RenderOptions;
  /** Track whether a Spotify embed has been rendered (for compact mode) */
  spotifyRendered: boolean;
  /** Track Spotify URLs rendered in the current document to avoid duplicates */
  spotifyUrlsRendered: Set<string>;
}

export function createRenderContext(options: RenderOptions = {}): RenderContext {
  return {
    options,
    spotifyRendered: false,
    spotifyUrlsRendered: new Set<string>(),
  };
}

function renderSpotifyEmbedIfAllowed(url: string, ctx: RenderContext): string {
  const normalized = normalizeSpotifyUrl(url) ?? url;
  if (ctx.spotifyUrlsRendered.has(normalized)) {
    return '';
  }
  if (ctx.options.compact && ctx.spotifyRendered) {
    return '';
  }
  ctx.spotifyUrlsRendered.add(normalized);
  ctx.spotifyRendered = true;
  return renderSpotifyEmbed(url, { compact: ctx.options.compact });
}

function renderMarqueeLink(url: string): string {
  return `<div class="url-marquee"><a href="${escapeHtml(sanitizeUrl(url))}" target="_blank" rel="${EXTERNAL_LINK_REL}">${escapeHtml(url)}</a></div>`;
}

function renderBareUrlParagraph(url: string, ctx: RenderContext): string {
  const embed = detectEmbed(url);
  if (embed) {
    if (embed.type === 'spotify') {
      return renderSpotifyEmbedIfAllowed(url, ctx);
    }
    if (embed.type === 'soundcloud') {
      return renderSoundCloudEmbed(url);
    }
    if (embed.type === 'youtube') {
      return renderYouTubeEmbed(url);
    }
  }
  return renderMarqueeLink(url);
}

function isSocialLinksOnly(content: string): boolean {
  if (!content.includes('expanded-social-icon-link')) return false;
  return !content
    .replace(/<a[^>]*class="[^"]*expanded-social-icon-link[^"]*"[^>]*>.*?<\/a>/g, '')
    .trim();
}

function renderSocialIconLink(href: string, label: string, icon: string): string {
  return `<a href="${escapeHtml(sanitizeUrl(href))}" target="_blank" rel="${EXTERNAL_LINK_REL}" class="expanded-social-icon-link" title="${escapeHtml(label)}"><img src="${icon}" alt="${escapeHtml(label)}" class="social-icon" /></a>`;
}

function findSocialIcon(href: string, linkText: string): { label: string; icon: string } | null {
  const embed = detectEmbed(href);
  if (embed && SOCIAL_ICONS[embed.type]) {
    return { label: embed.type, icon: SOCIAL_ICONS[embed.type] };
  }

  for (const [platform, pattern] of Object.entries(SOCIAL_PATTERNS)) {
    if (pattern.test(href) && SOCIAL_ICONS[platform]) {
      return { label: platform, icon: SOCIAL_ICONS[platform] };
    }
  }

  if (WEBSITE_LINK_PATTERN.test(linkText.trim()) && SOCIAL_ICONS.website) {
    return { label: 'website', icon: SOCIAL_ICONS.website };
  }

  return null;
}

function getKeyValueItemMatch(item: Tokens.ListItem): KeyValueItemMatch | null {
  const text = (item.text || '').trim();
  const match = text.match(KEY_VALUE_PATTERN);
  if (!match) {
    return null;
  }

  const [, key, value] = match;
  return {
    key,
    keyLower: key.toLowerCase().trim(),
    value,
  };
}

function isEntityMetadataList(keys: string[]): boolean {
  return keys.includes('origin') && (keys.includes('type') || keys.includes('genre'));
}

function getEntityOrigin(matches: KeyValueItemMatch[]): string {
  let origin = '';
  matches.forEach((match) => {
    if (match.keyLower === 'origin') {
      origin = match.value;
    }
  });
  return origin;
}

function collectTagEntries(matches: KeyValueItemMatch[]): { tags: TagEntry[]; eventType: string } {
  const tags: TagEntry[] = [];
  let eventType = '';

  matches.forEach((match) => {
    if (match.keyLower === 'type') {
      eventType = match.value.trim();
      return;
    }

    const values = match.value
      .split(',')
      .map((value) => value.trim())
      .filter(Boolean);
    values.forEach((value) => {
      tags.push({ value, category: match.keyLower });
    });
  });

  return { tags, eventType };
}

function interleaveTagEntries(tags: TagEntry[]): TagEntry[] {
  const genreTags = tags.filter((tag) => tag.category === 'genre');
  const vibeTags = tags.filter((tag) => tag.category === 'vibe');
  const otherTags = tags.filter(
    (tag) => tag.category !== 'genre' && tag.category !== 'vibe'
  );

  const interleavedTags: TagEntry[] = [];
  const maxLen = Math.max(genreTags.length, vibeTags.length);
  for (let i = 0; i < maxLen; i += 1) {
    if (i < genreTags.length) interleavedTags.push(genreTags[i]);
    if (i < vibeTags.length) interleavedTags.push(vibeTags[i]);
  }
  interleavedTags.push(...otherTags);
  return interleavedTags;
}

function renderTagListHtml(tags: TagEntry[]): string {
  return tags
    .map((tag) => {
      const categoryClass = `expanded-tag--${tag.category}`;
      return `<span class="expanded-tag ${categoryClass}">${escapeHtml(tag.value.toUpperCase())}</span>`;
    })
    .join('');
}

function renderTagOnlyList(matches: KeyValueItemMatch[]): string {
  const { tags, eventType } = collectTagEntries(matches);
  const tagsHtml = renderTagListHtml(interleaveTagEntries(tags));

  let html = '';
  if (eventType) {
    html += `<div class="expanded-event-type-data" data-event-type="${escapeHtml(eventType)}" style="display:none;"></div>`;
  }
  if (tagsHtml) {
    html += `<div class="expanded-tags-list">${tagsHtml}</div>`;
  }
  return html;
}

function renderVenueInfoRow(
  item: Tokens.ListItem,
  value: string,
  parseInline: InlineParser,
  ctx: RenderContext
): string {
  const venueMatch = value.match(/\[([^\]]+)\]\(@venue\)(?:,\s*(.+))?/);
  if (venueMatch) {
    const venueName = venueMatch[1];
    const address = venueMatch[2] ? venueMatch[2].trim() : null;
    return renderInlineVenueCard(venueName, address, ctx.options.venueOverride);
  }

  return `
    <div class="expanded-info-row" data-field="venue">
      <span class="expanded-info-label">VENUE</span>
      <span class="expanded-info-value">${item.tokens ? parseInline(item.tokens) : escapeHtml(value)}</span>
    </div>
  `.trim();
}

function renderDefaultInfoRow(
  item: Tokens.ListItem,
  match: KeyValueItemMatch,
  parseInline: InlineParser
): string {
  const isPriceField = ['price', 'pricing', 'cost'].includes(match.keyLower);
  const formattedPrice = isPriceField ? formatJsonPrice(match.value) : null;
  const shouldHighlightNumbers = ['time', 'price', 'date'].includes(match.keyLower);
  const processedValue = formattedPrice
    ? highlightNumbers(formattedPrice)
    : shouldHighlightNumbers
      ? highlightNumbers(match.value)
      : item.tokens
        ? parseInline(item.tokens)
        : escapeHtml(match.value);

  return `
    <div class="expanded-info-row" data-field="${escapeHtml(match.keyLower)}">
      <span class="expanded-info-label">${escapeHtml(match.key.toUpperCase())}</span>
      <span class="expanded-info-value">${processedValue}</span>
    </div>
  `.trim();
}

function renderInfoTableRow(
  item: Tokens.ListItem,
  parseInline: InlineParser,
  ctx: RenderContext
): string | null {
  const match = getKeyValueItemMatch(item);
  if (!match) {
    const processed = item.tokens
      ? parseInline(item.tokens)
      : escapeHtml((item.text || '').trim());
    return `<div class="expanded-info-value">${processed}</div>`;
  }

  if (isTagKey(match.keyLower)) {
    return `
      <div class="expanded-info-row" data-field="${escapeHtml(match.keyLower)}">
        <span class="expanded-info-label">${escapeHtml(match.key.toUpperCase())}</span>
        <span class="expanded-info-value">${renderTags(match.value, match.keyLower)}</span>
      </div>
    `.trim();
  }

  if (match.keyLower.replace(/\s+/g, '').includes('ticket')) {
    return null;
  }

  if (match.keyLower === 'venue') {
    return renderVenueInfoRow(item, match.value, parseInline, ctx);
  }

  return renderDefaultInfoRow(item, match, parseInline);
}

function renderKeyValueList(
  items: Tokens.ListItem[],
  parseInline: InlineParser,
  ctx: RenderContext
): string | null {
  const matches = items
    .map((item) => getKeyValueItemMatch(item))
    .filter((match): match is KeyValueItemMatch => match !== null);
  if (matches.length === 0) {
    return null;
  }

  const keys = matches.map((match) => match.keyLower);
  if (isEntityMetadataList(keys)) {
    const origin = getEntityOrigin(matches);
    if (origin) {
      return `<div class="expanded-entity-origin-data" data-origin="${escapeHtml(origin)}" style="display:none;"></div>`;
    }
    return '';
  }

  if (keys.every((key) => isTagKey(key))) {
    return renderTagOnlyList(matches);
  }

  let html = '<div class="expanded-info-table">';
  items.forEach((item) => {
    const row = renderInfoTableRow(item, parseInline, ctx);
    if (row) {
      html += row;
    }
  });
  html += '</div>';
  return html;
}

function isLineupList(ordered: boolean, items: Tokens.ListItem[]): boolean {
  if (!ordered) return false;
  return items.every(item => {
    const text = (item.text || '').trim();
    return text.length < 100 && !KEY_VALUE_PATTERN.test(text);
  });
}

function renderLineupList(items: Tokens.ListItem[], parseInline: InlineParser): string {
  const lineupNames = items.map(item => {
    return item.tokens ? parseInline(item.tokens) : escapeHtml(item.text || '');
  });
  const lineupText = lineupNames.join(', ');
  return `<div class="expanded-event-description expanded-lineup-paragraph">${lineupText}</div>`;
}

function renderStandardList(ordered: boolean, items: Tokens.ListItem[], parseInline: InlineParser): string {
  const tag = ordered ? 'ol' : 'ul';
  const itemsHtml = items.map(item =>
    `<li>${item.tokens ? parseInline(item.tokens) : escapeHtml(item.text || '')}</li>`
  ).join('');
  return `<${tag}>${itemsHtml}</${tag}>`;
}

function renderHeading(token: Tokens.Heading, parseInline: InlineParser): string {
  const content = parseInline(token.tokens);

  if (token.depth === 1) {
    return `<h2 class="expanded-event-title">${content}</h2>`;
  }

  if (token.depth === 2) {
    return `<span class="expanded-section-header">[ ${content.toUpperCase()} ]</span>`;
  }

  if (token.depth === 3) {
    return `<div class="expanded-event-subtitle">${content}</div>`;
  }

  return `<h${token.depth}>${content}</h${token.depth}>`;
}

function renderParagraph(token: Tokens.Paragraph, parseInline: InlineParser, ctx: RenderContext): string {
  const trimmed = token.text.trim();

  if (BARE_URL_PATTERN.test(trimmed)) {
    return renderBareUrlParagraph(trimmed, ctx);
  }

  const content = parseInline(token.tokens);

  // Check if paragraph contains only social icon links (for inline display)
  if (isSocialLinksOnly(content)) {
    return content; // Return social links without wrapper div
  }

  const longClass = token.text.length > 200 ? ' expanded-event-description--long' : '';
  return `<div class="expanded-event-description${longClass}">${content}</div>`;
}

function renderList(token: Tokens.List, parseInline: InlineParser, ctx: RenderContext): string {
  const { ordered, items } = token;
  const keyValueHtml = renderKeyValueList(items, parseInline, ctx);
  if (keyValueHtml !== null) {
    return keyValueHtml;
  }

  if (isLineupList(ordered, items)) {
    return renderLineupList(items, parseInline);
  }

  return renderStandardList(ordered, items, parseInline);
}

function renderEntityReferenceLink(token: Tokens.Link, text: string): string {
  const entityType = token.href.substring(1);
  const anchorId = token.text.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
  return `<a href="#entity-${escapeHtml(anchorId)}" class="entity-ref" data-entity-type="${escapeHtml(entityType)}" data-entity-name="${escapeHtml(token.text)}">${text}</a>`;
}

function renderEmbeddedLink(href: string, linkText: string, ctx: RenderContext): string | null {
  const normalizedLinkText = linkText.toLowerCase();
  if (href.match(EMBED_PATTERNS.spotify) && normalizedLinkText === 'spotify') {
    return renderSpotifyEmbedIfAllowed(href, ctx);
  }

  const hasSoundCloudMatch =
    href.match(EMBED_PATTERNS.soundcloud) || href.match(EMBED_PATTERNS.soundcloudEmbed);
  if (hasSoundCloudMatch && normalizedLinkText === 'soundcloud') {
    const normalized = normalizeSoundCloudUrl(href) ?? href;
    return renderSoundCloudEmbed(normalized);
  }

  return null;
}

function renderCtaOrDefaultLink(token: Tokens.Link, text: string): string {
  const titleAttr = token.title ? ` title="${escapeHtml(token.title)}"` : '';
  if (isCTA(token.text)) {
    return `<a href="${escapeHtml(sanitizeUrl(token.href))}" target="_blank" rel="${EXTERNAL_LINK_REL}" class="expanded-btn expanded-btn--primary">🎟 ${text}</a>`;
  }
  return `<a href="${escapeHtml(sanitizeUrl(token.href))}" target="_blank" rel="${EXTERNAL_LINK_REL}" class="expanded-btn"${titleAttr}>${text}</a>`;
}

function renderLink(token: Tokens.Link, parseInline: InlineParser, ctx: RenderContext): string {
  const { href } = token;
  const text = token.tokens ? parseInline(token.tokens) : escapeHtml(token.text);

  if (href.startsWith('@')) {
    return renderEntityReferenceLink(token, text);
  }

  const embeddedLink = renderEmbeddedLink(href, token.text, ctx);
  if (embeddedLink !== null) {
    return embeddedLink;
  }

  const socialIcon = findSocialIcon(href, token.text);
  if (socialIcon) {
    return renderSocialIconLink(href, socialIcon.label, socialIcon.icon);
  }

  return renderCtaOrDefaultLink(token, text);
}

function getInlineParserFromRendererContext(rendererContext: InlineRendererThis): InlineParser {
  return rendererContext.parser.parseInline.bind(rendererContext.parser);
}

function getBlockParserFromRendererContext(rendererContext: BlockRendererThis): BlockParser {
  return rendererContext.parser.parse.bind(rendererContext.parser);
}

function withInlineParser<TToken>(
  renderToken: (token: TToken, parseInline: InlineParser) => string
): (this: InlineRendererThis, token: TToken) => string {
  return function inlineRenderer(this: InlineRendererThis, token: TToken): string {
    return renderToken(token, getInlineParserFromRendererContext(this));
  };
}

function withInlineParserAndContext<TToken>(
  renderToken: (token: TToken, parseInline: InlineParser, ctx: RenderContext) => string,
  ctx: RenderContext
): (this: InlineRendererThis, token: TToken) => string {
  return function inlineContextRenderer(this: InlineRendererThis, token: TToken): string {
    return renderToken(token, getInlineParserFromRendererContext(this), ctx);
  };
}

function withBlockParser<TToken>(
  renderToken: (token: TToken, parseBlock: BlockParser) => string
): (this: BlockRendererThis, token: TToken) => string {
  return function blockRenderer(this: BlockRendererThis, token: TToken): string {
    return renderToken(token, getBlockParserFromRendererContext(this));
  };
}

function renderListItem(token: Tokens.ListItem, parseInline: InlineParser): string {
  const content = token.tokens ? parseInline(token.tokens) : escapeHtml(token.text);
  return `<li>${content}</li>`;
}

function renderBlockquote(token: Tokens.Blockquote, parseBlock: BlockParser): string {
  const content = token.tokens ? parseBlock(token.tokens) : token.text;
  return `<blockquote class="expanded-event-description expanded-event-description--quote">${content}</blockquote>`;
}

function renderStrong(token: Tokens.Strong, parseInline: InlineParser): string {
  const content = token.tokens ? parseInline(token.tokens) : escapeHtml(token.text);
  return `<span class="pulse-inline-tag">${content}</span>`;
}

function renderEmphasis(token: Tokens.Em, parseInline: InlineParser): string {
  const content = token.tokens ? parseInline(token.tokens) : escapeHtml(token.text);
  return `<span class="pulse-inline-italic">${content}</span>`;
}

function renderCodespan({ text }: Tokens.Codespan): string {
  return `<code>${escapeHtml(text)}</code>`;
}

function renderCodeBlock({ text }: Tokens.Code): string {
  return `<pre class="expanded-code-block"><code>${escapeHtml(text)}</code></pre>`;
}

function renderHorizontalRule(): string {
  return '<hr class="expanded-divider">';
}

function renderImage(token: Tokens.Image): string {
  const titleAttr = token.title ? ` title="${escapeHtml(token.title)}"` : '';
  return `<img src="${escapeHtml(token.href)}" alt="${escapeHtml(token.text)}"${titleAttr} class="expanded-image" loading="lazy">`;
}

export function createRenderer(context?: RenderContext): Partial<Renderer> {
  const ctx = context ?? createRenderContext();
  return {
    heading: withInlineParser(renderHeading),
    paragraph: withInlineParserAndContext(renderParagraph, ctx),
    list: withInlineParserAndContext(renderList, ctx),
    listitem: withInlineParser(renderListItem),
    link: withInlineParserAndContext(renderLink, ctx),
    blockquote: withBlockParser(renderBlockquote),
    strong: withInlineParser(renderStrong),
    em: withInlineParser(renderEmphasis),
    codespan: renderCodespan,
    code: renderCodeBlock,
    hr: renderHorizontalRule,
    image: renderImage,
  };
}
