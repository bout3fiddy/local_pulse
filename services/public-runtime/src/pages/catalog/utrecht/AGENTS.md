# The Utrecht sketchbook: art-director handbook

The homepage hero is a wordless, hand-inked canal at dusk where small gags loop and bump into each other.
It is meant to be drawn on again and again. When somebody says "I want the walker to throw the umbrella at
the cloud", this page is how you get there. Classic short-cartoon timing, big poses, no gradients, and
**never any lettering inside the art** (the scroll-written title is the only text).

## Who does what

| File | What lives there |
| --- | --- |
| `stage.ts` | The two layouts (`WIDE`, `TALL`), the fit to the screen, and the named `anchors` |
| `timeline.ts` | `phase`, `beats`, `mix`, and `OPENING` (the second the first frame shows) |
| `signals.ts` | `SceneSignals`: what acts tell each other |
| `acts/index.ts` | The bill: every act, back to front |
| `acts/*.ts` | One gag per file |
| `scenery.ts` | Everything that stands still. Cached, so nothing in it may depend on time (mill sails excepted) |
| `lettering.ts` | The title that the scroll writes |
| `../utrechtCanvas.ts` | The machinery: canvas, frame loop, scroll, theme, reduced motion. Gags never need it |

## The world

- Drawing units, not pixels. `x` runs right, `y` runs **down**: "20 above the street" is `y - 20`.
- Two layouts of the same scene: `WIDE` is 1190 x 612 with a bridge; `TALL` (portrait phones) is 500 x 860
  without one. Every gag has to work on both. `stage.plan.bridge` tells them apart.
- `stage.xl / xr / yt / yb` are the visible edges. Enter and leave about 60 units beyond `xl` or `xr`.
- `stage.road(x)` is the street's height at `x`; it climbs over the bridge. Use it for anybody on foot.
- People are about 120 tall. The origin of a figure is at its feet, facing right.

Named places, from `stage.anchors` (points are where feet or paws go):

| Anchor | Where |
| --- | --- |
| `streetY`, `wharfY`, `waterY` | The three floors: street, quay one flight down, top of the canal |
| `posterPillar`, `posterGaze` | The advertising pillar, and where one stands to read it |
| `lampPost`, `stepsTop`, `stepsFoot`, `cellarDoor` | Along the way down to the music |
| `bridgeRailingCat`, `besideCat` | The cat's seat on the railing, and arm's length from it |
| `coatRail`, `tantrum` | Where the raincoat gets hung, and where its owner loses their temper |

Need a new meeting place? Add it to `anchors`. Do not repeat a magic number in two acts.

## Time

Everything is a pure function of `t` in seconds. No counters, no `Math.random()` (use `rnd(k)`), no state
between frames: that is what lets any second be photographed, tested, or shown under reduced motion.

- `phase(t, duration, start)` is 0..1 through a window, and holds at both ends. Wrap it in `ease()`, or `pop()` for a bounce.
- `beats([...])` is a script. A beat lasts `seconds`, or as long as walking `to` somewhere at a `speed` takes,
  and starts where the last one stopped. `script.at(t)` returns `{ beat, u, s, x, y, dist, face }`, or null when nobody
  is on stage. `script.when('poof', 0.5)` is the second at which that beat is half done.
- `wrap(t, LOOP)` repeats it.

Timing that reads: hold a pose 0.5 s or more before something happens (anticipation), make the hit itself under
0.3 s, then give the reaction over a second. Squash before a jump, stretch during it.

## The pen (`src/lib/ink/`)

- `pen.ink(points, width, { c, a })` is a line, `pen.shape(points, width, colour)` an outlined and washed form that hides
  what is behind it, `pen.blot` / `pen.dot` solid ink, `pen.wash` a loose dab, `pen.scribble` coloured pencil.
- `pen.at(x, y, draw, rotation, scaleX, scaleY)` moves the paper. Flip with a negative `scaleX`.
- `pen.alpha` fades whatever comes next. **Put it back to 1.**
- `pen.seed` picks the wobble. Set it at the top of each part of an act, or the lines will crawl whenever something
  before them changes. Taken: 5000-40999 (acts and sky), 47000 and up (scenery). Use 41000-46999 for new acts.
- Colours come from `pen.palette` (`ink paper yel coral teal ochre storm rain`), so both themes work. Eyes, pupils and
  feathers are constants in `palette.ts`.
- `createFigures(pen)` has the shared body parts: `head`, `legs`, `hose` (arms), `shoe`, `locks`, `pennant`, `glyph`
  (0 and 1 notes, 2 star, 4 heart, anything else a squiggle), and the whole raincoat family: `soggy`, `brolly`, `slicker`, `grump`, `drizzle`.
  `figures.ts` and `critters.ts` are also used by the footer and the spot drawings: new pose options need defaults that
  leave those as they are.

