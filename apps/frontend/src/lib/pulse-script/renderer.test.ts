import { describe, expect, it } from 'vitest';
import { render } from './interpreter';

describe('pulse-script renderer', () => {
  it('renders ticketing links in info table', () => {
    const markdown = `- **Tickets:** https://tickets.example.com`;
    const html = render(markdown);

    expect(html).toContain('expanded-info-link');
    expect(html).toContain('https://tickets.example.com');
  });

  it('renders tag lists with category classes', () => {
    const markdown = `- **Genre:** Jazz, Funk`;
    const html = render(markdown);

    expect(html).toContain('expanded-tag');
    expect(html).toContain('expanded-tag--genre');
    expect(html).toContain('JAZZ');
    expect(html).toContain('FUNK');
  });
});
