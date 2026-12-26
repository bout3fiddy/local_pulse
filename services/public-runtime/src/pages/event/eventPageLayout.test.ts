import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

const stylesDir = resolve(__dirname, '../../design-system/styles');
const eventCss = readFileSync(resolve(stylesDir, 'components/_event-page.css'), 'utf8');
const catalogCss = readFileSync(resolve(stylesDir, 'views/_catalog.css'), 'utf8');

describe('event page layout CSS', () => {
  it.each(['event-page-section-heading', 'event-page-similar-heading'])(
    'scopes .%s so its margin outranks .catalog-section-heading',
    (name) => {
      expect(eventCss).toMatch(
        new RegExp(`\\.event-page \\.${name}\\s*\\{\\s*margin-bottom: 20px`),
      );
    },
  );

  it('stretches the facts column to full width on mobile', () => {
    const mobile = eventCss.slice(eventCss.indexOf('@media (max-width: 767px)'));
    expect(mobile).toMatch(/\.event-page-facts\s*\{[^}]*align-self: stretch/);
  });

  it('reserves room for dates with a year ("Sun 10 Jan 2027") beside thumbnails', () => {
    expect(catalogCss).toMatch(/\.city-event-time--date\s*\{\s*width: 140px/);
    expect(catalogCss).toMatch(
      /\.city-event-row--dated\s*\{\s*grid-template-columns: 140px /,
    );
  });
});
