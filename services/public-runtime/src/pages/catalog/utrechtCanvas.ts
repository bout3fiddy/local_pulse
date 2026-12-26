/**
 * Runs the Utrecht canal cartoon: sizes the sheet, caches the scenery, inks the cast at ~30fps
 * and lets the scroll position tilt the sky open and write the name. The drawing itself lives
 * in `./utrecht/*`; the pen it is drawn with lives in `@/lib/ink`.
 */
import { clamp, ease, lerp } from '@/lib/ink/math';
import { INK_PALETTES } from '@/lib/ink/palette';
import { biteTooth } from '@/lib/ink/paper';
import { BOILS, createPen, type Pen } from '@/lib/ink/pen';
import { pixelRatio } from '@/lib/ink/sketch';
import { prefersReducedMotion } from '@/lib/prefersReducedMotion';
import type { Theme } from '@/lib/theme';
import { createActs } from './utrecht/acts';
import { createClouds } from './utrecht/acts/sky';
import { createLettering } from './utrecht/lettering';
import { createScenery } from './utrecht/scenery';
import { createStage, isUpright } from './utrecht/stage';
import { OPENING } from './utrecht/timeline';

/** ~30fps is plenty for ink. */
const FRAME_MS = 30;
/** The scenery wobbles at five drawings a second. */
const BOIL_FPS = 5;
/** Wobble variant the opening frame lands on, so that plate is painted first. */
const FIRST_BOIL = Math.floor(OPENING * BOIL_FPS) % BOILS;
const RESIZE_SETTLE_MS = 80;

interface UtrechtCanvasOptions {
  /** Tall section whose scroll distance drives the choreography. */
  runway: HTMLElement;
  /** Sticky viewport inside the runway. */
  viewport: HTMLElement;
  /** Oversized page that slides down to show the spare sky. */
  sheet: HTMLElement;
  canvas: HTMLCanvasElement;
  theme: Theme;
  /** Fires with true once the drawn title has scrolled away, and false when it returns. */
  onTitlePassed: (passed: boolean) => void;
}

export interface UtrechtCanvas {
  setTheme: (theme: Theme) => void;
  dispose: () => void;
}

