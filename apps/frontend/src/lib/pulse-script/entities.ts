import { escapeHtml, isCTA, sanitizeUrl, EXTERNAL_LINK_REL } from './utils';
import { SOCIAL_PATTERNS, SOCIAL_ICONS } from './embeds';

const ENTITY_PATTERN = /\[([^\]]+)\]\(@(\w+)\)/g;
const LINK_PATTERN = /\[([^\]]+)\]\(([^)]+)\)/g;

export function processEntities(text: string): string {
  let result = text.replace(ENTITY_PATTERN, (_, name, type) => {
    const escapedName = escapeHtml(name);
    const escapedType = escapeHtml(type);
    const anchorId = name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
    return `<a href="#entity-${anchorId}" class="entity-ref" data-entity-type="${escapedType}" data-entity-name="${escapedName}">${escapedName}</a>`;
  });

  result = result.replace(LINK_PATTERN, (match, linkText, url) => {
    if (url.startsWith('@')) return match;

    const escapedText = escapeHtml(linkText);
    const safeUrl = sanitizeUrl(url);

    if (isCTA(linkText)) {
      return `<a href="${escapeHtml(safeUrl)}" target="_blank" rel="${EXTERNAL_LINK_REL}" class="expanded-btn expanded-btn--primary">🎟 ${escapedText}</a>`;
    }

    for (const [platform, pattern] of Object.entries(SOCIAL_PATTERNS)) {
      if (pattern.test(url) && SOCIAL_ICONS[platform]) {
        return `<a href="${escapeHtml(safeUrl)}" target="_blank" rel="${EXTERNAL_LINK_REL}" class="expanded-social-icon-link" title="${platform}"><img src="${SOCIAL_ICONS[platform]}" alt="${platform}" class="social-icon" /></a>`;
      }
    }

    // Check if this is a website/official site link (use globe icon)
    const websiteLinkPattern = /^(official\s*site|website|site|homepage|home\s*page|official)$/i;
    if (websiteLinkPattern.test(linkText.trim()) && SOCIAL_ICONS.website) {
      return `<a href="${escapeHtml(safeUrl)}" target="_blank" rel="${EXTERNAL_LINK_REL}" class="expanded-social-icon-link" title="website"><img src="${SOCIAL_ICONS.website}" alt="website" class="social-icon" /></a>`;
    }

    return `<a href="${escapeHtml(safeUrl)}" target="_blank" rel="${EXTERNAL_LINK_REL}" class="expanded-btn">${escapedText}</a>`;
  });

  return result;
}

export function renderTags(valuesText: string, key: string): string {
  const values = valuesText.split(',').map(v => v.trim()).filter(Boolean);
  if (values.length === 0) return escapeHtml(valuesText);

  const categoryClass = `expanded-tag--${key.toLowerCase()}`;
  const badges = values.map(v =>
    `<span class="expanded-tag ${categoryClass}">${escapeHtml(v.toUpperCase())}</span>`
  ).join('');

  return `<div class="expanded-tag-group">${badges}</div>`;
}

export function renderInlineVenueCard(name: string, addressPart: string | null): string {
  let subVenue: string | null = null;
  let address = addressPart;

  if (addressPart) {
    const parts = addressPart.split(',').map(p => p.trim());
    if (parts.length > 1 && !/\d/.test(parts[0]) && parts[0].length < 30) {
      subVenue = parts[0];
      address = parts.slice(1).join(', ');
    }
  }

  let html = `
    <div class="expanded-info-row expanded-info-row--venue" data-field="venue">
      <span class="expanded-info-label">VENUE</span>
      <span class="expanded-info-value">
        <div class="expanded-venue-inline">
          <span class="expanded-venue-name-inline">🏛 ${escapeHtml(name.toUpperCase())}${subVenue ? ' · ' + escapeHtml(subVenue) : ''}</span>`;

  if (address) {
    const mapsUrl = `https://maps.google.com/?q=${encodeURIComponent(address)}`;
    html += `<a class="expanded-venue-address-link" href="${escapeHtml(mapsUrl)}" target="_blank" rel="${EXTERNAL_LINK_REL}">${escapeHtml(address)}</a>`;
  }

  html += `</div></span></div>`;
  return html;
}
