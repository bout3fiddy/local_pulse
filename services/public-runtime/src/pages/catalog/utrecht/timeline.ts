/** The stopwatch behind every gag: windows of time, and scripts made of beats. */
import { clamp, lerp } from '@/lib/ink/math';
import type { Point } from '@/lib/ink/pen';

/** Second that the first frame shows (and the only one under reduced motion), so everybody arrives mid-gag. */
export const OPENING = 9;

/** 0..1 through a window of `duration` seconds that opens at `start`. Holds 0 before and 1 after. */
export const phase = (t: number, duration: number, start = 0) => clamp((t - start) / duration);

/** The point `u` of the way from `a` to `b`. */
export const mix = (a: Point, b: Point, u: number): Point => [lerp(a[0], b[0], u), lerp(a[1], b[1], u)];

/** One line of a script. It lasts `seconds`, or as long as it takes to reach `to` at `speed`. */
interface Beat<Name extends string> {
  name: Name;
  /** Only the first beat usually needs this: every beat starts where the last one stopped. */
  from?: Point;
  to?: Point;
  /** Drawing units per second. */
  speed?: number;
  seconds?: number;
  /** 1 looks right, -1 left. Carries over to the beats that follow. */
  face?: 1 | -1;
}

/** Turn a list of beats into something you can ask "what is happening at second t?". */
export function beats<Name extends string>(script: Beat<Name>[]) {
  let clock = 0;
  let walked = 0;
  let spot: Point = [0, 0];
  let face: 1 | -1 = 1;
  const scenes = script.map((beat) => {
    const from = beat.from ?? spot;
    const to = beat.to ?? from;
    const length = Math.hypot(to[0] - from[0], to[1] - from[1]);
    const seconds = beat.seconds ?? (beat.to && beat.speed ? length / beat.speed : undefined);
    if (seconds === undefined) throw new Error(`Beat "${beat.name}" needs seconds, or a "to" and a speed`);
    face = beat.face ?? face;
    const scene = { name: beat.name, from, to, length, seconds, face, start: clock, walked };
    clock += seconds;
    walked += length;
    spot = to;
    return scene;
  });

  return {
    /** Length of the whole script in seconds. */
    total: clock,
    names: scenes.map(({ name }) => name),
    /** Null before the first beat and after the last one: nobody on stage. */
    at(t: number) {
      const scene = t < 0 ? undefined : scenes.find(({ start, seconds }) => t < start + seconds);
      if (!scene) return null;
      const s = t - scene.start;
      const u = s / scene.seconds;
      const [x, y] = mix(scene.from, scene.to, u);
      return {
        beat: scene.name,
        /** Progress through the beat 0..1, and seconds spent in it. */
        u,
        s,
        x,
        y,
        /** Distance covered since the script began: drives the legs. */
        dist: scene.walked + scene.length * u,
        face: scene.face,
      };
    },
    /** Second at which the first beat called `name` is `u` of the way through. */
    when(name: Name, u = 0) {
      const scene = scenes.find((candidate) => candidate.name === name);
      if (!scene) throw new Error(`No beat called "${name}"`);
      return scene.start + scene.seconds * u;
    },
  };
}
