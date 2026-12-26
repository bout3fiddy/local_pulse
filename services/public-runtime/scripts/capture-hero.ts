/**
 * Photograph the Utrecht hero at exact seconds, in headless Chrome, and lay the frames out on one contact sheet.
 *
 *   bun run hero:capture --out /tmp/hero                          every beat of the raincloud story, both layouts
 *   bun run hero:capture --out /tmp/hero --beats poof,pet@0.5     some beats (halfway in, or at a given progress)
 *   bun run hero:capture --out /tmp/hero --at 9,9.2,9.4           seconds on the hero's own clock (9 is the opening frame)
 *
 * Also: --size 1440x900,390x844  --theme light  --clip x,y,w,h (page pixels)  --url http://localhost:3000
 */
import { mkdir, mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { parseArgs } from 'node:util';
import sharp from 'sharp';
import { createServer } from 'vite';
import { raincloudStory } from '../src/pages/catalog/utrecht/acts/raincloudStory';
import { createStage } from '../src/pages/catalog/utrecht/stage';
import { OPENING } from '../src/pages/catalog/utrecht/timeline';

const CHROME =
  process.env.CHROME_PATH ??
  (process.platform === 'darwin' ? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' : 'google-chrome');

const { values: args } = parseArgs({
  options: {
    out: { type: 'string' },
    at: { type: 'string' },
    beats: { type: 'string' },
    size: { type: 'string', default: '1440x900,390x844' },
    theme: { type: 'string', default: 'dark' },
    clip: { type: 'string' },
    url: { type: 'string' },
  },
});
if (!args.out) throw new Error('Say where the frames should go: --out /tmp/hero');
const out = resolve(args.out);

interface Shot {
  name: string;
  t: number;
}

function shotList(width: number, height: number): Shot[] {
  if (args.at) return args.at.split(',').map((t) => ({ name: `t${t}`, t: Number(t) }));
  const { script, showtime } = raincloudStory(createStage(width, height, height));
  const cues = args.beats?.split(',') ?? script.names;
  return cues.map((cue) => {
    const [name, u = '0.5'] = cue.split('@');
    const beat = script.names.find((candidate) => candidate === name);
    if (!beat) throw new Error(`No beat called "${name}". Try: ${script.names.join(', ')}`);
    return { name: cue, t: showtime(script.when(beat, Number(u))) };
  });
}

/** Just enough of the DevTools protocol. */
async function launch() {
  const profile = await mkdtemp(join(tmpdir(), 'hero-chrome-'));
  const chrome = Bun.spawn(
    [CHROME, '--headless=new', '--remote-debugging-port=0', `--user-data-dir=${profile}`, '--no-first-run', '--hide-scrollbars', 'about:blank'],
    { stdout: 'ignore', stderr: 'pipe' },
  );
  let log = '';
  let endpoint: string | undefined;
  const decoder = new TextDecoder();
  for await (const chunk of chrome.stderr) {
    log += decoder.decode(chunk);
    endpoint = /ws:\/\/[^\s]+/.exec(log)?.[0];
    if (endpoint) break;
  }
  if (!endpoint) throw new Error(`Chrome did not start (${CHROME}). Set CHROME_PATH. It said:\n${log}`);
  const targets = await fetch(`http://${new URL(endpoint).host}/json`).then((r) => r.json());
  const socket = new WebSocket(targets.find((target: { type: string }) => target.type === 'page').webSocketDebuggerUrl);
  await new Promise((done) => socket.addEventListener('open', done, { once: true }));

  let id = 0;
  const pending = new Map<number, { resolve: (value: any) => void; reject: (error: Error) => void }>();
  socket.addEventListener('message', ({ data }) => {
    const { id: reply, result, error } = JSON.parse(String(data));
    const call = pending.get(reply);
    pending.delete(reply);
    if (error) call?.reject(new Error(error.message));
    else call?.resolve(result);
  });
  const send = (method: string, params = {}) =>
    new Promise<any>((resolve, reject) => {
      pending.set(++id, { resolve, reject });
      socket.send(JSON.stringify({ id, method, params }));
    });
  const run = async (expression: string) => {
    const { result, exceptionDetails } = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
    if (exceptionDetails) throw new Error(exceptionDetails.exception?.description ?? exceptionDetails.text);
    return result.value;
  };
  const close = async () => {
    socket.close();
    chrome.kill();
    await chrome.exited;
    await rm(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 });
  };
  return { send, run, close };
}

async function contactSheet(frames: { name: string; png: Buffer }[], columns: number, cell: number, file: string) {
  const { width = 1, height = 1 } = await sharp(frames[0].png).metadata();
  const h = Math.round((cell * height) / width);
  const tiles = await Promise.all(
    frames.map(async ({ name, png }, i) => {
      const label = Buffer.from(
        `<svg width="${cell}" height="26"><rect width="100%" height="100%" fill="#000"/><text x="8" y="18" font-family="monospace" font-size="15" fill="#fff">${name}</text></svg>`,
      );
      const input = await sharp(png).resize(cell, h).composite([{ input: label, left: 0, top: h - 26 }]).png().toBuffer();
      return { input, left: (i % columns) * (cell + 6), top: Math.floor(i / columns) * (h + 6) };
    }),
  );
  await sharp({
    create: { width: columns * (cell + 6), height: Math.ceil(frames.length / columns) * (h + 6), channels: 3, background: '#555' },
  })
    .composite(tiles)
    .png()
    .toFile(file);
}

await mkdir(out, { recursive: true });
const server = args.url ? null : await createServer({ logLevel: 'silent', server: { port: 0, host: '127.0.0.1' } });
await server?.listen();
const url = args.url ?? server?.resolvedUrls?.local[0];
const { send, run, close } = await launch();
try {
  await send('Page.enable');
  // The hero reads its clock from performance.now(), so stopping that stops the scene on any second we like.
  await send('Page.addScriptToEvaluateOnNewDocument', {
    source: `localStorage.setItem('lp-theme', ${JSON.stringify(args.theme)}); window.__hero = 0; performance.now = () => window.__hero;`,
  });
  for (const size of args.size.split(',')) {
    const [width, height] = size.split('x').map(Number);
    await send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: width < 700 ? 2 : 1, mobile: width < 700 });
    await send('Page.navigate', { url });
    await run(`new Promise((done) => { const wait = () => document.querySelector('.utrecht-hero-canvas')?.width > 300 ? setTimeout(done, 900) : setTimeout(wait, 100); wait(); })`);
    const clip = args.clip?.split(',').map(Number);
    const frames = [];
    for (const { name, t } of shotList(width, height)) {
      await run(`window.__hero = ${(t - OPENING) * 1000}; new Promise((done) => setTimeout(done, 140))`);
      const { data } = await send('Page.captureScreenshot', clip && { clip: { x: clip[0], y: clip[1], width: clip[2], height: clip[3], scale: 2 } });
      const png = Buffer.from(data, 'base64');
      await Bun.write(join(out, `${size}-${String(frames.length).padStart(2, '0')}-${name}.png`), png);
      frames.push({ name: `${name}  t=${t.toFixed(2)}`, png });
    }
    const upright = (clip ? clip[2] / clip[3] : width / height) < 0.9;
    await contactSheet(frames, Math.min(frames.length, upright ? 5 : 3), upright ? 390 : 640, join(out, `sheet-${size}.png`));
  }
  console.log(`Frames and contact sheets are in ${out}`);
} finally {
  await close();
  await server?.close();
}
