const LOCATION_CACHE_TTL_MS = 10 * 60 * 1000;
const LOCATION_TIMEOUT_MS = 6 * 1000;

export interface LocationSnapshot {
  latitude: number;
  longitude: number;
  accuracy?: number;
  timestamp: string;
}

let cachedSnapshot: { data: LocationSnapshot; recordedAt: number } | null = null;

export function getCachedLocationSnapshot(): LocationSnapshot | null {
  if (!cachedSnapshot) return null;
  if (Date.now() - cachedSnapshot.recordedAt > LOCATION_CACHE_TTL_MS) {
    cachedSnapshot = null;
    return null;
  }
  return cachedSnapshot.data;
}

export async function requestLocationSnapshot(): Promise<LocationSnapshot | null> {
  if (typeof navigator === 'undefined' || !navigator.geolocation) {
    return null;
  }

  const existing = getCachedLocationSnapshot();
  if (existing) return existing;

  return await new Promise<LocationSnapshot | null>((resolve) => {
    navigator.geolocation.getCurrentPosition(
      (position) => {
        const snapshot: LocationSnapshot = {
          latitude: position.coords.latitude,
          longitude: position.coords.longitude,
          accuracy: position.coords.accuracy,
          timestamp: new Date().toISOString(),
        };
        cachedSnapshot = { data: snapshot, recordedAt: Date.now() };
        resolve(snapshot);
      },
      () => {
        // Geolocation failures are non-blocking for the search experience.
        resolve(null);
      },
      {
        enableHighAccuracy: false,
        timeout: LOCATION_TIMEOUT_MS,
        maximumAge: LOCATION_CACHE_TTL_MS,
      }
    );
  });
}
