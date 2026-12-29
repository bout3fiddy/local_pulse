/** The bill: every act in the hero, back to front. Add a line here to put a new one on stage. */
import type { Pen } from '@/lib/ink/pen';
import { quiet } from '../signals';
import type { Stage } from '../stage';
import { bassPlayer } from './bassPlayer';
import { canalLight } from './canalLight';
import { canalTerrace } from './canalTerrace';
import { cat } from './cat';
import { cellarDoor } from './cellarDoor';
import { cyclist } from './cyclist';
import { fish } from './fish';
import { kayak } from './kayak';
import { music } from './music';
import { posterPasserby } from './posterPasserby';
import { raincloudWalker } from './raincloudWalker';
import { rowers } from './rowers';
import { swifts } from './sky';
import { swan } from './swan';
import { trioReunion } from './trioReunion';
import type { Act } from './types';
import { underBridge } from './underBridge';
import { wingedCouple } from './wingedCouple';

const bill = (stage: Stage): Act[] => [
  swifts,
  underBridge,
  canalTerrace,
  cellarDoor,
  canalLight,
  music,
  cat,
  raincloudWalker,
  cyclist,
  wingedCouple,
  trioReunion,
  posterPasserby,
  bassPlayer,
  // the swan keeps to the far side on the wide canal and comes up close on the upright one
  ...(stage.plan.bridge ? [swan, kayak, rowers] : [kayak, rowers, swan]),
  fish,
];

export function createActs(pen: Pen, stage: Stage) {
  const acts = bill(stage).map((act) => act(pen, stage));
  return (t: number) => {
    const signals = quiet();
    acts.forEach((act) => act.signal?.(t, signals));
    acts.forEach((act) => act.draw(t, signals));
  };
}
