import type { Tokens, Renderer } from 'marked';
import { escapeHtml, highlightNumbers, isCTA, isTagKey, KEY_VALUE_PATTERN, sanitizeUrl, EXTERNAL_LINK_REL } from './utils';
import { detectEmbed, normalizeSpotifyUrl, renderSpotifyEmbed, renderYouTubeEmbed, EMBED_PATTERNS, SOCIAL_PATTERNS, SOCIAL_ICONS } from './embeds';
import { renderTags, renderInlineVenueCard } from './entities';

type PricingPayload = {
  free?: boolean;
  amount?: number | string;
  min?: number | string;
  max?: number | string;
  currency?: string;
  details?: string;
};

const CURRENCY_SYMBOLS: Record<string, string> = {
  EUR: '€',
  USD: '$',
  GBP: '£',
};
const DEFAULT_CURRENCY_SYMBOL = '$';

function coerceNumber(value: unknown): number | null {
  if (typeof value === 'number' && !Number.isNaN(value)) return value;
  if (typeof value === 'string') {
    const parsed = Number(value);
    return Number.isNaN(parsed) ? null : parsed;
  }
  return null;
}

function formatJsonPrice(value: string): string | null {
  const trimmed = value.trim();
  if (!trimmed.startsWith('{') || !trimmed.endsWith('}')) return null;

  let parsed: PricingPayload | null = null;
  try {
    const raw = JSON.parse(trimmed);
    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
      return null;
    }
    parsed = raw as PricingPayload;
  } catch {
    return null;
  }

  const currencyCode =
    typeof parsed.currency === 'string' ? parsed.currency.toUpperCase() : '';
  const currencyPrefix = currencyCode
    ? CURRENCY_SYMBOLS[currencyCode] || `${currencyCode} `
    : DEFAULT_CURRENCY_SYMBOL;

  const amount = coerceNumber(parsed.amount);
  const min = coerceNumber(parsed.min);
  const max = coerceNumber(parsed.max);
  const details = typeof parsed.details === 'string' ? parsed.details.trim() : '';

  if (parsed.free === true) return 'FREE';
  if (amount !== null && amount > 0) return `${currencyPrefix}${amount}`;
  if (min !== null && max !== null && (min > 0 || max > 0)) {
    return `${currencyPrefix}${min} - ${currencyPrefix}${max}`;
  }
  if (min !== null && (max === null || max === min) && min > 0) {
    return `${currencyPrefix}${min}`;
  }
  if (details) return details;
  if (amount !== null) return `${currencyPrefix}${amount}`;
  if (min !== null && max !== null) return `${currencyPrefix}${min} - ${currencyPrefix}${max}`;
  if (min !== null) return `${currencyPrefix}${min}`;
  return null;
}

