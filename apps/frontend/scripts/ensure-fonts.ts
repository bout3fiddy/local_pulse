import { mkdir, copyFile, stat } from "node:fs/promises";
import path from "node:path";

type FontCopySpec = {
  srcRel: string;
  destFilename: string;
};

async function fileExists(filePath: string): Promise<boolean> {
  try {
    const info = await stat(filePath);
    return info.isFile();
  } catch {
    return false;
  }
}

async function copyFont({
  srcRel,
  destFilename,
  destDir,
}: FontCopySpec & { destDir: string }): Promise<void> {
  const srcAbs = path.resolve(process.cwd(), srcRel);
  const destAbs = path.resolve(destDir, destFilename);

  if (!(await fileExists(srcAbs))) {
    throw new Error(`Missing font source file: ${srcRel}`);
  }

  await copyFile(srcAbs, destAbs);
  // Keep output intentionally short (deploy logs should stay readable).
  console.log(`fonts: ${destFilename}`);
}

async function main(): Promise<void> {
  const publicFontsDir = path.resolve(process.cwd(), "public", "fonts");
  await mkdir(publicFontsDir, { recursive: true });

  const fonts: FontCopySpec[] = [
    // Geist Mono (from the Vercel-maintained `geist` package).
    {
      srcRel: "node_modules/geist/dist/fonts/geist-mono/GeistMono-Regular.woff2",
      destFilename: "GeistMono-Regular.woff2",
    },
    {
      srcRel: "node_modules/geist/dist/fonts/geist-mono/GeistMono-Bold.woff2",
      destFilename: "GeistMono-Bold.woff2",
    },
    // Chivo (from the Google Fonts mirror `@fontsource/chivo`).
    // Use the latin subset to keep assets small; add more subsets if needed.
    {
      srcRel: "node_modules/@fontsource/chivo/files/chivo-latin-400-normal.woff2",
      destFilename: "Chivo-Regular.woff2",
    },
    {
      srcRel: "node_modules/@fontsource/chivo/files/chivo-latin-600-normal.woff2",
      destFilename: "Chivo-SemiBold.woff2",
    },
  ];

  for (const font of fonts) {
    await copyFont({ ...font, destDir: publicFontsDir });
  }
}

main().catch((err) => {
  console.error(`ensure-fonts failed: ${String(err)}`);
  process.exit(1);
});
