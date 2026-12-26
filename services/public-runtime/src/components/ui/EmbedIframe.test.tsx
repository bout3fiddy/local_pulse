import { render } from '@solidjs/testing-library';
import { describe, expect, it } from 'vitest';
import EmbedIframe from './EmbedIframe';

describe('EmbedIframe', () => {
  it('renders a Spotify iframe with the embed path, accessible title, and no border radius', () => {
    const { container } = render(() => (
      <EmbedIframe url="https://open.spotify.com/artist/7JksKqLDuYE8QYj2WjiNQr" />
    ));
    const iframe = container.querySelector('iframe');
    expect(iframe).not.toBeNull();
    expect(iframe?.getAttribute('src')).toContain('open.spotify.com/embed');
    expect(iframe?.getAttribute('title')).toBe('Spotify embed');
    expect(iframe?.getAttribute('style') ?? '').not.toContain('border-radius');
    expect(container.querySelector('.event-page-embed')).not.toBeNull();
  });

  it('renders a SoundCloud iframe with the embed player', () => {
    const { container } = render(() => (
      <EmbedIframe url="https://soundcloud.com/an-artist" />
    ));
    const iframe = container.querySelector('iframe');
    expect(iframe).not.toBeNull();
    expect(iframe?.getAttribute('src')).toContain('w.soundcloud.com/player');
  });

  it('renders a YouTube iframe with the embed path', () => {
    const { container } = render(() => (
      <EmbedIframe url="https://www.youtube.com/watch?v=dQw4w9WgXcQ" />
    ));
    const iframe = container.querySelector('iframe');
    expect(iframe).not.toBeNull();
    expect(iframe?.getAttribute('src')).toContain('youtube.com/embed');
  });

  it('renders a Bandcamp iframe when given an EmbeddedPlayer URL', () => {
    const { container } = render(() => (
      <EmbedIframe url="https://bandcamp.com/EmbeddedPlayer/album=12345/size=large/" />
    ));
    const iframe = container.querySelector('iframe');
    expect(iframe).not.toBeNull();
    expect(iframe?.getAttribute('src')).toContain('bandcamp.com/EmbeddedPlayer');
    // Bandcamp uses the responsive wrapper (square art + 120px player), so
    // the iframe itself has no fixed height attribute — the wrapper div
    // drives sizing.
    expect(iframe?.getAttribute('height')).toBeNull();
    const wrapper = container.querySelector('.event-page-embed > div');
    expect(wrapper?.getAttribute('style')).toContain('padding-bottom: 100%');
    expect(wrapper?.getAttribute('style')).toContain('padding-top: 120px');
  });

  it('renders nothing for a Bandcamp share URL (requires EmbeddedPlayer form)', () => {
    const { container } = render(() => (
      <EmbedIframe url="https://alkerdeel.bandcamp.com/album/xyz" />
    ));
    expect(container.querySelector('iframe')).toBeNull();
    expect(container.querySelector('.event-page-embed')).toBeNull();
  });

  it('renders nothing for an unsupported URL', () => {
    const { container } = render(() => (
      <EmbedIframe url="https://example.com/not-an-embed" />
    ));
    expect(container.querySelector('iframe')).toBeNull();
    expect(container.querySelector('.event-page-embed')).toBeNull();
  });
});
