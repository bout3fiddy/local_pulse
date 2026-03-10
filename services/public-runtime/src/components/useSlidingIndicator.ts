import { createEffect, createSignal, onCleanup, onMount, type Accessor } from 'solid-js';

interface IndicatorPosition {
  left: number;
  width: number;
}

interface UseSlidingIndicatorOptions<T extends string> {
  activeKey: Accessor<T>;
  layoutDependency?: Accessor<unknown>;
}

interface UseSlidingIndicatorResult<T extends string> {
  indicatorPos: Accessor<IndicatorPosition>;
  isReady: Accessor<boolean>;
  shouldAnimate: Accessor<boolean>;
  setContainerRef: (el: HTMLElement) => void;
  setItemRef: (key: T) => (el: HTMLElement) => void;
}

export function useSlidingIndicator<T extends string>(
  options: UseSlidingIndicatorOptions<T>
): UseSlidingIndicatorResult<T> {
  let containerRef: HTMLElement | undefined;
  const itemRefs = new Map<T, HTMLElement>();
  let rafId: number | null = null;

  const [indicatorPos, setIndicatorPos] = createSignal<IndicatorPosition>({ left: 0, width: 0 });
  const [isReady, setIsReady] = createSignal(false);
  const [shouldAnimate, setShouldAnimate] = createSignal(false);

  const updateIndicator = () => {
    const activeItem = itemRefs.get(options.activeKey());
    if (!activeItem || !containerRef) return;

    setIndicatorPos({
      left: activeItem.offsetLeft,
      width: activeItem.offsetWidth,
    });
    setIsReady(true);
  };

  const scrollActiveItemIntoView = () => {
    const activeItem = itemRefs.get(options.activeKey());
    if (!activeItem || !containerRef) return;

    const containerRect = containerRef.getBoundingClientRect();
    const itemRect = activeItem.getBoundingClientRect();
    if (itemRect.left < containerRect.left || itemRect.right > containerRect.right) {
      activeItem.scrollIntoView({ behavior: 'smooth', inline: 'center', block: 'nearest' });
    }
  };

  const scheduleIndicatorUpdate = () => {
    if (rafId !== null) {
      cancelAnimationFrame(rafId);
    }
    rafId = requestAnimationFrame(() => {
      rafId = null;
      updateIndicator();
    });
  };

  onMount(() => {
    scheduleIndicatorUpdate();

    const handleResize = () => scheduleIndicatorUpdate();
    const handleScroll = () => scheduleIndicatorUpdate();

    window.addEventListener('resize', handleResize);
    containerRef?.addEventListener('scroll', handleScroll, { passive: true });

    onCleanup(() => {
      window.removeEventListener('resize', handleResize);
      containerRef?.removeEventListener('scroll', handleScroll);
      if (rafId !== null) {
        cancelAnimationFrame(rafId);
      }
    });
  });

  createEffect((prevKey: T | undefined) => {
    const key = options.activeKey();
    if (prevKey !== undefined && prevKey !== key && isReady()) {
      setShouldAnimate(true);
    }
    scheduleIndicatorUpdate();
    if (prevKey !== undefined && prevKey !== key) {
      scrollActiveItemIntoView();
    }
    return key;
  });

  createEffect(() => {
    options.layoutDependency?.();
    scheduleIndicatorUpdate();
  });

  const setContainerRef = (el: HTMLElement) => {
    containerRef = el;
  };

  const setItemRef = (key: T) => (el: HTMLElement) => {
    itemRefs.set(key, el);
  };

  return {
    indicatorPos,
    isReady,
    shouldAnimate,
    setContainerRef,
    setItemRef,
  };
}
