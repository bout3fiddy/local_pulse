import { describe, expect, it, vi, beforeEach } from 'vitest';

const mockGetCurrentPosition = vi.fn();

const setGeolocation = () => {
  Object.defineProperty(globalThis.navigator, 'geolocation', {
    value: {
      getCurrentPosition: mockGetCurrentPosition,
    },
    configurable: true,
  });
};

describe('location', () => {
  beforeEach(() => {
    vi.resetModules();
    mockGetCurrentPosition.mockReset();
    setGeolocation();
  });

  it('uses cached snapshot within ttl', async () => {
    const { requestLocationSnapshot } = await import('./location');
    mockGetCurrentPosition.mockImplementationOnce((success: PositionCallback) => {
      success({
        coords: { latitude: 10, longitude: 20, accuracy: 5 },
      } as GeolocationPosition);
    });

    const first = await requestLocationSnapshot();
    const second = await requestLocationSnapshot();

    expect(first).not.toBeNull();
    expect(second).toEqual(first);
    expect(mockGetCurrentPosition).toHaveBeenCalledTimes(1);
  });

  it('returns null on geolocation error', async () => {
    const { requestLocationSnapshot } = await import('./location');
    mockGetCurrentPosition.mockImplementationOnce((_success: PositionCallback, error: PositionErrorCallback) => {
      error({ code: 1, message: 'denied', PERMISSION_DENIED: 1, POSITION_UNAVAILABLE: 2, TIMEOUT: 3 } as GeolocationPositionError);
    });

    const result = await requestLocationSnapshot();
    expect(result).toBeNull();
  });
});
