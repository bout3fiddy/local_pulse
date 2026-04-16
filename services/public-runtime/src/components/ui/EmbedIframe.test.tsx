import { render } from '@solidjs/testing-library';
import { describe, expect, it } from 'vitest';
import EmbedIframe from './EmbedIframe';

describe('EmbedIframe', () => {
  it('renders a Spotify iframe with the embed path', () => {
    const { container } = render(() => (
      <EmbedIframe url="https://open.spotify.com/artist/7JksKqLDuYE8QYj2WjiNQr" />
    ));
    const iframe = container.querySelector('iframe');
    expect(iframe).not.toBeNull();
    expect(iframe?.getAttribute('src')).toContain('open.spotify.com/embed');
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

  it('renders nothing for an unsupported URL', () => {
    const { container } = render(() => (
      <EmbedIframe url="https://example.com/not-an-embed" />
    ));
    expect(container.querySelector('iframe')).toBeNull();
    expect(container.querySelector('.event-page-embed')).toBeNull();
  });
});
