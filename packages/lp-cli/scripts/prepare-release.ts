#!/usr/bin/env bun
/**
 * Build a self-contained npm publish staging directory for `@localpulse/cli`.
 *
 * Why: this package's `src/` depends on `@localpulse/api-contracts` as a
 * workspace package. Workspace packages are not published to npm, so a raw
 * `npm publish` from `packages/lp-cli/` produces a tarball with an
 * unresolvable dependency. This script bundles `api-contracts` (and any
 * other workspace-only code) into a single ESM file via `bun build`, then
 * writes a synthesized `package.json` with no workspace deps.
 *
 * The committed `package.json` keeps `bin: ./src/index.ts` so the in-repo
 * dev workflow (bun link, direct `bun run src/index.ts`) is unchanged.
 */
import { mkdir, rm, writeFile, copyFile, access } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const PACKAGE_ROOT = join(__dirname, "..");
const STAGING_DIR = join(PACKAGE_ROOT, "dist", "release");
const ENTRY = join(PACKAGE_ROOT, "src", "index.ts");
const BUNDLE_NAME = "localpulse.js";

async function fileExists(path: string): Promise<boolean> {
  try {
    await access(path);
    return true;
  } catch {
    return false;
  }
}

async function main() {
  await rm(STAGING_DIR, { recursive: true, force: true });
  await mkdir(STAGING_DIR, { recursive: true });

  const buildResult = await Bun.build({
    entrypoints: [ENTRY],
    outdir: STAGING_DIR,
    naming: BUNDLE_NAME,
    target: "bun",
    format: "esm",
    external: ["zod"],
    minify: false,
  });

  if (!buildResult.success) {
    for (const log of buildResult.logs) console.error(log);
    throw new Error("bun build failed");
  }

  const bundlePath = join(STAGING_DIR, BUNDLE_NAME);
  const sourcePackageJson = await Bun.file(join(PACKAGE_ROOT, "package.json")).json();
  const apiContractsPackageJson = await Bun.file(
    join(PACKAGE_ROOT, "..", "..", "libs", "api-contracts", "package.json"),
  ).json();

  const zodRange = apiContractsPackageJson.dependencies?.zod;
  if (!zodRange) {
    throw new Error("Expected @localpulse/api-contracts to declare a zod dependency");
  }

  const publishManifest = {
    name: sourcePackageJson.name,
    version: sourcePackageJson.version,
    description: sourcePackageJson.description,
    license: sourcePackageJson.license,
    type: "module",
    bin: { localpulse: `./${BUNDLE_NAME}` },
    files: [BUNDLE_NAME, "README.md"],
    dependencies: { zod: zodRange },
    publishConfig: { access: "public" },
  };

  await writeFile(
    join(STAGING_DIR, "package.json"),
    `${JSON.stringify(publishManifest, null, 2)}\n`,
  );

  const readmeSrc = join(PACKAGE_ROOT, "README.md");
  if (await fileExists(readmeSrc)) {
    await copyFile(readmeSrc, join(STAGING_DIR, "README.md"));
  }

  console.log(`Release staging prepared at: ${STAGING_DIR}`);
  console.log(`Bundle: ${bundlePath}`);
  console.log("Publish with: (cd dist/release && npm publish)");
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
