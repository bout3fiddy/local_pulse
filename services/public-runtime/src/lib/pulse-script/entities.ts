import type { AddressComponent, GooglePlacesData } from '../../types/event';
import { escapeHtml, isCTA, sanitizeUrl, EXTERNAL_LINK_REL } from './utils';
import { SOCIAL_PATTERNS, SOCIAL_ICONS } from './embeds';

const ENTITY_PATTERN = /\[([^\]]+)\]\(@(\w+)\)/g;
const LINK_PATTERN = /\[([^\]]+)\]\(([^)]+)\)/g;

export interface VenueInlineOverride {
  name?: string;
  googlePlaces?: GooglePlacesData | null;
}

const SUB_VENUE_TYPES = ['subpremise', 'premise', 'floor', 'room', 'subunit', 'unit'];
const LOCALITY_TYPES = ['locality', 'postal_town', 'administrative_area_level_2'];
const ADMIN_TYPES = ['administrative_area_level_1'];

const COMPONENT_VALUE_KEYS: Array<keyof AddressComponent> = [
  'longText',
  'longName',
  'long_name',
  'shortText',
  'shortName',
  'short_name',
];

function getAddressComponents(googlePlaces?: GooglePlacesData | null): AddressComponent[] {
  if (!googlePlaces) return [];
  const components = googlePlaces.addressComponents ?? googlePlaces.address_components;
  return Array.isArray(components) ? components.filter(Boolean) : [];
}

function getComponentValue(component: AddressComponent): string | null {
  for (const key of COMPONENT_VALUE_KEYS) {
    const value = component[key];
    if (typeof value === 'string' && value.trim()) {
      return value.trim();
    }
  }
  return null;
}

function findComponent(components: AddressComponent[], types: string[]): string | null {
  for (const component of components) {
    const componentTypes = Array.isArray(component.types) ? component.types : [];
    if (!componentTypes.some((type) => types.includes(type))) {
      continue;
    }
    const value = getComponentValue(component);
    if (value) {
      return value;
    }
  }
  return null;
}

function buildStructuredVenueAddress(
  googlePlaces: GooglePlacesData | null | undefined,
  venueName: string
): { subVenue: string | null; address: string | null } | null {
  if (!googlePlaces) return null;
  const components = getAddressComponents(googlePlaces);
  if (components.length === 0) {
    const fallbackAddress =
      googlePlaces.address ||
      googlePlaces.formattedAddress ||
      googlePlaces.formatted_address ||
      '';
    return fallbackAddress.trim() ? { subVenue: null, address: fallbackAddress.trim() } : null;
  }

  const subVenueRaw = findComponent(components, SUB_VENUE_TYPES);
  const route = findComponent(components, ['route']);
  const streetNumber = findComponent(components, ['street_number']);
  const postalCode = findComponent(components, ['postal_code']);
  const locality = findComponent(components, LOCALITY_TYPES);
  const admin = findComponent(components, ADMIN_TYPES);
  const country = findComponent(components, ['country']);

  const streetLine = [streetNumber, route].filter(Boolean).join(' ').trim();
  let cityLine = '';
  if (locality) {
    cityLine = postalCode ? `${postalCode} ${locality}` : locality;
  } else if (postalCode && admin) {
    cityLine = `${postalCode} ${admin}`;
  }

  const regionLine = !locality && !cityLine ? admin : '';
  const addressParts = [streetLine, cityLine || regionLine, country].filter(Boolean);

  const address = addressParts.length > 0 ? addressParts.join(', ') : '';
  if (!address) return null;

  let subVenue = subVenueRaw ? subVenueRaw.trim() : null;
  if (subVenue) {
    const lowerVenue = venueName.toLowerCase().trim();
    const lowerSubVenue = subVenue.toLowerCase();
    if (lowerSubVenue === lowerVenue || (route && lowerSubVenue === route.toLowerCase())) {
      subVenue = null;
    }
  }

  return { subVenue, address };
}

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

export function renderInlineVenueCard(
  name: string,
  addressPart: string | null,
  override?: VenueInlineOverride
): string {
  const trimmedName = name.trim();
  const overrideName = override?.name?.trim();
  const resolvedName =
    overrideName && overrideName.toLowerCase() === trimmedName.toLowerCase()
      ? overrideName
      : (trimmedName || overrideName || name);
  const structured = buildStructuredVenueAddress(override?.googlePlaces, resolvedName);

  let subVenue: string | null = null;
  let address = addressPart;

  if (structured) {
    subVenue = structured.subVenue;
    address = structured.address;
  } else if (addressPart) {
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
          <span class="expanded-venue-name-inline">🏛 ${escapeHtml(resolvedName.toUpperCase())}${subVenue ? ' · ' + escapeHtml(subVenue) : ''}</span>`;

  if (address) {
    const mapsUrl = `https://maps.google.com/?q=${encodeURIComponent(address)}`;
    html += `<a class="expanded-venue-address-link" href="${escapeHtml(mapsUrl)}" target="_blank" rel="${EXTERNAL_LINK_REL}">${escapeHtml(address)}</a>`;
  }

  html += `</div></span></div>`;
  return html;
}
