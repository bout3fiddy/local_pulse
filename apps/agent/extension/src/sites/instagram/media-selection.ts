export type DocumentMediaUrls = {
  videoUrl?: string;
  videoFallbackUrl?: string;
  imageUrl?: string;
};

export type ShortcodeMediaUrls = {
  videoUrl?: string;
  imageUrl?: string;
};

export type MediaSelectionInput = {
  videoSrc?: string | null;
  posterSrc?: string | null;
  imageSrc?: string | null;
  documentMedia: DocumentMediaUrls;
  shortcodeMedia?: ShortcodeMediaUrls;
};

export type MediaSelectionResult = {
  mediaUrl: string;
  mediaType: 'image' | 'video';
  posterUrl?: string | null;
  fallbackMediaUrl?: string | null;
};

export function normalizePostUrl(url: string | null): string | null {
  if (!url) return null;
  try {
    const parsed = new URL(url);
    const parts = parsed.pathname.split('/').filter(Boolean);
    if (parts.length < 2) return null;
    const type = parts[0];
    if (type !== 'p' && type !== 'reel') return null;
    const canonical = new URL(`${parsed.origin}/${type}/${parts[1]}/`);
    const imgIndex = parsed.searchParams.get('img_index');
    if (imgIndex) {
      canonical.searchParams.set('img_index', imgIndex);
    }
    return canonical.toString();
  } catch {
    return null;
  }
}

export function selectMediaPayload(input: MediaSelectionInput): MediaSelectionResult | null {
  const posterCandidate =
    input.shortcodeMedia?.imageUrl || input.posterSrc || input.documentMedia.imageUrl || null;

  if (input.videoSrc) {
    return {
      mediaUrl: input.videoSrc,
      mediaType: 'video',
      posterUrl: posterCandidate,
    };
  }
  if (input.shortcodeMedia?.videoUrl) {
    return {
      mediaUrl: input.shortcodeMedia.videoUrl,
      mediaType: 'video',
      posterUrl: input.shortcodeMedia.imageUrl || posterCandidate,
    };
  }
  if (input.documentMedia.videoUrl) {
    return {
      mediaUrl: input.documentMedia.videoUrl,
      mediaType: 'video',
      posterUrl: posterCandidate,
      fallbackMediaUrl: input.documentMedia.videoFallbackUrl || null,
    };
  }
  if (input.shortcodeMedia?.imageUrl) {
    return {
      mediaUrl: input.shortcodeMedia.imageUrl,
      mediaType: 'image',
    };
  }
  // Prefer API-derived media URLs over DOM-selected <img> sources. DOM can pick
  // Instagram UI assets (icons, controls) that happen to be large/visible.
  if (input.imageSrc) {
    return {
      mediaUrl: input.imageSrc,
      mediaType: 'image',
    };
  }
  if (input.documentMedia.imageUrl) {
    return {
      mediaUrl: input.documentMedia.imageUrl,
      mediaType: 'image',
    };
  }
  return null;
}
