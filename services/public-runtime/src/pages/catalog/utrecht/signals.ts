/**
 * What the acts tell each other. Reset every frame, written in `signal()`, read in `draw()`,
 * so it never matters who is drawn first.
 */
export interface SceneSignals {
  /** 0..1, how thoroughly the cat is being petted. */
  pettingCat: number;
  /** Where the hand is on its way along the cat: 0 between the ears, 1 down the back. */
  petStroke: number;
  /** The cyclist's x: things flutter when the bike goes by. */
  bikeX: number;
}

export const quiet = (): SceneSignals => ({ pettingCat: 0, petStroke: 0, bikeX: -1e6 });
