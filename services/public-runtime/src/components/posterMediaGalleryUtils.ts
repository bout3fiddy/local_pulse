export function calculatePosterMediaActiveIndex(
  scrollLeft: number,
  viewportWidth: number,
  mediaCount: number
): number {
  if (mediaCount <= 0) return 0;
  const width = viewportWidth > 0 ? viewportWidth : 1;
  const rawIndex = Math.round(scrollLeft / width);
  return Math.max(0, Math.min(rawIndex, mediaCount - 1));
}

export function calculateNextPosterMediaIndex(
  activeIndex: number,
  mediaCount: number
): number {
  if (mediaCount <= 1) return 0;
  return activeIndex >= mediaCount - 1 ? 0 : activeIndex + 1;
}

export function clearTimeoutTimer(
  timer: ReturnType<typeof setTimeout> | null
): null {
  if (timer) {
    clearTimeout(timer);
  }
  return null;
}

export function clearIntervalTimer(
  timer: ReturnType<typeof setInterval> | null
): null {
  if (timer) {
    clearInterval(timer);
  }
  return null;
}
