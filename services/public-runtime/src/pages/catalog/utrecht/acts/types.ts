import type { Pen } from '@/lib/ink/pen';
import type { SceneSignals } from '../signals';
import type { Stage } from '../stage';

/** One gag. Everything in it is a pure function of `t`, so any second can be drawn on its own. */
export type Act = (
  pen: Pen,
  stage: Stage,
) => {
  /** Tell the others what you are up to. Runs for every act before anybody is drawn. */
  signal?: (t: number, signals: SceneSignals) => void;
  draw: (t: number, signals: SceneSignals) => void;
};
