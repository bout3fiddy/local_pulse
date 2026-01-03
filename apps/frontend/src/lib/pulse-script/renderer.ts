import type { Tokens, Renderer } from 'marked';
import { escapeHtml, highlightNumbers, isCTA, isTagKey, KEY_VALUE_PATTERN, sanitizeUrl, EXTERNAL_LINK_REL } from './utils';
import { detectEmbed, renderSpotifyEmbed, renderYouTubeEmbed, EMBED_PATTERNS, SOCIAL_PATTERNS, SOCIAL_ICONS, extractSpotifyId } from './embeds';
import { renderTags, renderInlineVenueCard } from './entities';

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
  /**
   * Track rendered Spotify embed IDs to prevent duplicates.
   * Format: "type:id" (e.g., "artist:0ikiOZC4SDG6OrgHLESydg")
   * Used for deduplication across the entire document (main + entities).
   */
  renderedSpotifyIds: Set<string>;
}

export function createRenderContext(options: RenderOptions = {}): RenderContext {
  return {
    options,
    renderedSpotifyIds: new Set(),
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
            const spotifyId = extractSpotifyId(trimmed);
            // Skip if this Spotify ID was already rendered (deduplication)
            if (spotifyId && ctx.renderedSpotifyIds.has(spotifyId)) {
              return '';
            }
            // In compact mode, only render the first Spotify embed
            if (ctx.options.compact && ctx.renderedSpotifyIds.size > 0) {
              return '';
            }
            if (spotifyId) {
              ctx.renderedSpotifyIds.add(spotifyId);
            }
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

        const isEntityMeta = keys.includes('type') ||
          (keys.includes('origin') && keys.includes('genre'));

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
          // In compact mode, interleave all tags into a single marquee row
          if (ctx.options.compact) {
            // Collect all tags from all categories
            const allTags: Array<{ value: string; category: string }> = [];
            items.forEach(item => {
              const text = (item.text || '').trim();
              const match = text.match(KEY_VALUE_PATTERN);
              if (match) {
                const [, key, value] = match;
                const keyLower = key.toLowerCase().trim();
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

            return `<div class="expanded-tags-marquee"><div class="expanded-tags-marquee-inner">${tagsHtml}${tagsHtml}</div></div>`;
          }

          // Normal mode: separate tag headers per category
          let html = '';
          items.forEach(item => {
            const text = (item.text || '').trim();
            const match = text.match(KEY_VALUE_PATTERN);
            if (match) {
              const [, key, value] = match;
              const keyLower = key.toLowerCase().trim();
              html += `<div class="expanded-tag-header">`;
              html += `<span class="expanded-tag-header-label">${escapeHtml(key.toUpperCase())}</span>`;
              const values = value.split(',').map(v => v.trim()).filter(Boolean);
              values.forEach(v => {
                const categoryClass = `expanded-tag--${keyLower}`;
                html += `<span class="expanded-tag ${categoryClass}">${escapeHtml(v.toUpperCase())}</span>`;
              });
              html += `</div>`;
            }
          });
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
              const shouldHighlightNumbers = ['time', 'price', 'date'].includes(keyLower);
              const processedValue = shouldHighlightNumbers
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
        const spotifyId = extractSpotifyId(href);
        // Skip if this Spotify ID was already rendered (deduplication)
        if (spotifyId && ctx.renderedSpotifyIds.has(spotifyId)) {
          return '';
        }
        // In compact mode, only render the first Spotify embed
        if (ctx.options.compact && ctx.renderedSpotifyIds.size > 0) {
          return '';
        }
        if (spotifyId) {
          ctx.renderedSpotifyIds.add(spotifyId);
        }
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