export interface RenderOptions {
  /**
   * Compact mode for featured cards:
   * - Only renders the first Spotify embed
   * - Uses native compact player (152px) with prev/next track controls
   */
  compact?: boolean;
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

export function createRenderer(context?: RenderContext): Partial<Renderer> {
  const ctx = context ?? createRenderContext();
  return {
    heading(this: { parser: { parseInline: (tokens: Tokens.Generic[]) => string } }, token: Tokens.Heading): string {
      const content = this.parser.parseInline(token.tokens);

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
    },

    paragraph(this: { parser: { parseInline: (tokens: Tokens.Generic[]) => string } }, token: Tokens.Paragraph): string {
      const trimmed = token.text.trim();

      const bareUrlPattern = /^https?:\/\/[^\s]+$/;
      if (bareUrlPattern.test(trimmed)) {
        const embed = detectEmbed(trimmed);
        if (embed) {
          if (embed.type === 'spotify') {
            const normalized = normalizeSpotifyUrl(trimmed) ?? trimmed;
            if (ctx.spotifyUrlsRendered.has(normalized)) {
              return '';
            }
            // In compact mode, only render the first Spotify embed
            if (ctx.options.compact && ctx.spotifyRendered) {
              return ''; // Skip subsequent Spotify embeds
            }
            ctx.spotifyUrlsRendered.add(normalized);
            ctx.spotifyRendered = true;
            return renderSpotifyEmbed(trimmed, { compact: ctx.options.compact });
          }
          if (embed.type === 'youtube') return renderYouTubeEmbed(trimmed);
        }
        return `<div class="url-marquee"><a href="${escapeHtml(sanitizeUrl(trimmed))}" target="_blank" rel="${EXTERNAL_LINK_REL}">${escapeHtml(trimmed)}</a></div>`;
      }

      const content = this.parser.parseInline(token.tokens);

      // Check if paragraph contains only social icon links (for inline display)
      if (content.includes('expanded-social-icon-link') && !content.replace(/<a[^>]*class="[^"]*expanded-social-icon-link[^"]*"[^>]*>.*?<\/a>/g, '').trim()) {
        return content; // Return social links without wrapper div
      }

      const longClass = token.text.length > 200 ? ' expanded-event-description--long' : '';
      return `<div class="expanded-event-description${longClass}">${content}</div>`;
    },

    list(this: { parser: { parseInline: (tokens: Tokens.Generic[]) => string } }, token: Tokens.List): string {
      const { ordered, items } = token;
      const parseInline = this.parser.parseInline.bind(this.parser);

      const hasKeyValue = items.some(item => {
        const text = item.text || '';
        return KEY_VALUE_PATTERN.test(text.trim());
      });

      if (hasKeyValue) {
        const keys = items.map(item => {
          const m = (item.text || '').match(KEY_VALUE_PATTERN);
          return m ? m[1].toLowerCase().trim() : '';
        }).filter(Boolean);

        // Entity metadata requires 'origin' (e.g., "Origin: Amsterdam, Netherlands")
        // Event-level tags (Genre/Vibe/Type) don't have origin, so they render as marquee
        const isEntityMeta = keys.includes('origin') &&
          (keys.includes('type') || keys.includes('genre'));

        if (isEntityMeta) {
          let origin = '';
          items.forEach(item => {
            const text = (item.text || '').trim();
            const match = text.match(KEY_VALUE_PATTERN);
            if (match) {
              const [, key, value] = match;
              if (key.toLowerCase().trim() === 'origin') {
                origin = value;
              }
            }
          });

          if (origin) {
            return `<div class="expanded-entity-origin-data" data-origin="${escapeHtml(origin)}" style="display:none;"></div>`;
          }
          return '';
        }

        const isTagOnlyList = keys.every(k => isTagKey(k));

        if (isTagOnlyList) {
          // Collect all tags from all categories
          const allTags: Array<{ value: string; category: string }> = [];
          let eventType = '';

          items.forEach(item => {
            const text = (item.text || '').trim();
            const match = text.match(KEY_VALUE_PATTERN);
            if (match) {
              const [, key, value] = match;
              const keyLower = key.toLowerCase().trim();

              // Extract event type separately (goes on poster overlay, not in marquee)
              if (keyLower === 'type') {
                eventType = value.trim();
                return;
              }

              const values = value.split(',').map(v => v.trim()).filter(Boolean);
              values.forEach(v => {
                allTags.push({ value: v, category: keyLower });
              });
            }
          });

          // Interleave tags from different categories for visual variety
          const genreTags = allTags.filter(t => t.category === 'genre');
          const vibeTags = allTags.filter(t => t.category === 'vibe');
          const otherTags = allTags.filter(t => t.category !== 'genre' && t.category !== 'vibe');

          const interleavedTags: typeof allTags = [];
          const maxLen = Math.max(genreTags.length, vibeTags.length);
          for (let i = 0; i < maxLen; i++) {
            if (i < genreTags.length) interleavedTags.push(genreTags[i]);
            if (i < vibeTags.length) interleavedTags.push(vibeTags[i]);
          }
          interleavedTags.push(...otherTags);

          // Build marquee with duplicated content for seamless loop
          let tagsHtml = '';
          interleavedTags.forEach(tag => {
            const categoryClass = `expanded-tag--${tag.category}`;
            tagsHtml += `<span class="expanded-tag ${categoryClass}">${escapeHtml(tag.value.toUpperCase())}</span>`;
          });

          let html = '';

          // Output event type as hidden data for poster overlay positioning
          if (eventType) {
            html += `<div class="expanded-event-type-data" data-event-type="${escapeHtml(eventType)}" style="display:none;"></div>`;
          }

          // Always use marquee for genre/vibe tags (both compact and normal mode)
          if (tagsHtml) {
            html += `<div class="expanded-tags-marquee"><div class="expanded-tags-marquee-inner">${tagsHtml}${tagsHtml}</div></div>`;
          }

          return html;
        }

        let html = '<div class="expanded-info-table">';
        items.forEach(item => {
          const text = (item.text || '').trim();
          const match = text.match(KEY_VALUE_PATTERN);

          if (match) {
            const [, key, value] = match;
            const keyLower = key.toLowerCase().trim();

            if (isTagKey(keyLower)) {
              html += `
                <div class="expanded-info-row" data-field="${escapeHtml(keyLower)}">
                  <span class="expanded-info-label">${escapeHtml(key.toUpperCase())}</span>
                  <span class="expanded-info-value">${renderTags(value, keyLower)}</span>
                </div>
              `.trim();
            } else if (keyLower === 'ticketing' || keyLower === 'tickets') {
              const urlValue = value.trim();
              const safeTicketUrl = sanitizeUrl(urlValue);
              html += `
                <div class="expanded-info-row" data-field="${escapeHtml(keyLower)}">
                  <span class="expanded-info-label">${escapeHtml(key.toUpperCase())}</span>
                  <span class="expanded-info-value">
                    <a href="${escapeHtml(safeTicketUrl)}" target="_blank" rel="${EXTERNAL_LINK_REL}" class="expanded-info-link">${escapeHtml(urlValue)}</a>
                  </span>
                </div>
              `.trim();
            } else if (keyLower === 'venue') {
              const venueMatch = value.match(/\[([^\]]+)\]\(@venue\)(?:,\s*(.+))?/);
              if (venueMatch) {
                const venueName = venueMatch[1];
                const address = venueMatch[2] ? venueMatch[2].trim() : null;
                html += renderInlineVenueCard(venueName, address);
              } else {
                html += `
                  <div class="expanded-info-row" data-field="venue">
                    <span class="expanded-info-label">VENUE</span>
                    <span class="expanded-info-value">${item.tokens ? parseInline(item.tokens) : escapeHtml(value)}</span>
                  </div>
                `.trim();
              }
            } else {
              const isPriceField = ['price', 'pricing', 'cost'].includes(keyLower);
              const formattedPrice = isPriceField ? formatJsonPrice(value) : null;
              const shouldHighlightNumbers = ['time', 'price', 'date'].includes(keyLower);
              const processedValue = formattedPrice
                ? highlightNumbers(formattedPrice)
                : shouldHighlightNumbers
                  ? highlightNumbers(value)
                  : (item.tokens ? parseInline(item.tokens) : escapeHtml(value));
              html += `
                <div class="expanded-info-row" data-field="${escapeHtml(keyLower)}">
                  <span class="expanded-info-label">${escapeHtml(key.toUpperCase())}</span>
                  <span class="expanded-info-value">${processedValue}</span>
                </div>
              `.trim();
            }
          } else {
            const processed = item.tokens ? parseInline(item.tokens) : escapeHtml(text);
            html += `<div class="expanded-info-value">${processed}</div>`;
          }
        });
        html += '</div>';
        return html;
      }

      const isLineup = ordered && items.every(item => {
        const text = (item.text || '').trim();
        return text.length < 100 && !KEY_VALUE_PATTERN.test(text);
      });

      if (isLineup) {
        const lineupNames = items.map(item => {
          return item.tokens ? parseInline(item.tokens) : escapeHtml(item.text || '');
        });
        const lineupText = lineupNames.join(', ');
        return `<div class="expanded-event-description expanded-lineup-paragraph">${lineupText}</div>`;
      }

      const tag = ordered ? 'ol' : 'ul';
      const itemsHtml = items.map(item =>
        `<li>${item.tokens ? parseInline(item.tokens) : escapeHtml(item.text || '')}</li>`
      ).join('');
      return `<${tag}>${itemsHtml}</${tag}>`;
    },

    listitem(this: { parser: { parseInline: (tokens: Tokens.Generic[]) => string } }, token: Tokens.ListItem): string {
      const content = token.tokens ? this.parser.parseInline(token.tokens) : escapeHtml(token.text);
      return `<li>${content}</li>`;
    },

    link(this: { parser: { parseInline: (tokens: Tokens.Generic[]) => string } }, token: Tokens.Link): string {
      const { href, title } = token;
      const text = token.tokens ? this.parser.parseInline(token.tokens) : escapeHtml(token.text);

      if (href.startsWith('@')) {
        const entityType = href.substring(1);
        const anchorId = token.text.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
        return `<a href="#entity-${escapeHtml(anchorId)}" class="entity-ref" data-entity-type="${escapeHtml(entityType)}" data-entity-name="${escapeHtml(token.text)}">${text}</a>`;
      }

      const spotifyMatch = href.match(EMBED_PATTERNS.spotify);
      if (spotifyMatch && token.text.toLowerCase() === 'spotify') {
        const normalized = normalizeSpotifyUrl(href) ?? href;
        if (ctx.spotifyUrlsRendered.has(normalized)) {
          return '';
        }
        // In compact mode, only render the first Spotify embed
        if (ctx.options.compact && ctx.spotifyRendered) {
          return ''; // Skip subsequent Spotify embeds
        }
        ctx.spotifyUrlsRendered.add(normalized);
        ctx.spotifyRendered = true;
        return renderSpotifyEmbed(href, { compact: ctx.options.compact });
      }

      const embed = detectEmbed(href);
      if (embed && SOCIAL_ICONS[embed.type]) {
        return `<a href="${escapeHtml(sanitizeUrl(href))}" target="_blank" rel="${EXTERNAL_LINK_REL}" class="expanded-social-icon-link" title="${escapeHtml(embed.type)}"><img src="${SOCIAL_ICONS[embed.type]}" alt="${escapeHtml(embed.type)}" class="social-icon" /></a>`;
      }

      for (const [platform, pattern] of Object.entries(SOCIAL_PATTERNS)) {
        if (pattern.test(href) && SOCIAL_ICONS[platform]) {
          return `<a href="${escapeHtml(sanitizeUrl(href))}" target="_blank" rel="${EXTERNAL_LINK_REL}" class="expanded-social-icon-link" title="${escapeHtml(platform)}"><img src="${SOCIAL_ICONS[platform]}" alt="${escapeHtml(platform)}" class="social-icon" /></a>`;
        }
      }

      // Check if this is a website/official site link (use globe icon)
      const websiteLinkPattern = /^(official\s*site|website|site|homepage|home\s*page|official)$/i;
      if (websiteLinkPattern.test(token.text.trim()) && SOCIAL_ICONS.website) {
        return `<a href="${escapeHtml(sanitizeUrl(href))}" target="_blank" rel="${EXTERNAL_LINK_REL}" class="expanded-social-icon-link" title="website"><img src="${SOCIAL_ICONS.website}" alt="website" class="social-icon" /></a>`;
      }

      if (isCTA(token.text)) {
        return `<a href="${escapeHtml(sanitizeUrl(href))}" target="_blank" rel="${EXTERNAL_LINK_REL}" class="expanded-btn expanded-btn--primary">🎟 ${text}</a>`;
      }

      const titleAttr = title ? ` title="${escapeHtml(title)}"` : '';
      return `<a href="${escapeHtml(sanitizeUrl(href))}" target="_blank" rel="${EXTERNAL_LINK_REL}" class="expanded-btn"${titleAttr}>${text}</a>`;
    },

    blockquote(this: { parser: { parse: (tokens: Tokens.Generic[]) => string } }, token: Tokens.Blockquote): string {
      const content = token.tokens ? this.parser.parse(token.tokens) : token.text;
      return `<blockquote class="expanded-event-description expanded-event-description--quote">${content}</blockquote>`;
    },

    strong(this: { parser: { parseInline: (tokens: Tokens.Generic[]) => string } }, token: Tokens.Strong): string {
      const content = token.tokens ? this.parser.parseInline(token.tokens) : escapeHtml(token.text);
      return `<span class="pulse-inline-tag">${content}</span>`;
    },

    em(this: { parser: { parseInline: (tokens: Tokens.Generic[]) => string } }, token: Tokens.Em): string {
      const content = token.tokens ? this.parser.parseInline(token.tokens) : escapeHtml(token.text);
      return `<span class="pulse-inline-italic">${content}</span>`;
    },

    codespan({ text }: Tokens.Codespan): string {
      return `<code>${escapeHtml(text)}</code>`;
    },

    code({ text }: Tokens.Code): string {
      return `<pre class="expanded-code-block"><code>${escapeHtml(text)}</code></pre>`;
    },

    hr(): string {
      return '<hr class="expanded-divider">';
    },

    image({ href, text, title }: Tokens.Image): string {
      const titleAttr = title ? ` title="${escapeHtml(title)}"` : '';
      return `<img src="${escapeHtml(href)}" alt="${escapeHtml(text)}"${titleAttr} class="expanded-image" loading="lazy">`;
    },
  };
}
