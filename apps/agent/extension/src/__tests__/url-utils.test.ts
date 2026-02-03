import { expect, test } from 'bun:test';

import { extractPosterFilename, findVideoUrlInHtml } from '../url-utils';

test('extractPosterFilename gets filename from URL', () => {
  const filename = extractPosterFilename('https://cdn.example.com/foo/bar/poster.jpg?x=1');
  expect(filename).toBe('poster.jpg');
});

test('findVideoUrlInHtml extracts video url near poster filename', () => {
  const html =
    'poster.jpg" something video_versions":[{"url":"https:\\/\\/cdn.example.com\\/video.mp4"}]';
  const url = findVideoUrlInHtml(html, 'poster.jpg');
  expect(url).toBe('https://cdn.example.com/video.mp4');
});
