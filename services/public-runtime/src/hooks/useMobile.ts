import { createSignal, onMount, onCleanup } from 'solid-js';

export const MOBILE_BREAKPOINT = 768;

function getInitialMobileState(): boolean {
  if (typeof window === 'undefined') return false;
  return window.innerWidth < MOBILE_BREAKPOINT;
}

export function useMobile() {
  const [isMobile, setIsMobile] = createSignal(getInitialMobileState());

  const checkMobile = () => {
    setIsMobile(window.innerWidth < MOBILE_BREAKPOINT);
  };

  onMount(() => {
    checkMobile();
    window.addEventListener('resize', checkMobile);
  });

  onCleanup(() => {
    window.removeEventListener('resize', checkMobile);
  });

  return isMobile;
}
