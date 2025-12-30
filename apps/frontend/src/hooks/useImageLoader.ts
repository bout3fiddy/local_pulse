import { createSignal } from 'solid-js';

export interface ImageLoaderState {
  loaded: () => boolean;
  error: () => boolean;
  onLoad: () => void;
  onError: () => void;
}

export function useImageLoader(): ImageLoaderState {
  const [loaded, setLoaded] = createSignal(false);
  const [error, setError] = createSignal(false);

  return {
    loaded,
    error,
    onLoad: () => setLoaded(true),
    onError: () => setError(true),
  };
}
