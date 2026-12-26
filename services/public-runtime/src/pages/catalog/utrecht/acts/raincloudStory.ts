/** The script of the raincloud story: who is where, for how long, and what the cat gets out of it. */
import { ease, wrap } from '@/lib/ink/math';
import type { Point } from '@/lib/ink/pen';
import type { SceneSignals } from '../signals';
import type { Stage } from '../stage';
import { OPENING, beats, phase } from '../timeline';
import { bikeLap } from './cyclist';

const { cos, ceil } = Math;

/** The script. Change a number here and everything below follows. */
export function raincloudStory(stage: Stage) {
  const { plan, anchors, xl, xr } = stage;
  /** They come from the side of the cat they end up on, and go home that way too. */
  const home = plan.story.reach > 0 ? 1 : -1;
  const wings: Point = [home > 0 ? xr + 62 : xl - 62, anchors.streetY];
  const script = beats([
    { name: 'trudge', from: wings, to: anchors.tantrum, seconds: 6.7, face: home > 0 ? -1 : 1 },
    { name: 'glare', seconds: 1.5 },
    { name: 'windup', seconds: 0.8 },
    { name: 'throw', seconds: 0.6 },
    { name: 'bonk', seconds: 0.25 },
    { name: 'poof', seconds: 1.6 },
    { name: 'relief', seconds: 1.3 },
    { name: 'shrug', seconds: 1.7 },
    { name: 'toss', seconds: 0.8 },
    { name: 'approach', to: anchors.besideCat, speed: 60 },
    { name: 'pet', seconds: 4.4 },
    { name: 'thanks', seconds: 0.5 },
    { name: 'collect', to: [anchors.coatRail[0], anchors.streetY], speed: 85, face: home },
    { name: 'grab', seconds: 0.4 },
    { name: 'stroll', to: wings, speed: 95 },
  ]);
  // A whole number of bike laps, so the cyclist always passes on the way to the cat and never during it.
  const lap = bikeLap(stage);
  const period = ceil((script.total + 0.2) / lap) * lap;
  const offset = script.when('trudge', plan.story.opening) - OPENING;
  return {
    script,
    home,
    period,
    /** Second of the story at second `t` of the hero, and the other way round. */
    clock: (t: number) => wrap(t + offset, period),
    showtime: (s: number) => OPENING + wrap(s - offset - OPENING, period),
  };
}

export type Story = ReturnType<typeof raincloudStory>;
export type Moment = NonNullable<ReturnType<Story['script']['at']>>;

/** What the cat gets to feel at second `s` of the story. */
export function petting({ script }: Story, s: number): Pick<SceneSignals, 'pettingCat' | 'petStroke'> {
  const start = script.when('pet');
  const end = script.when('thanks');
  return {
    pettingCat: ease(phase(s, 0.5, start + 0.35)) * (1 - ease(phase(s, 0.45, end - 0.3))),
    petStroke: 0.5 - 0.5 * cos((s - start - 0.4) * 4.2),
  };
}
