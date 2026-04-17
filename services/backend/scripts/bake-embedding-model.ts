#!/usr/bin/env bun
/**
 * Pre-downloads the sentence-transformers MiniLM ONNX model into the
 * local HuggingFace cache. Invoked at image-build time so the first
 * search query doesn't cold-boot a HuggingFace fetch from Railway.
 *
 * Runs against @xenova/transformers directly (no separate HF CLI).
 */

import { env, pipeline } from "@xenova/transformers";

const MODEL_ID = "Xenova/paraphrase-multilingual-MiniLM-L12-v2";

async function main(): Promise<void> {
  env.allowLocalModels = true;
  env.allowRemoteModels = true;
  env.cacheDir = process.env.TRANSFORMERS_CACHE ?? "/app/.cache/huggingface";
  env.localModelPath = env.cacheDir;

  console.log(`[bake-model] downloading ${MODEL_ID} → ${env.cacheDir}`);
  await pipeline("feature-extraction", MODEL_ID, {
    quantized: false,
    progress_callback: (progress: { status?: string; file?: string }) => {
      if (progress.status === "done" && progress.file) {
        console.log(`[bake-model] cached ${progress.file}`);
      }
    },
  });
  console.log("[bake-model] done");
}

main().catch((err: unknown) => {
  console.error("[bake-model] failed:", err);
  process.exit(1);
});