## Add an act

1. Write `acts/<name>.ts`:

```ts
/** A balloon slips out of the cellar and drifts off over the roofs. */
import { ease, wrap } from '@/lib/ink/math';
import { oval } from '@/lib/ink/pen';
import { beats, phase } from '../timeline';
import type { Act } from './types';

const LOOP = 17;

export const balloon: Act = (pen, stage) => {
  const { ink, shape, at, palette: C } = pen;
  const [x, y] = stage.anchors.cellarDoor;
  const script = beats([
    { name: 'peek', from: [x, y - 60], seconds: 1.2 },
    { name: 'escape', to: [x + 40, y - 150], speed: 60 },
    { name: 'drift', to: [x + 160, stage.yt - 80], speed: 34 },
  ]);

  return {
    signal(t, signals) {
      const s = wrap(t, LOOP);
      signals.balloonUp = ease(phase(s, 1, script.when('escape')));
    },
    draw(t) {
      const p = script.at(wrap(t, LOOP));
      if (!p) return;
      pen.seed = 41000;
      at(
        p.x,
        p.y,
        () => {
          ink([[0, 18], [-4, 34], [3, 50], [-2, 64]], 1.4);
          shape(oval(0, 0, 14, 18), 2, C.coral);
        },
        Math.sin(t * 2) * 0.12,
        p.beat === 'peek' ? ease(p.u) : 1,
      );
    },
  };
};
```

2. Put it on the bill in `acts/index.ts`. The place in the list is the depth: later is closer.
3. Photograph it (below), on both layouts.

## Let two acts meet

1. Add a field to `SceneSignals` in `signals.ts`, with its resting value in `quiet()`. Prefer 0..1.
2. The act that causes it writes the field in `signal()`. The act that reacts reads it in `draw(t, signals)`.
   All signals are written before anybody is drawn, so order on the bill does not matter.
3. Blend the reaction in (`lerp(normal, reacting, signal)`) instead of switching, and make sure the usual behaviour
   comes back when the signal returns to 0.

The example to copy: `raincloudStory.ts` works out `pettingCat` and `petStroke`, and `cat.ts` arches, purrs, and stops
swatting notes while it lasts. The cat knows nothing about raincoats, so anybody else may pet it too.

## The raincloud story

`acts/raincloudStory.ts` is the script, `raincloudWalker.ts` has one pose per beat, `raincloudWeather.ts` has the cloud,
the rain, the umbrella's flight and the POOF.

    trudge > glare > windup > throw > bonk > poof > relief > shrug > toss > approach > pet > thanks > collect > grab > stroll

- Change timing in the script; everything else follows. To add a beat, add a line there and a `case` in `pose()`: the
  type checker names whatever you forget.
- On the wide stage they come from the right and stroke the cat's back. On the upright one it is mirrored, face to face.
  `plan.story` in `stage.ts` holds the spots.
- The loop lasts a whole number of bike laps (`bikeLap`), which keeps the cyclist out of the throw and the petting. If
  you lengthen the story and that test fails, adjust `bike` / `bikeGap` in `stage.ts`.

## Look at it

Never call a gag finished from the code alone. From `services/public-runtime`:

```sh
bun run hero:capture --out /tmp/hero                                  # every beat of the raincloud story, both layouts
bun run hero:capture --out /tmp/hero --beats windup@0.9,bonk,pet@0.3  # chosen beats, at a chosen progress
bun run hero:capture --out /tmp/hero --at 9,9.2,9.4                   # any second; 9 is the opening frame
bun run hero:capture --out /tmp/hero --beats pet --size 390x844 --theme light --clip 190,250,200,170   # close-up at 2x
```

It starts its own dev server and headless Chrome (`CHROME_PATH` if yours lives elsewhere), stops the hero's clock on each
second, and writes the frames plus a labelled `sheet-<size>.png`. Open the sheet first, then close-ups. Ask:

- Does each pose read as a silhouette? Arms are thin lines: keep hands clear of faces.
- Is it on the page on both layouts, and in both themes?
- What else is passing by at that second? Overlaps are fine, hidden punchlines are not.
- Does the opening frame (`--at 9`) still look good? It is the only one people with reduced motion see.

Then clean up `/tmp`, and run `bunx vitest run src/pages/catalog src/lib/ink` and `bun run typecheck`.
`utrechtCanvas.test.ts` plays a full minute on both layouts and fails on any coordinate that is not a number.
If the cast changed, update the `aria-label` in `../UtrechtHero.tsx`.
