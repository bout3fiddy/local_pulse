import { expect, test } from 'bun:test';

import {
  extractAppIdFromScripts,
  extractInfoApiMedia,
  extractInfoApiMetadata,
  extractMediaIdFromHtml,
} from '../sites/instagram/info-api';

test('extractAppIdFromScripts finds X-IG-App-ID', () => {
  const appId = extractAppIdFromScripts(['foo', '"X-IG-App-ID":"123456"', 'bar']);
  expect(appId).toBe('123456');
});

test('extractMediaIdFromHtml finds media id', () => {
  const html = 'instagram://media?id=9876543210';
  expect(extractMediaIdFromHtml(html)).toBe('9876543210');
});

test('extractMediaIdFromHtml falls back to media_id field', () => {
  const html = '{"media_id":"5555"}';
  expect(extractMediaIdFromHtml(html)).toBe('5555');
});

test('extractInfoApiMedia prefers carousel index', () => {
  const payload = {
    items: [
      {
        carousel_media: [
          {
            video_versions: [{ url: 'https://cdn.example.com/video0.mp4', width: 640, height: 360 }],
            image_versions2: { candidates: [{ url: 'https://cdn.example.com/img0.jpg', width: 640, height: 640 }] },
          },
          {
            video_versions: [{ url: 'https://cdn.example.com/video1.mp4', width: 1280, height: 720 }],
            image_versions2: { candidates: [{ url: 'https://cdn.example.com/img1.jpg', width: 1080, height: 1350 }] },
          },
        ],
      },
    ],
  };
  const media = extractInfoApiMedia(payload, 1);
  expect(media.videoUrl).toBe('https://cdn.example.com/video1.mp4');
  expect(media.imageUrl).toBe('https://cdn.example.com/img1.jpg');
});

test('extractInfoApiMedia chooses the largest candidate when multiple are present', () => {
  const payload = {
    items: [
      {
        image_versions2: {
          candidates: [
            { url: 'https://cdn.example.com/small.jpg', width: 320, height: 320 },
            { url: 'https://cdn.example.com/big.jpg', width: 1080, height: 1350 },
          ],
        },
      },
    ],
  };
  const media = extractInfoApiMedia(payload, null);
  expect(media.imageUrl).toBe('https://cdn.example.com/big.jpg');
});

test('extractInfoApiMetadata returns caption, tags, and location', () => {
  const payload = {
    items: [
      {
        caption: { text: 'Hello @world #tag' },
        usertags: { in: [{ user: { username: 'first' } }, { user: { username: 'second' } }] },
        location: { name: 'Test Venue' },
      },
    ],
  };
  const metadata = extractInfoApiMetadata(payload);
  expect(metadata.captionText).toBe('Hello @world #tag');
  expect(metadata.taggedAccounts).toEqual(['first', 'second']);
  expect(metadata.locationName).toBe('Test Venue');
});
