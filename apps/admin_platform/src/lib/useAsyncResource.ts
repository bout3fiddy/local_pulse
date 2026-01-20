import { useEffect, useRef, useState } from 'react';

export interface ResourceState<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
}

export function useAsyncResource<T>(fetcher: () => Promise<T>, deps: readonly unknown[]): ResourceState<T> {
  const [state, setState] = useState<ResourceState<T>>({
    data: null,
    loading: true,
    error: null,
  });
  const requestId = useRef(0);

  useEffect(() => {
    let active = true;
    const currentId = requestId.current + 1;
    requestId.current = currentId;

    setState((prev) => ({ ...prev, loading: true, error: null }));

    fetcher()
      .then((data) => {
        if (!active || requestId.current !== currentId) return;
        setState({ data, loading: false, error: null });
      })
      .catch((err) => {
        if (!active || requestId.current !== currentId) return;
        setState({
          data: null,
          loading: false,
          error: err instanceof Error ? err.message : 'Unable to load data',
        });
      });

    return () => {
      active = false;
    };
  }, deps);

  return state;
}
