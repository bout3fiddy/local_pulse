/** Everything that stands still: roofline, gables, quay, bridge, steps, cellar door and water. */
import { clamp, lerp, rnd, wob } from '@/lib/ink/math';
import { PUPIL } from '@/lib/ink/palette';
import { oval, smooth, type Pen, type Point, type Stroke } from '@/lib/ink/pen';
import type { Stage } from './stage';

const { sin, cos, min, floor, PI, hypot } = Math;

export function createScenery(pen: Pen, stage: Stage) {
  const { g, ink, wash, scribble, shape, trace, blot, dot, at, palette: C } = pen;
  const { plan: L, anchors, xl, xr, yt, yb, yw, lift, scale, road, roadline, doorway } = stage;
  const { wharfY: WY, waterY } = anchors;

  function tower(x0: number) {
    // far away, half hidden, never explained
    const x = 0,
      y = (v: number) => -v * 0.88;
    g.save();
    g.translate(x0, L.gy);
    g.scale(L.domk, L.domk);
    pen.alpha = C.far;
    const box = (hw: number, v0: number, v1: number, lean = 0) => {
      ink([[x - hw, y(v0)], [x - hw + 1 + lean, y(v1)]], 1.5, { poly: true });
      ink([[x + hw, y(v0)], [x + hw - 1 + lean, y(v1)]], 1.5, { poly: true });
    };
    const lancet = (cx: number, v0: number, v1: number, r: number, w = 1) =>
      ink(
        [[cx - r, y(v0)], [cx - r, y(v1 - r * 1.8)], [cx, y(v1)], [cx + r, y(v1 - r * 1.8)], [cx + r, y(v0)]],
        w,
        { j: 0.6 },
      );
    const ledge = (hw: number, v: number) => {
      ink([[x - hw - 4, y(v)], [x + hw + 4, y(v)]], 1.6);
      ink([[x - hw - 3, y(v + 5)], [x + hw + 3, y(v + 5)]], 0.9);
      for (let i = -3; i <= 3; i++)
        ink([[x + (i * hw) / 3, y(v)], [x + (i * hw) / 3, y(v + 5)]], 0.8);
    };
    box(28, 0, 134);
    ledge(28, 134);
    lancet(-11 + x, 62, 122, 6);
    lancet(11 + x, 62, 122, 6);
    box(23, 139, 206);
    ledge(23, 206);
    lancet(-9 + x, 148, 196, 5);
    lancet(9 + x, 148, 196, 5);
    // the open lantern: nothing but tall thin arches and sky
    box(15, 211, 262, 0);
    lancet(x - 9.5, 211, 256, 3.4);
    lancet(x, 211, 260, 4.4);
    lancet(x + 9.5, 211, 256, 3.4);
    [-21, 21].forEach((d) =>
      ink([[x + d, y(211)], [x + d * 0.98, y(228)]], 1.3),
    );
    ink([[x - 18, y(262)], [x, y(265)], [x + 18, y(262)]], 1.4);
    ink([[x - 14, y(264)], [x - 6, y(274)], [x, y(296)], [x + 6, y(274)], [x + 14, y(264)]], 1.5);
    ink([[x, y(294)], [x + 0.6, y(308)]], 1.2);
    ink([[x - 3, y(303)], [x + 5, y(304)]], 1);
    pen.alpha = 1;
    g.restore();
  }
  // The roofline behind everything: small, faint, and none of it quite upright
  function farHouse(x: number, w: number, h: number, kind: number, k: number) {
    at(
      x,
      L.gy + 2,
      () => {
        const e = -h * 0.66,
          half: Stroke =
            kind === 0
              ? [
                  [-w / 2, e], [-w * 0.36, e], [-w * 0.36, e - h * 0.12], [-w * 0.22, e - h * 0.12],
                  [-w * 0.22, e - h * 0.24], [-w * 0.09, e - h * 0.24], [-w * 0.09, -h],
                ]
              : kind === 1
                ? [
                    [-w / 2, e], [-w * 0.42, e - 2], [-w * 0.32, e - h * 0.08], [-w * 0.21, e - h * 0.12],
                    [-w * 0.2, -h * 0.93], [0, -h - 3],
                  ]
                : kind === 2
                  ? [
                      [-w / 2, e], [-w * 0.4, e - h * 0.05], [-w * 0.3, e - h * 0.18], [-w * 0.18, e - h * 0.28],
                      [0, -h],
                    ]
                  : [
                      [-w / 2, e],
                      [0, -h],
                    ];
        const all: Stroke = [
          [-w / 2, 0],
          ...half,
          ...half
            .slice()
            .reverse()
            .filter((p) => p[0])
            .map(([a, b]): Point => [-a, b]),
          [w / 2, 0],
        ];
        pen.alpha = C.far * 0.92;
        if (rnd(k + 3) < 0.55) {
          const s = rnd(k + 4) < 0.5 ? -1 : 1,
            cx = s * w * 0.33,
            cy = e - h * 0.02;
          ink([[cx - 3, cy], [cx - 3, cy - 15], [cx + 3, cy - 16], [cx + 3, cy]], 1.2, { poly: true });
          ink([[cx - 5, cy - 16], [cx + 5, cy - 17]], 1.3);
        }
        g.fillStyle = C.paper;
        trace(all);
        g.fill();
        ink(all, 1.4, { poly: true, j: 1.2 });
        if (rnd(k + 8) < 0.4)
          scribble(
            [[-w * 0.4, e + 6], [w * 0.3, e + 2], [w * 0.38, e + 30], [-w * 0.34, e + 36]],
            rnd(k + 9) < 0.5 ? C.coral : C.ochre,
            { gap: 6, w: 2, a: 0.5, ang: 0.6 + rnd(k) },
          );
        const lit = floor(rnd(k + 12) * 9);
        [
          [0, e - h * 0.06], [-w * 0.24, e + 16], [w * 0.2, e + 17], [-w * 0.22, e + 36], [w * 0.22, e + 35],
        ].forEach(([X, Y], i) => {
          if (Y > -8) return;
          const r: Stroke = [[X - 3, Y], [X - 3, Y - 8], [X + 3, Y - 8.5], [X + 3, Y]];
          if (i === lit) {
            pen.alpha = 0.8;
            wash(r, C.yel, { r: 0.6, dx: 0.8, dy: -0.6, k: 1.1 });
            pen.alpha = C.far * 0.92;
          }
          ink(r, 0.9, { poly: true, closed: true, j: 0.5 });
        });
        pen.alpha = 1;
      },
      (rnd(k + 20) - 0.5) * 0.07,
    );
  }
  function farTree(x: number, h: number, k: number) {
    pen.alpha = C.far * 0.85;
    ink([[x, L.gy], [x + 1, L.gy - h * 0.5]], 1.5);
    ink([[x + 1, L.gy - h * 0.34], [x + 7, L.gy - h * 0.52]], 1);
    const y = L.gy - h * 0.72,
      p: Stroke = [];
    for (let i = 0; i < 26; i++) {
      const a = i * 1.02 + rnd(k),
        r = 0.62 + 0.5 * rnd(k + i);
      p.push([x + cos(a) * h * 0.27 * r, y + sin(a) * h * 0.33 * r]);
    }
    ink(p, 1, { j: 1 });
    pen.alpha = 1;
  }
  function farSpire(x: number) {
    // some village church, a long way off
    at(
      x,
      L.gy,
      () => {
        pen.alpha = C.far * 0.78;
        const b: Stroke = [[-13, 0], [-12, -112], [-15, -114], [0, -176], [15, -115], [12, -112], [13, 0]];
        g.fillStyle = C.paper;
        trace(b);
        g.fill();
        ink(b, 1.4, { poly: true });
        ink([[-14, -113], [14, -113]], 1.1);
        ink([[-4, -86], [-4, -98], [0, -103], [4, -98], [4, -86]], 1);
        ink(oval(0, -124, 3.6, 3.6, 7), 0.9, { closed: true });
        ink([[0, -176], [0, -189]], 1.1);
        ink([[-4, -184], [4, -184]], 1);
        ink([[13, -46], [46, -52], [58, -34], [58, 0]], 1.3, { poly: true });
        pen.alpha = 1;
      },
      0.02,
    );
  }
  function mill() {
    // its sails turn live, see sails()
    const [x, k] = L.mill;
    at(
      x,
      L.gy,
      () => {
        pen.alpha = C.far;
        const b: Stroke = [[-17, 0], [-10, -76], [-9, -84], [0, -92], [9, -84], [10, -76], [17, 0]];
        g.fillStyle = C.paper;
        trace(b);
        g.fill();
        ink(b, 1.5, { poly: true });
        ink([[-10, -76], [10, -76]], 1.1);
        ink([[-22, -31], [22, -32]], 1.5);
        [-18, -9, 0, 9, 18].forEach((d) =>
          ink([[d, -32], [d, -39]], 0.8),
        );
        ink([[-22, -39], [22, -39]], 0.9);
        ink([[-20, -31], [-13, -20]], 0.9);
        ink([[20, -31], [13, -20]], 0.9);
        const w: Stroke = [[-3, -54], [-3, -62], [3, -62], [3, -54]];
        pen.alpha = 0.85;
        wash(w, C.yel, { r: 0.5, dx: 0.6, dy: 0, k: 1.1 });
        pen.alpha = C.far;
        ink(w, 0.9, { poly: true, closed: true });
        ink([[-5, 0], [-5, -13], [0, -17], [5, -13], [5, 0]], 1);
        pen.alpha = 1;
      },
      0,
      k,
    );
  }
  function sails(t: number) {
    const [x, k] = L.mill;
    pen.seed = 5600;
    at(
      x,
      L.gy - 84 * k,
      () => {
        pen.alpha = C.far * 1.15;
        for (let i = 0; i < 4; i++)
          at(
            0,
            0,
            () => {
              ink([[0, 0], [0, -50]], 1.6, { j: 0.4 });
              ink([[1, -14], [10, -15], [9, -49], [0, -50]], 1, { poly: true, j: 0.5 });
              for (let r = 22; r < 48; r += 9)
                ink([[0, -r], [9.5, -r - 0.5]], 0.8, { j: 0.3 });
            },
            t * 0.32 + (i * PI) / 2,
          );
        dot(0, 0, 2.6);
        pen.alpha = 1;
      },
      0,
      k,
    );
  }
  function skyline() {
    const busy = [
      [L.dom - 36 * L.domk, L.dom + 36 * L.domk],
      [L.mill[0] - 30 * L.mill[1], L.mill[0] + 30 * L.mill[1]],
      [L.spire - 20, L.spire + 62],
      ...L.gab.map(([x, w]) => [x - 3, x + w + 3]),
    ];
    const free = (a: number, b: number) => busy.every(([p, q]) => b < p || a > q);
    for (let pass = 0; pass < 2; pass++)
      for (let c = floor(xl / 47) - 1; c <= floor(xr / 47) + 1; c++) {
        const k = c * 41 + 5003,
          x = c * 47 + rnd(k) * 12,
          tree = rnd(k + 1) < 0.24;
        pen.seed = 20000 + (c + 60) * 260;
        if (tree === !pass) {
          if (tree && free(x - 12, x + 12)) farTree(x, 44 + rnd(k + 2) * 26, k);
          else if (!tree) {
            const w = 37 + rnd(k + 5) * 16;
            if (free(x - w / 2, x + w / 2)) farHouse(x, w, 66 + rnd(k + 6) * 54, floor(rnd(k + 7) * 4), k);
          }
        }
      }
    pen.seed = 18000;
    farSpire(L.spire);
    mill();
  }
  function stars() {
    for (let i = 0; i < 40; i++) {
      const x = i * 97 - 900 + rnd(i + 400) * 60,
        y = lerp(yt + 14, L.gy - 235, rnd(i + 430));
      if (x < xl || x > xr || hypot(x - L.moon[0], y - L.moon[1] - yt * 0.35) < 60) continue;
      const r = 2 + rnd(i + 460) * 2.2;
      pen.seed = 17000 + i * 3;
      ink([[x - r, y], [x + r, y + 0.4]], 1.1, { a: 0.5, j: 0.3 });
      ink([[x, y - r], [x + 0.4, y + r]], 1.1, { a: 0.5, j: 0.3 });
    }
    for (let i = 0; i < 14; i++) {
      const x = lerp(xl, xr, (i + rnd(i + 820)) / 14),
        y = yt - (rnd(i + 840) * lift) / scale,
        r = 2 + rnd(i + 860) * 2;
      pen.seed = 17400 + i * 3;
      ink([[x - r, y], [x + r, y + 0.4]], 1.1, { a: 0.5, j: 0.3 });
      ink([[x, y - r], [x + 0.4, y + r]], 1.1, { a: 0.5, j: 0.3 });
    }
  }

  function gable(x: number, w: number, h: number, lean: number, c: string, k: number) {
    // crooked stepped gable
    at(
      x + w / 2,
      L.gy,
      () => {
        const n = 4,
          sx = w / 2 / (n + 0.9),
          sh = 15,
          y0 = -h + n * sh,
          p: Stroke = [[-w / 2, 0], [-w / 2, y0]];
        for (let i = 0; i < n; i++) {
          const X = -w / 2 + sx * (i + 1);
          p.push([X, y0 - i * sh]);
          p.push([X, y0 - (i + 1) * sh]);
        }
        const q = p.map(([a, b]): Point => [-a, b]).reverse(),
          all = p.concat([[-3, -h], [-3, -h - 9], [4, -h - 10], [4, -h]], q);
        g.fillStyle = C.paper;
        trace(all);
        g.fill();
        pen.alpha = C.mid;
        scribble(
          [[-w / 2 + 6, y0 + 4], [w * 0.1, y0 - sh * 2], [w * 0.38, y0 + 10], [w * 0.2, y0 + 48], [-w * 0.42, y0 + 40]],
          c,
          { ang: 0.7 + k * 0.5, gap: 5.4, w: 2.7, a: 0.62 },
        );
        ink(all, 1.7, { poly: true, j: 1.1 });
        ink(p, 0.8, { poly: true, j: 2.4, a: 0.55 });
        const win = (X: number, Y: number, s: number, lit: boolean) => {
          const r: Stroke = [[X - s, Y], [X - s, Y - s * 2.3], [X + s, Y - s * 2.4], [X + s, Y]];
          if (lit) wash(r, C.yel, { r: 1, dx: 2, dy: -1.5, k: 1.05 });
          ink(r, 1.2, { poly: true, closed: true });
          ink([[X, Y], [X, Y - s * 2.3]], 0.8);
          ink([[X - s, Y - s * 1.3], [X + s, Y - s * 1.2]], 0.8);
        };
        win(0, y0 - 10, 6, k === 0);
        win(-w * 0.22, y0 + 34, 7, k === 1);
        win(w * 0.22, y0 + 34, 7, false);
        pen.alpha = 1;
      },
      lean,
    );
  }
  function bricks(x: number, y: number, n: number, k: number) {
    // three or four bricks stand in for a whole wall
    for (let i = 0; i < n; i++) {
      const r = floor(i / 3),
        X = x + (i % 3) * 19 + (r % 2) * 9 + rnd(k + i) * 3,
        Y = y + r * 9;
      if (rnd(k * 3 + i) < 0.24) continue;
      ink(
        [[X, Y], [X + 15, Y + rnd(k + i * 5) * 1.4], [X + 15, Y + 6.4], [X + 0.6, Y + 6.8]],
        1,
        { poly: true, closed: rnd(k + i) > 0.4, j: 0.6, a: 0.75 },
      );
    }
  }
  // The quay runs off both sides of the page: courses of brick that thicken and thin like the hand got bored
  function quay(a: number, b: number, s: number) {
    const top = L.gy + 17,
      n = floor((WY - top - 5) / 11);
    for (let r = 0; r < n; r++)
      for (let c = floor(a / 24); c * 24 < b; c++) {
        const k = c * 53 + r * 977 + s,
          X = c * 24 + (r % 2) * 12 + rnd(k) * 2,
          Y = top + r * 11 + rnd(k + 1);
        if (X < a - 24 || X + 20 > b) continue;
        const thick = wob(s, X / 74 + r * 0.31) + 0.5 * wob(s + 9, r / 2.3 + X / 190);
        if (rnd(k + 2) > 0.58 + thick * 0.45) continue;
        pen.seed = 50000 + ((((c + 200) * 13 + r) * 5) % 90000);
        const q: Stroke = [[X, Y], [X + 19.5, Y + rnd(k + 3) * 1.2], [X + 19.5, Y + 7.6], [X + 0.6, Y + 8]];
        if (rnd(k + 4) < 0.13) wash(q, rnd(k + 5) < 0.6 ? C.coral : C.ochre, { a: 0.5, r: 0.8, dx: 1, dy: 0.8, k: 1 });
        ink(q, 1, { poly: true, closed: rnd(k + 6) > 0.35, j: 0.6, a: 0.62 });
      }
    pen.seed = 47000 + s;
    ink([[a, L.gy + 12], [(a + b) / 2, L.gy + 13.5], [b, L.gy + 12]], 1.3, { a: 0.8, j: 1.3 }); // coping stones
    for (let x = Math.ceil(a / 46) * 46; x < b - 6; x += 46) {
      const X = x + rnd(x + s) * 14;
      if (X < b - 4)
        ink([[X, L.gy + 2], [X - 1, L.gy + 12]], 1, { a: 0.75 });
    }
  }
  function canal() {
    // one flat wash, then rows of teal pencil, edge to edge and down to the bottom of the page
    const a = xl - 24,
      b = xr + 24,
      top = waterY,
      p: Stroke = [];
    for (let i = 0; i <= 60; i++) p.push([lerp(a, b, i / 60), top + wob(77 + pen.boil * 3, i * 0.9) * 1.6]);
    // below the fold the wash dries out in three tide lines
    const deep = yw - yb,
      tide = (v: number, n: number) =>
        Array.from({ length: 73 }, (_, i): Point => {
          const x = lerp(b, a, i / 72);
          return [
            x,
            yb +
              deep * v +
              wob(610 + n, x / 210) * deep * 0.09 +
              wob(620 + n, x / 47) * 5 +
              wob(630 + n + pen.boil * 3, x / 19) * 1.3,
          ];
        });
    g.fillStyle = C.teal;
    g.globalAlpha = 1 - (1 - C.deep) ** (1 / 3);
    [0.2, 0.4, 0.62].forEach((v, n) => {
      trace(p.concat(tide(v, n)));
      g.fill();
    });
    g.globalAlpha = 1;
    for (let y = top + 5, r = 0; y < yw - 14; r++, y += 7 + min(7, r * 0.45)) {
      const dry = clamp((y - yb - 8) / (yw - yb - 22)),
        wet = 1 - dry;
      for (let x = a - rnd(r + 700) * 150, i = 0; x < b; i++) {
        const k = r * 61 + i * 7 + 900,
          l = (110 + rnd(k) * 230) * (1 - dry * 0.6);
        if (rnd(k + 1) < 0.76 * wet ** 0.9) {
          const dy = (rnd(k + 2) - 0.5) * 5;
          pen.seed = 60000 + (r * 40 + i) * 3;
          ink(
            [[x, y], [x + l * 0.3, y + dy], [x + l * 0.65, y - dy * 0.6], [x + l, y + dy * 0.4]],
            (3 + rnd(k + 3) * 1.6) * (1 - dry * 0.4),
            { c: C.teal, a: 0.46 + rnd(k + 4) * 0.24, j: 1.5 },
          );
        }
        x += l + 6 + rnd(k + 5) * 16;
      }
    }
  }
  function lamp(x: number) {
    const y = L.gy;
    wash(smooth(oval(x + 17, y - 133, 25, 22, 8), true), C.yel, { a: 0.24, r: 5, k: 1 });
    ink([[x, y], [x - 4, y - 44], [x + 5, y - 92], [x + 13, y - 116]], 3.4, { blunt: true });
    ink([[x - 9, y], [x - 5, y - 10], [x + 4, y - 11], [x + 9, y]], 2);
    ink([[x - 6, y - 52], [x + 3, y - 53]], 2);
    at(
      x + 15,
      y - 118,
      () => {
        shape([[-6, 0], [-12, -24], [12, -25], [7, 0]], 1.9, C.yel, { poly: true, dx: 2, dy: -1 });
        ink([[-15, -24], [0, -37], [15, -25]], 2.2);
        ink([[-15, -24], [15, -25]], 1.8);
        dot(0, -39, 2.4);
        ink([[0, -1], [0, -24]], 0.9);
      },
      0.16,
    );
  }
  function pillar(x: number) {
    at(
      x,
      L.gy,
      () => {
        shape(
          [[-33, 0], [-32, -60], [-34, -122], [33, -124], [33, -60], [35, 0]],
          2.3,
          null,
          { poly: true, dbl: true },
        );
        shape([[-41, -121], [-37, -132], [37, -133], [42, -123]], 2.1, C.teal, { poly: true });
        shape([[-31, -133], [-24, -150], [0, -160], [25, -150], [32, -134]], 2.1, C.teal, { dx: 3 });
        ink([[0, -160], [1, -169]], 2);
        dot(1, -171, 3.4);
        ink([[-38, -8], [0, -5], [39, -8]], 1.6);
        ink([[-39, 0], [39, 0]], 2.2);
        const sheet = (X: number, Y: number, w: number, h: number, r: number, c: string | null, fn: () => void) =>
          at(
            X,
            Y,
            () => {
              shape(
                [[-w, -h], [w, -h + 1], [w - 1, h], [w - 6, h - 1], [-w + 1, h]],
                1.5,
                c,
                { poly: true, dx: 1.6, dy: 1.4, r: 1 },
              );
              fn();
            },
            r,
          );
        sheet(-13, -91, 15, 21, -0.09, C.yel, () => {
          // guitar doodle
          const c = PUPIL;
          at(
            -1,
            6,
            () => {
              ink(oval(0, 4, 6, 6), 1.5, { closed: true, c, j: 0.4 });
              ink(oval(1, -4, 4, 4), 1.4, { closed: true, c, j: 0.4 });
              ink([[1, -6], [4, -21]], 1.9, { c });
              ink([[1, -20], [7, -20]], 1.2, { c });
              dot(0.5, 2, 1.6, c);
            },
            0.25,
          );
        });
        sheet(18, -78, 13, 17, 0.1, C.coral, () => {
          // film reel doodle
          const c = PUPIL;
          ink(oval(-1, -3, 9, 9, 10), 1.5, { closed: true, c, j: 0.5 });
          dot(-1, -3, 1.5, c);
          for (let i = 0; i < 4; i++) dot(-1 + cos(i * 1.57 + 0.5) * 5, -3 + sin(i * 1.57 + 0.5) * 5, 1.7, c);
          ink([[-2, 6], [4, 9], [10, 7]], 1.5, { c });
        });
        sheet(-15, -41, 13, 16, 0.07, C.teal, () => {
          blot([[2, -10], [-6, -6], [-7, 3], [1, 8], [6, 6], [-1, 2], [-2, -4]], C.yel);
          [[6, -6], [7, 1]].forEach(([a, b]) => {
            ink([[a - 2.4, b], [a + 2.4, b]], 1.1, { c: PUPIL });
            ink([[a, b - 2.4], [a, b + 2.4]], 1.1, { c: PUPIL });
          });
        });
        sheet(17, -36, 12, 15, -0.12, null, () => {
          ink([[-7, -6], [-3, -10], [0, -5], [3, -10], [7, -5]], 1.4);
          ink([[-7, 1], [-2, -1], [3, 2], [7, 0]], 1.2);
          ink([[-7, 7], [0, 5], [6, 8]], 1.2, { c: C.coral });
        });
        ink([[-30, -112], [-22, -115], [-14, -111], [-5, -115]], 1.1, { a: 0.7 });
      },
      0.045,
    );
  }
  function scenery() {
    const { b0, b1, gy, st0, st1 } = L;
    const wr = L.bridge ? b0 : xr + 24; // where the near stretch of wall ends
    stars();
    skyline();
    pen.seed = 100;
    tower(L.dom);
    pen.seed = 300;
    L.gab.forEach(([x, w, h, l], i) => gable(x, w, h, l, i ? C.ochre : C.coral, i));
    // the wall under the street, all the way out to both edges
    const patch = (a: number, b: number, y0: number, y1: number, c: string, ang: number) =>
      scribble(
        [[a + 8, gy + y0], [b, gy + y0 - 3], [b - 10, gy + y1 - 6], [a, gy + y1]],
        c,
        { ang, a: 0.42, w: 3, gap: 5.6 },
      );
    pen.seed = 480;
    canal();
    quay(xl - 24, wr, 11);
    if (L.bridge) quay(b1, xr + 24, 23);
    pen.seed = 500;
    if (L.bridge) {
      patch(st1 + 4, L.door - 64, 18, 60, C.ochre, 0.5);
      patch(L.door + 62, b0 - 14, 18, 44, C.coral, 2.4);
      patch(b1 + 16, b1 + 82, 60, 112, C.ochre, 0.6);
    }
    for (let c = floor(xl / 210) - 1; c * 210 < xr; c++) {
      const x = c * 210 + 34 + rnd(c + 80) * 60,
        w = 54 + rnd(c + 90) * 40,
        y = 24 + rnd(c + 95) * 46;
      if (x + w < st0 - 12 || x > b1 + 100) {
        pen.seed = 520 + (c + 30) * 4;
        patch(x, x + w, y, y + 44, c % 2 ? C.coral : C.ochre, c % 2 ? 2.4 : 0.55);
      }
    }
    // bridge
    if (L.bridge) {
      const m = (b0 + b1) / 2,
        hw = (b1 - b0) * 0.34,
        top = gy - L.rise + 36,
        bot = WY + 18;
      const arch = (e: number) =>
        Array.from({ length: 17 }, (_, i): Point => {
          const a = PI + (i / 16) * PI;
          return [m + cos(a) * (hw + e), bot + sin(a) * (bot - top + e)];
        });

      // Through the bridge arch: vaulted brickwork, hanging lantern, distant canal quay & moored punt
      pen.seed = 590;
      g.save();
      trace(arch(0));
      g.clip();

      // Recessed inner tunnel vault wall (gives depth on the left/top curve)
      const innerArch = Array.from({ length: 17 }, (_, i): Point => {
        const a = PI + (i / 16) * PI;
        return [m + 18 + cos(a) * (hw - 20), bot + sin(a) * (bot - top - 24)];
      });
      const vaultBand = arch(2).concat(innerArch.slice().reverse());
      wash(vaultBand, C.storm, { a: C.light ? 0.16 : 0.24, dx: 0, dy: 0, k: 1, r: 0.4 });
      ink(innerArch, 1.4, { a: 0.52 });
      // Vault ribs connecting outer arch to inner tunnel opening
      for (let i = 1; i < 16; i += 2) {
        const a = PI + (i / 16) * PI;
        ink(
          [
            [m + cos(a) * hw, bot + sin(a) * (bot - top)],
            [m + 18 + cos(a) * (hw - 20), bot + sin(a) * (bot - top - 24)],
          ],
          1.0,
          { a: 0.42 },
        );
      }

      // Distant canal bank, gables, and glowing wharf cellar glimpsed through the tunnel
      const farQuayY = bot - 34;
      const farWaterY = bot - 18;
      pen.alpha = C.far * 0.85;
      // Distant stepped gable & twin canal house silhouettes
      ink(
        [
          [m - 52, farQuayY - 12],
          [m - 52, farQuayY - 62],
          [m - 44, farQuayY - 62],
          [m - 44, farQuayY - 72],
          [m - 34, farQuayY - 72],
          [m - 34, farQuayY - 82],
          [m - 22, farQuayY - 82],
          [m - 22, farQuayY - 72],
          [m - 12, farQuayY - 72],
          [m - 12, farQuayY - 62],
          [m - 4, farQuayY - 62],
          [m - 4, farQuayY - 12],
        ],
        1.1,
        { poly: true },
      );
      ink(
        [
          [m - 2, farQuayY - 12],
          [m - 2, farQuayY - 56],
          [m + 22, farQuayY - 78],
          [m + 46, farQuayY - 56],
          [m + 46, farQuayY - 12],
        ],
        1.1,
        { poly: true },
      );
      // Warm tiny upstairs window + distant wharf cellar arch
      const farWin: Stroke = [
        [m - 34, farQuayY - 54],
        [m - 22, farQuayY - 54],
        [m - 22, farQuayY - 40],
        [m - 34, farQuayY - 40],
      ];
      pen.alpha = 0.72;
      wash(farWin, C.yel, { r: 0.4, dx: 0.5, dy: 0, k: 1 });
      pen.alpha = C.far * 0.85;
      ink(farWin, 0.9, { poly: true, closed: true });
      // Distant quay wall & tiny glowing cellar door
      ink([[m - hw, farQuayY - 12], [m + hw, farQuayY - 12]], 1.2);
      ink([[m - hw, farWaterY], [m + hw, farWaterY]], 1.3);
      const miniDoor: Stroke = [
        [m + 14, farWaterY],
        [m + 14, farWaterY - 11],
        [m + 22, farWaterY - 17],
        [m + 30, farWaterY - 11],
        [m + 30, farWaterY],
      ];
      pen.alpha = 0.65;
      wash(miniDoor, C.yel, { r: 0.4, dx: 0.4, dy: 0, k: 1 });
      pen.alpha = C.far * 0.9;
      ink(miniDoor, 1.0);
      pen.alpha = 1;

      // Soft canal water continuing under the arch
      wash(
        [
          [m - hw, farWaterY],
          [m + hw, farWaterY],
          [m + hw, bot + 4],
          [m - hw, bot + 4],
        ],
        C.teal,
        { a: C.light ? 0.24 : 0.16, dx: 0, dy: 0, k: 1, r: 0.4 },
      );
      for (let i = 0; i < 4; i++) {
        const wy = lerp(farWaterY + 5, bot - 4, i / 3);
        const spanW = lerp(52, 86, i / 3);
        ink(
          [
            [m - spanW + i * 6, wy],
            [m, wy + (i % 2 ? 1.5 : -1.2)],
            [m + spanW - i * 4, wy + 0.8],
          ],
          1.0,
          { c: C.teal, a: 0.55 },
        );
      }

      // Little moored wooden punt tucked against the far-right pier wall
      const boatX = m + 42;
      const boatY = bot - 10;
      shape(
        [
          [boatX - 24, boatY - 5],
          [boatX + 22, boatY - 6],
          [boatX + 16, boatY + 2],
          [boatX - 18, boatY + 2],
        ],
        1.3,
        C.ochre,
        { a: 0.82, dx: 0.5, dy: 0.4, k: 1 },
      );
      ink([[boatX - 6, boatY - 5], [boatX - 6, boatY + 1]], 0.9, { a: 0.7 });
      ink([[boatX + 6, boatY - 5], [boatX + 6, boatY + 1]], 0.9, { a: 0.7 });
      // Mooring rope to an iron ring on the inner right wall
      ink([[boatX + 21, boatY - 5], [boatX + 34, boatY - 2], [m + hw - 14, boatY - 12]], 0.9, { a: 0.65 });
      ink(oval(m + hw - 14, boatY - 13, 3.2, 3.2, 7), 1.1, { closed: true, a: 0.75 });

      // Small hanging bridge lantern tucked under the keystone with a soft golden glow
      const lanX = m + 8;
      const lanY = top + 36;
      wash(oval(lanX, lanY + 6, 17, 15, 10), C.yel, {
        a: C.light ? 0.24 : 0.18,
        dx: 0,
        dy: 0,
        k: 1,
        r: 0.6,
      });
      ink([[lanX, top + 14], [lanX, lanY - 4]], 1.2, { a: 0.8 });
      shape(
        [
          [lanX - 5, lanY],
          [lanX + 5, lanY],
          [lanX + 3.5, lanY + 10],
          [lanX - 3.5, lanY + 10],
        ],
        1.2,
        C.yel,
        { a: 0.92, dx: 0.3, dy: 0.3, k: 1 },
      );
      ink([[lanX - 7, lanY], [lanX, lanY - 5], [lanX + 7, lanY]], 1.3, { poly: true });
      // Warm shimmer directly under the lantern on the tunnel water
      for (let i = 0; i < 3; i++) {
        const ry = farWaterY + 6 + i * 5;
        const rw = 10 - i * 2;
        ink([[lanX - rw, ry], [lanX + rw, ry + 0.6]], 1.5, { c: C.yel, a: 0.45 - i * 0.1 });
      }

      // Trailing ivy wisps along the left inner arch stone
      for (let i = 0; i < 3; i++) {
        const ix = m - hw + 22 + i * 16;
        const iy = top + 46 - i * 11;
        ink(
          [[ix, iy], [ix - 3, iy + 11], [ix + 2, iy + 22], [ix - 2, iy + 30 - i * 4]],
          1.1,
          { c: C.teal, a: 0.72, j: 0.5 },
        );
        dot(ix - 3, iy + 12, 1.9, C.teal, 0.75);
        dot(ix + 2, iy + 21, 1.8, C.teal, 0.75);
      }

      g.restore();

      const span = roadline(b0, b1).concat([[b1, bot]], arch(0).reverse(), [[b0, bot]]);
      g.fillStyle = C.paper;
      trace(span);
      g.fill();
      scribble(
        roadline(b0 + 14, m - 8, 13, 12).concat(arch(17).slice(0, 8).reverse(), [[b0 + 10, bot - 30]]),
        C.coral,
        { ang: -0.95, gap: 6.2, w: 3.2, a: 0.74 },
      );
      scribble(roadline(m + 40, b1 - 20, 14, 12).concat([[b1 - 20, bot - 70]], arch(18).slice(11).reverse()), C.coral, {
        ang: -0.95,
        gap: 7.4,
        w: 3,
        a: 0.6,
      });
      ink(arch(0), 2.5);
      ink(arch(13), 1.5);
      for (let i = 0; i <= 16; i++) {
        const a = PI + (i / 16) * PI,
          e = i === 8 ? 18 : 13;
        ink(
          [[m + cos(a) * hw, bot + sin(a) * (bot - top)], [m + cos(a) * (hw + e), bot + sin(a) * (bot - top + e)]],
          1.2,
        );
      }
      bricks(b0 + 12, gy + 34, 5, 31);
      bricks(b1 - 62, gy + 44, 5, 37);
      ink([[b0, gy + 5], [b0 - 1, bot]], 1.8);
      ink([[b1, gy + 5], [b1 + 2, bot]], 1.8);
    }
    // the railing the cat likes
    pen.seed = 640;
    const r0 = L.rail[0],
      r1 = min(L.rail[1], xr + 30),
      posts = Math.round((r1 - r0) / 34);
    ink(roadline(r0, r1, -30), 1.9);
    ink(roadline(r0, r1, -16), 0.9, { a: 0.7 });
    for (let i = 0; i <= posts; i++) {
      const x = lerp(r0, r1, i / posts);
      ink([[x, road(x)], [x + (rnd(i) - 0.5) * 4, road(x) - 31]], i % posts ? 1.2 : 2.6);
      if (!(i % posts)) dot(x, road(x) - 34, 3.6);
    }
    // one long line for the whole street
    pen.seed = 700;
    ink(roadline(xl - 20, xr + 20, 0, 90), 2.9, { raw: true });
    ink(roadline(xl - 20, xr + 20, 5, 90), 1.2, { raw: true, j: 1.5, a: 0.7 });
    lamp(L.lamp);
    pillar(L.pillar);
    // steps down
    pen.seed = 900;
    const n = 7,
      tw = (st1 - st0) / n,
      th = (WY - gy) / n,
      s: Stroke = [[st0, gy]];
    for (let i = 0; i < n; i++) s.push([st0 + tw * (i + 1), gy + th * i], [st0 + tw * (i + 1), gy + th * (i + 1)]);
    const flight = s.concat([[st0 - 2, WY]]);
    g.fillStyle = C.paper;
    trace(flight);
    g.fill();
    scribble(
      [[st0 + 6, gy + 44], [st0 + tw * 4, WY - 26], [st0 + tw * 5, WY - 4], [st0 + 4, WY - 6]],
      C.ochre,
      { ang: -0.6, a: 0.55, w: 3, gap: 6 },
    );
    ink(s, 2.3, { poly: true, j: 0.9 });
    ink(s.map(([x, y]) => [x - 1, y + 4]), 0.8, { poly: true, j: 1.4, a: 0.55 });
    ink([[st0 - 1, gy + 4], [st0 - 3, WY]], 1.6);
    // cellar door
    pen.seed = 1000;
    const d = doorway();
    g.fillStyle = C.paper;
    trace(doorway(12));
    g.fill();
    wash(d, C.yel, { k: 1.02, dx: 2, dy: -1, r: 3, a: 1 });
    ink(d, 2.6, { raw: true });
    ink(doorway(12), 1.5, { raw: true });
    for (let i = 0; i <= 8; i++) {
      const a = PI + (i / 8) * PI,
        y = WY - 60;
      ink([[L.door + cos(a) * 41, y + sin(a) * 43], [L.door + cos(a) * 53, y + sin(a) * 55]], 1.2);
    }
    shape(
      [
        [L.door + 41, WY], [L.door + 41, WY - 62], [L.door + 50, WY - 78], [L.door + 64, WY - 68],
        [L.door + 64, WY + 5],
      ],
      1.9,
      C.coral,
      { poly: true },
    ); // the door itself, flung open
    ink([[L.door + 52, WY - 72], [L.door + 53, WY]], 0.9);
    dot(L.door + 46, WY - 32, 2);
    // wharf: a stone ledge with light spilled on it
    wash(
      smooth([[L.door - 40, WY + 1], [L.door + 40, WY], [L.door + 66, WY + 15], [L.door - 72, WY + 16]], true),
      C.yel,
      { r: 3, k: 1, a: 0.92 },
    );
    const w0 = xl - 24,
      w1 = L.bridge ? b0 + 4 : xr + 24;
    ink([[w0, WY], [st0, WY + 1], [L.door, WY], [w1, WY + 1]], 2.5);
    ink([[w0 + 6, WY + 17], [L.door, WY + 18], [w1, WY + 17]], 1.9);
    for (let x = w0 + 34, i = 0; x < w1 - 8; x += 40 + rnd(i + 60) * 32, i++)
      ink([[x, WY + 2], [x - 1.5, WY + 16]], 1.1);
    if (L.bridge) {
      ink([[b1 + 2, WY + 1], [(b1 + xr) / 2, WY], [xr + 24, WY + 1]], 2.5);
      ink([[b1 + 2, WY + 17], [(b1 + xr) / 2, WY + 18], [xr + 24, WY + 17]], 1.9);
      for (let x = b1 + 40, i = 0; x < xr + 20; x += 40 + rnd(i + 160) * 32, i++)
        ink([[x, WY + 2], [x - 1.5, WY + 16]], 1.1);
    }
    // moon
    pen.seed = 1400;
    const mx = L.moon[0],
      my = L.moon[1] + yt * 0.35;
    shape(
      [
        [mx + 9, my - 25], [mx - 12, my - 20], [mx - 21, my], [mx - 11, my + 20], [mx + 10, my + 25],
        [mx - 1, my + 11], [mx - 4, my - 2], [mx, my - 14],
      ],
      1.9,
      C.yel,
      { dx: 3, dy: -2 },
    );
  }

  return { scenery, sails };
}
