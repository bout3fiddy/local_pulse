/**
 * Generate raster PWA icons from public/favicon.svg.
 * One-shot: run after the SVG changes, commit the resulting PNGs.
 *
 *   cd services/public-runtime && bun run icons:generate
 */
import sharp from "sharp";
import { readFileSync } from "node:fs";
import { resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = dirname(__filename);

const PUBLIC_DIR = resolve(__dirname, "../public");
const SVG_PATH = resolve(PUBLIC_DIR, "favicon.svg");
const PAPER = "#fffaf5";

const svg = readFileSync(SVG_PATH);

async function pngFromSvg(
  size: number,
  outName: string,
  opts: { padPct?: number; bg?: string } = {},
): Promise<void> {
  const { padPct = 0, bg = PAPER } = opts;
  const inner = Math.round(size * (1 - padPct * 2));
  const offset = Math.round((size - inner) / 2);
  const innerPng = await sharp(svg, { density: 384 })
    .resize(inner, inner, {
      fit: "contain",
      background: { r: 0, g: 0, b: 0, alpha: 0 },
    })
    .png()
    .toBuffer();
  await sharp({
    create: { width: size, height: size, channels: 4, background: bg },
  })
    .composite([{ input: innerPng, left: offset, top: offset }])
    .png()
    .toFile(resolve(PUBLIC_DIR, outName));
  // eslint-disable-next-line no-console
  console.log(
    `  · ${outName} (${size}x${size}${padPct ? `, ${Math.round(padPct * 100)}% padding` : ""})`,
  );
}

async function main(): Promise<void> {
  // eslint-disable-next-line no-console
  console.log("generating PWA icons from public/favicon.svg ...");
  await Promise.all([
    pngFromSvg(180, "apple-touch-icon.png"),
    pngFromSvg(192, "icon-192.png"),
    pngFromSvg(512, "icon-512.png"),
    pngFromSvg(512, "icon-maskable.png", { padPct: 0.1 }),
  ]);
  // eslint-disable-next-line no-console
  console.log("done.");
}

await main();
