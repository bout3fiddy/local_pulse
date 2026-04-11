import { batch, createEffect, createSignal, onCleanup, onMount, type Accessor, type Setter } from 'solid-js';

/* ─────────────────────────────────────────────────────────
 * Droplet-merge animation constants
 *
 * The indicator hops through each intermediate pill:
 *   EXPAND to cover current + next → CONTRACT to settle on next
 * ───────────────────────────────────────────────────────── */
const DROPLET_HOP_MS = 60;
const DROPLET_EXPAND_RATIO = 0.50;
const DROPLET_HOP_EASING = 'linear';
const DROPLET_TEMPO_EASING = 'cubic-bezier(0.7, 0, 0.84, 0)';

interface IndicatorPosition {
  left: number;
  width: number;
}

interface UseSlidingIndicatorOptions<T extends string> {
  activeKey: Accessor<T>;
  orderedKeys: Accessor<T[]>;
  layoutDependency?: Accessor<unknown>;
}

interface UseSlidingIndicatorResult<T extends string> {
  indicatorPos: Accessor<IndicatorPosition>;
  isReady: Accessor<boolean>;
  isAnimating: Accessor<boolean>;
  coveredKeys: Accessor<ReadonlySet<T>>;
  setContainerRef: (el: HTMLElement) => void;
  setIndicatorRef: (el: HTMLElement) => void;
  setItemRef: (key: T) => (el: HTMLElement) => void;
}

/* ── Pure keyframe builder ────────────────────────────── */

export function buildDropletKeyframes(
  fromIdx: number,
  toIdx: number,
  geometries: ReadonlyArray<{ left: number; width: number }>,
): Keyframe[] {
  const dir = toIdx > fromIdx ? 1 : -1;
  const steps = Math.abs(toIdx - fromIdx);
  if (steps === 0) return [];

  const kf: Keyframe[] = [];
  const from = geometries[fromIdx];

  kf.push({
    offset: 0,
    transform: `translateX(${from.left}px)`,
    width: `${from.width}px`,
    easing: DROPLET_HOP_EASING,
  });

  for (let i = 0; i < steps; i++) {
    const curr = fromIdx + dir * i;
    const next = fromIdx + dir * (i + 1);
    const gc = geometries[curr];
    const gn = geometries[next];

    const hopStart = i / steps;
    const hopEnd = (i + 1) / steps;
    const expandAt = hopStart + (hopEnd - hopStart) * DROPLET_EXPAND_RATIO;

    // Expanded: covers both curr and next (including gap)
    const eLeft = Math.min(gc.left, gn.left);
    const eRight = Math.max(gc.left + gc.width, gn.left + gn.width);

    kf.push({
      offset: clampOffset(expandAt),
      transform: `translateX(${eLeft}px)`,
      width: `${eRight - eLeft}px`,
      easing: DROPLET_HOP_EASING,
    });

    // Contracted: settled on next only
    if (i < steps - 1) {
      kf.push({
        offset: clampOffset(hopEnd),
        transform: `translateX(${gn.left}px)`,
        width: `${gn.width}px`,
        easing: DROPLET_HOP_EASING,
      });
    }
  }

  const to = geometries[toIdx];
  kf.push({
    offset: 1,
    transform: `translateX(${to.left}px)`,
    width: `${to.width}px`,
  });

  return kf;
}

function clampOffset(v: number): number {
  return Math.max(0.001, Math.min(0.999, v));
}

/* ── Coverage rAF loop ────────────────────────────────── */

function startCoverageLoop<T extends string>(
  indicatorEl: HTMLElement,
  itemRefs: Map<T, HTMLElement>,
  keys: readonly T[],
  setCovered: Setter<ReadonlySet<T>>,
): { stop: () => void } {
  let rafId: number | null = null;
  let prev = new Set<T>();

  function tick() {
    const ir = indicatorEl.getBoundingClientRect();
    const next = new Set<T>();

    for (const key of keys) {
      const el = itemRefs.get(key);
      if (!el) continue;
      const pr = el.getBoundingClientRect();
      const center = pr.left + pr.width / 2;
      if (center >= ir.left + 2 && center <= ir.right - 2) {
        next.add(key);
      }
    }

    // Only update signal when coverage actually changes
    if (next.size !== prev.size || [...next].some(k => !prev.has(k))) {
      setCovered(next);
      prev = next;
    }

    rafId = requestAnimationFrame(tick);
  }

  rafId = requestAnimationFrame(tick);

  return {
    stop() {
      if (rafId !== null) {
        cancelAnimationFrame(rafId);
        rafId = null;
      }
    },
  };
}