/** Returns null where the drawing cannot run, so the caller can show the page without it. */
export function mountUtrechtCanvas(options: UtrechtCanvasOptions): UtrechtCanvas | null {
  const { runway, viewport, sheet, canvas, onTitlePassed } = options;
  if (!('ResizeObserver' in window) || !('IntersectionObserver' in window)) return null;
  const view = canvas.getContext('2d');
  if (!view) return null;

  const still = prefersReducedMotion();
  const startedAt = performance.now();
  const clock = () => (still ? OPENING : OPENING + (performance.now() - startedAt) / 1000);

  let theme = options.theme;
  let scene: ReturnType<typeof compose> | null = null;
  /** 0..1 through the hero scroll, with a little ink-lag. */
  let seen = 0;
  let sunk = -1;
  let titlePassed: boolean | null = null;
  let visible = true;
  let raf = 0;
  let lastDraw = 0;
  let resizeTimer: ReturnType<typeof setTimeout> | undefined;

  /** Everything that depends on the viewport or the theme. */
  function compose(g: CanvasRenderingContext2D) {
    const stage = createStage(viewport.clientWidth, viewport.clientHeight, canvas.clientHeight);
    const palette = INK_PALETTES[theme];
    const ratio = pixelRatio();
    const pixelWidth = Math.round(stage.width * ratio);
    const pixelHeight = Math.round(canvas.clientHeight * ratio);
    if (canvas.width !== pixelWidth || canvas.height !== pixelHeight) {
      canvas.width = pixelWidth;
      canvas.height = pixelHeight;
    }

    const toWorld = (pen: Pen) => {
      const k = ratio * stage.scale;
      pen.g.setTransform(k, 0, 0, k, ratio * stage.originX, ratio * stage.originY);
      pen.g.lineJoin = pen.g.lineCap = 'round';
    };

    /** One of the cached scenery drawings the line boil cycles through. */
    const plates: HTMLCanvasElement[] = [];
    const paintPlate = () => {
      const plate = document.createElement('canvas');
      plate.width = pixelWidth;
      plate.height = pixelHeight;
      const plateContext = plate.getContext('2d');
      if (plateContext) {
        const platePen = createPen(plateContext, palette, stage.heft);
        platePen.boil = (FIRST_BOIL + plates.length) % BOILS;
        toWorld(platePen);
        createScenery(platePen, stage).scenery();
      }
      plates.push(plate);
    };
    paintPlate();

    const pen = createPen(g, palette, stage.heft);
    return {
      stage,
      pen,
      plates,
      paintPlate,
      toWorld: () => toWorld(pen),
      sails: createScenery(pen, stage).sails,
      clouds: createClouds(pen, stage),
      acts: createActs(pen, stage),
      lettering: createLettering(pen, stage),
    };
  }

  function release() {
    // Zero-size canvases give their pixels back straight away instead of waiting for GC.
    scene?.plates.forEach((plate) => {
      plate.width = plate.height = 0;
    });
    scene = null;
  }

  const during = (a: number, b: number) => clamp((seen - a) / (b - a));

  function draw(g: CanvasRenderingContext2D) {
    if (!scene) return;
    const { pen, plates, toWorld, clouds, acts, lettering, sails } = scene;
    const t = clock();
    const boil = Math.floor(t * BOIL_FPS) % BOILS;
    const toPixels = () => g.setTransform(1, 0, 0, 1, 0, 0);
    pen.boil = boil;
    pen.alpha = 1;

    toPixels();
    g.clearRect(0, 0, canvas.width, canvas.height);
    toWorld();
    clouds(t, 1 - ease(during(0.04, 0.2)));
    toPixels();
    g.drawImage(plates[(boil - FIRST_BOIL + BOILS) % BOILS] ?? plates[0], 0, 0);
    toWorld();
    sails(t);
    acts(t);

    // The evening steps back half a pace while the name is written over it.
    const hush = 0.3 * ease(during(0.08, 0.45));
    if (hush > 0) {
      g.save();
      toPixels();
      g.globalCompositeOperation = 'destination-out';
      g.globalAlpha = hush;
      g.fillRect(0, 0, canvas.width, canvas.height);
      g.restore();
    }
    lettering.title(t, seen);
    biteTooth(g, boil * 53);
  }

  /** Scroll drives two things: the sheet slides down to show more sky, and the pen writes in it. */
  function follow(immediately: boolean) {
    if (!scene) return;
    const { stage, lettering } = scene;
    const box = runway.getBoundingClientRect();
    const goal = still ? 1 : clamp(-box.top / Math.max(1, box.height - stage.height));
    seen = immediately || Math.abs(goal - seen) < 0.0006 ? goal : lerp(seen, goal, 0.16);

    const shift = still ? 0 : ease(seen / 0.32) * stage.lift;
    if (shift !== sunk) {
      sunk = shift;
      sheet.style.transform = shift ? `translate3d(0, ${shift.toFixed(2)}px, 0)` : '';
    }

    const passed = box.bottom < stage.height - Math.max(lettering.titleBottom, stage.height * 0.5);
    if (passed !== titlePassed) {
      titlePassed = passed;
      onTitlePassed(passed);
    }
  }

  function frame(now: number) {
    raf = 0;
    if (!visible) return;
    raf = requestAnimationFrame(frame);
    follow(false);
    if (now - lastDraw < FRAME_MS || !view) return;
    lastDraw = now;
    // The remaining plates arrive one per frame, so opening the page never blocks on all of them.
    if (scene && scene.plates.length < BOILS) scene.paintPlate();
    draw(view);
  }

  function wake() {
    if (!still && visible && !raf) raf = requestAnimationFrame(frame);
  }

  function rebuild(g: CanvasRenderingContext2D) {
    release();
    if (!viewport.clientWidth || !viewport.clientHeight) return;
    scene = compose(g);
    follow(true);
    draw(g);
    wake();
  }

  const measure = () => `${viewport.clientWidth}x${viewport.clientHeight}`;
  let size = measure();
  rebuild(view);

  // Turning the phone swaps the upright page for the panorama: dip out, redraw, fade back in.
  const resizeObserver = new ResizeObserver(() => {
    const next = measure();
    if (next === size) return;
    size = next;
    const upright = isUpright(viewport.clientWidth, viewport.clientHeight);
    if (scene && upright === scene.stage.plan.bridge) {
      canvas.style.transition = 'none';
      canvas.style.opacity = '0';
    }
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => {
      rebuild(view);
      canvas.style.transition = '';
      canvas.style.opacity = '';
    }, RESIZE_SETTLE_MS);
  });
  resizeObserver.observe(viewport);

  const intersectionObserver = new IntersectionObserver((entries) => {
    visible = entries[entries.length - 1].isIntersecting;
    // A jump past the hero (End key, anchor) skips the frames in between.
    follow(true);
    wake();
  });
  intersectionObserver.observe(canvas);

  const onScroll = () => follow(true);
  if (still) window.addEventListener('scroll', onScroll, { passive: true });

  return {
    setTheme(next) {
      if (next === theme) return;
      theme = next;
      rebuild(view);
    },
    dispose() {
      cancelAnimationFrame(raf);
      clearTimeout(resizeTimer);
      visible = false;
      resizeObserver.disconnect();
      intersectionObserver.disconnect();
      window.removeEventListener('scroll', onScroll);
      release();
    },
  };
}
