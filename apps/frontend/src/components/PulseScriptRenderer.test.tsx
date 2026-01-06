import { render, fireEvent } from '@solidjs/testing-library';
import { describe, expect, it } from 'vitest';
import PulseScriptRenderer from './PulseScriptRenderer';

const renderWithMarkdown = (markdown: string) => {
  const { container } = render(() => (
    <PulseScriptRenderer markdown={markdown} />
  ));
  return container;
};

describe('PulseScriptRenderer', () => {
  it('strips unapproved iframes', () => {
    const container = renderWithMarkdown(
      '<iframe src="https://evil.example.com/embed"></iframe>'
    );

    const iframe = container.querySelector('iframe');
    expect(iframe).toBeNull();
  });

  it('strips inline style attributes', () => {
    const container = renderWithMarkdown(
      '<p style="color:red">Hello</p>'
    );

    const paragraph = container.querySelector('p');
    expect(paragraph).toBeTruthy();
    expect(paragraph?.getAttribute('style')).toBeNull();
  });

  it('allows Spotify embeds', () => {
    const container = renderWithMarkdown(
      '<iframe src="https://open.spotify.com/embed/track/123"></iframe>'
    );

    const iframe = container.querySelector('iframe');
    expect(iframe).toBeTruthy();
    expect(iframe?.getAttribute('src')).toContain('open.spotify.com/embed');
  });

  it('defers Spotify embeds until user intent', () => {
    const container = renderWithMarkdown(
      'https://open.spotify.com/artist/abc123'
    );

    expect(container.querySelector('iframe')).toBeNull();

    const trigger = container.querySelector('.spotify-embed-trigger');
    expect(trigger).toBeTruthy();

    fireEvent.click(trigger!);

    const iframe = container.querySelector('iframe');
    expect(iframe).toBeTruthy();
  });
});
