import { createSignal, onMount, onCleanup } from 'solid-js';

export const MOBILE_BREAKPOINT = 768;

export function useMobile() {
  const [isMobile, setIsMobile] = createSignal(false);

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
