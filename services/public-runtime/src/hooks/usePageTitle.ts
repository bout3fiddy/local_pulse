import { createEffect, onCleanup } from 'solid-js';
import type { Accessor } from 'solid-js';

const SITE_NAME = 'Local Pulse';

export function formatPageTitle(segment: string | null | undefined): string {
  return segment ? `${segment} | ${SITE_NAME}` : SITE_NAME;
}

export function usePageTitle(segment: Accessor<string | null | undefined>): void {
  const prev = document.title;
  createEffect(() => {
    document.title = formatPageTitle(segment());
  });
  onCleanup(() => {
    document.title = prev;
  });
}
