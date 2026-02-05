import { expect, test } from 'bun:test';

import { extractCaptionData } from '../sites/instagram/metadata';

test('extractCaptionData parses urls, hashtags, and mentions', () => {
  const text = 'See www.example.com and https://foo.bar/baz. #Party @User';
  const data = extractCaptionData(text);
  expect(data.caption_urls).toEqual([
    'https://www.example.com/',
    'https://foo.bar/baz',
  ]);
  expect(data.hashtags).toEqual(['Party']);
  expect(data.mentions).toEqual(['User']);
});