/* ── Hook ─────────────────────────────────────────────── */

export function useSlidingIndicator<T extends string>(
  options: UseSlidingIndicatorOptions<T>
): UseSlidingIndicatorResult<T> {
  let containerRef: HTMLElement | undefined;
  let indicatorRef: HTMLElement | undefined;
  const itemRefs = new Map<T, HTMLElement>();
  let rafId: number | null = null;
  let reducedMotion = false;

  const [indicatorPos, setIndicatorPos] = createSignal<IndicatorPosition>({ left: 0, width: 0 });
  const [isReady, setIsReady] = createSignal(false);
  const [isAnimating, setIsAnimating] = createSignal(false);
  const [coveredKeys, setCoveredKeys] = createSignal<ReadonlySet<T>>(new Set<T>());

  const clearSlideState = () => {
    setCoveredKeys(new Set<T>());
    setIsAnimating(false);
  };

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

    reducedMotion = typeof window.matchMedia === 'function'
      && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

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

  /* ── Active-key change: run droplet animation ───────── */

  createEffect((prevKey: T | undefined) => {
    const key = options.activeKey();

    if (prevKey !== undefined && prevKey !== key && isReady()) {
      const keys = options.orderedKeys();
      const fromIdx = keys.indexOf(prevKey);
      const toIdx = keys.indexOf(key);

      const canAnimate = indicatorRef
        && typeof indicatorRef.animate === 'function'
        && fromIdx !== -1 && toIdx !== -1
        && !reducedMotion;

      if (canAnimate && indicatorRef) {
        const indEl = indicatorRef; // narrow for closures
        // Measure button geometries
        const geometries = keys.map(k => {
          const el = itemRefs.get(k);
          return { left: el?.offsetLeft ?? 0, width: el?.offsetWidth ?? 0 };
        });

        const keyframes = buildDropletKeyframes(fromIdx, toIdx, geometries);
        const hops = Math.abs(toIdx - fromIdx);

        if (keyframes.length > 0) {
          // Pre-seed coverage with just the source pill and its first neighbor
          // in the hop direction. The source needs `--covered` from frame 0 so
          // it reads as white-text/transparent-bg while the indicator sits on
          // it, and the first neighbor protects against a delayed first rAF
          // tick during hop 0's expand phase. Pills beyond the first hop are
          // left visually neutral until the droplet actually arrives — the
          // coverage rAF loop widens the set in real time.
          const hopDir = toIdx > fromIdx ? 1 : -1;
          const firstNeighborIdx = fromIdx + hopDir;
          const initialCovered = new Set<T>();
          initialCovered.add(keys[fromIdx]!);
          if (firstNeighborIdx >= 0 && firstNeighborIdx < keys.length) {
            initialCovered.add(keys[firstNeighborIdx]!);
          }
          batch(() => {
            setCoveredKeys(initialCovered);
            setIsAnimating(true);
          });

          const animation = indEl.animate(keyframes, {
            duration: DROPLET_HOP_MS * hops,
            fill: 'forwards',
            easing: DROPLET_TEMPO_EASING,
          });

          const coverage = startCoverageLoop(
            indEl, itemRefs, keys, setCoveredKeys,
          );

          animation.onfinish = () => {
            coverage.stop();
            batch(() => {
              updateIndicator();
              clearSlideState();
            });
            animation.cancel();
          };

          // SolidJS auto-cancellation on re-trigger or unmount
          onCleanup(() => {
            coverage.stop();
            animation.cancel();
            batch(clearSlideState);
            updateIndicator();
          });
        } else {
          updateIndicator();
        }
      } else {
        // Reduced motion or missing refs: instant snap
        updateIndicator();
      }
    } else {
      scheduleIndicatorUpdate();
    }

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

  const setIndicatorRefFn = (el: HTMLElement) => {
    indicatorRef = el;
  };

  const setItemRef = (key: T) => (el: HTMLElement) => {
    itemRefs.set(key, el);
  };

  return {
    indicatorPos,
    isReady,
    isAnimating,
    coveredKeys,
    setContainerRef,
    setIndicatorRef: setIndicatorRefFn,
    setItemRef,
  };
}
