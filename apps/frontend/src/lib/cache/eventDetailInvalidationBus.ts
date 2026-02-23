export interface EventDetailInvalidationBus {
  subscribe: (listener: (posterIds: string[]) => void) => () => void;
  notify: (posterIds: string[]) => void;
  clear: () => void;
}

export function createEventDetailInvalidationBus(): EventDetailInvalidationBus {
  const listeners = new Set<(posterIds: string[]) => void>();

  return {
    subscribe: (listener) => {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
    notify: (posterIds) => {
      if (posterIds.length === 0) {
        return;
      }
      listeners.forEach((listener) => listener(posterIds));
    },
    clear: () => {
      listeners.clear();
    },
  };
}
