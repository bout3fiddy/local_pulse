import { render, screen, fireEvent } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import MediaLightbox from './MediaLightbox';

describe('MediaLightbox', () => {
  it('does not mount when src is null', () => {
    const { container } = render(() => (
      <MediaLightbox src={null} onClose={() => {}} />
    ));
    expect(container.querySelector('.image-lightbox')).toBeNull();
  });

  it('renders an image by default and applies the closing modifier', () => {
    render(() => (
      <MediaLightbox
        src="https://example.test/poster.jpg"
        alt="Poster"
        closing
        onClose={() => {}}
      />
    ));
    const overlay = document.querySelector('.image-lightbox');
    expect(overlay?.classList.contains('image-lightbox--closing')).toBe(true);
    const img = screen.getByAltText('Poster') as HTMLImageElement;
    expect(img.src).toBe('https://example.test/poster.jpg');
  });

  it('renders a video element when mediaType is "video"', () => {
    render(() => (
      <MediaLightbox
        src="https://example.test/clip.mp4"
        mediaType="video"
        onClose={() => {}}
      />
    ));
    const video = document.querySelector('video');
    expect(video).not.toBeNull();
    expect(video?.getAttribute('src')).toBe('https://example.test/clip.mp4');
  });

  it('invokes onClose when the backdrop is clicked', () => {
    const onClose = vi.fn();
    render(() => (
      <MediaLightbox src="https://example.test/p.jpg" onClose={onClose} />
    ));
    fireEvent.click(document.querySelector('.image-lightbox')!);
    expect(onClose).toHaveBeenCalledOnce();
  });
});
