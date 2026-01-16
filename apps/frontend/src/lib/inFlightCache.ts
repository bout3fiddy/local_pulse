export interface InFlightCache<T> {
  get: (key: string) => Promise<T> | undefined;
  has: (key: string) => boolean;
  track: (key: string, promise: Promise<T>) => Promise<T>;
  getOrCreate: (key: string, factory: () => Promise<T>) => Promise<T>;
  delete: (key: string) => void;
  clear: () => void;
}

export function createInFlightCache<T>(): InFlightCache<T> {
  const cache = new Map<string, Promise<T>>();

  const track = (key: string, promise: Promise<T>): Promise<T> => {
    const wrapped = promise.finally(() => {
      if (cache.get(key) === wrapped) {
        cache.delete(key);
      }
    });
    cache.set(key, wrapped);
    return wrapped;
  };

  const getOrCreate = (key: string, factory: () => Promise<T>): Promise<T> => {
    const existing = cache.get(key);
    if (existing) {
      return existing;
    }
    return track(key, factory());
  };

  return {
    get: (key) => cache.get(key),
    has: (key) => cache.has(key),
    track,
    getOrCreate,
    delete: (key) => cache.delete(key),
    clear: () => cache.clear(),
  };
}
