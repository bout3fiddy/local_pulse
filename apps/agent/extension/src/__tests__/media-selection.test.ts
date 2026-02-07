import { expect, test } from 'bun:test';

import { normalizePostUrl, selectMediaPayload } from '../sites/instagram/media-selection';

test('normalizePostUrl strips comment suffix and keeps img_index', () => {
  const normalized = normalizePostUrl(
    'https://www.instagram.com/p/ABC123/c/987/?img_index=2'
  );
  expect(normalized).toBe('https://www.instagram.com/p/ABC123/?img_index=2');
});

test('selectMediaPayload prefers video over image sources', () => {
  const selection = selectMediaPayload({
    videoSrc: null,
    posterSrc: 'https://cdn.example.com/poster.jpg',
    imageSrc: 'https://cdn.example.com/image.jpg',
    documentMedia: { imageUrl: 'https://cdn.example.com/doc.jpg' },
    shortcodeMedia: { videoUrl: 'https://cdn.example.com/video.mp4', imageUrl: 'https://cdn.example.com/short.jpg' },
  });
  expect(selection?.mediaType).toBe('video');
  expect(selection?.mediaUrl).toBe('https://cdn.example.com/video.mp4');
  expect(selection?.posterUrl).toBe('https://cdn.example.com/short.jpg');
});

test('selectMediaPayload returns image when no video sources exist', () => {
  const selection = selectMediaPayload({
    videoSrc: null,
    posterSrc: null,
    imageSrc: 'https://cdn.example.com/image.jpg',
    documentMedia: { imageUrl: 'https://cdn.example.com/doc.jpg' },
    shortcodeMedia: {},
  });
  expect(selection?.mediaType).toBe('image');
  expect(selection?.mediaUrl).toBe('https://cdn.example.com/image.jpg');
});

test('selectMediaPayload prefers shortcode image over DOM imageSrc', () => {
  const selection = selectMediaPayload({
    videoSrc: null,
    posterSrc: null,
    // This simulates a DOM-selected <img> that can accidentally be a UI asset.
    imageSrc: 'https://static.cdninstagram.com/rsrc.php/v3/xyz.png',
    documentMedia: { imageUrl: 'https://cdn.example.com/doc.jpg' },
    shortcodeMedia: { imageUrl: 'https://scontent.cdninstagram.com/v/t51.2885-15/real.jpg' },
  });
  expect(selection?.mediaType).toBe('image');
  expect(selection?.mediaUrl).toBe('https://scontent.cdninstagram.com/v/t51.2885-15/real.jpg');
});
