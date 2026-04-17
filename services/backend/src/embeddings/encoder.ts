/**
 * Query embedding encoder (384-dim, mean-pooled + L2-normalized).
 *
 * Uses `@xenova/transformers` to run
 * `Xenova/paraphrase-multilingual-MiniLM-L12-v2` in-process via the
 * bundled ONNX runtime. Equivalent to the Python `_OnnxEncoder` path in
 * `src/local_pulse/shared/embedding_service.py`, minus the batch API.
 *
 * Boot: call `initEncoder()` from `server.ts` to warm the model. The
 * promise is cached so repeat callers share the same initialization.
 *
 * `encode()` returns `null` when the backend is unavailable (model load
 * error). The search path falls back to BM25 + trigram only, mirroring
 * `SearchService._compute_query_embedding`.
 *
 * Notes on Bun compatibility:
 *   - `@xenova/transformers` (v2) is ESM and runs on Bun. If a future
 *     upgrade to v3 breaks (WebGPU deps / node-addon coupling), surface
 *     the error via `initEncoder()` rejection and let callers fall back
 *     to BM25-only. Do NOT fabricate random embeddings.
 */

import { toVectorLiteral } from "../db/pgvector";

const MODEL_NAME = "Xenova/paraphrase-multilingual-MiniLM-L12-v2";
const MAX_SEQ_LENGTH = 128;
const EMBEDDING_DIM = 384;

export type EncodeFn = (text: string) => Promise<number[] | null>;

interface EncoderState {
  ready: Promise<void> | null;
  encode: EncodeFn;
  available: boolean;
}

const state: EncoderState = {
  ready: null,
  encode: async () => null,
  available: false,
};

async function loadTransformers(): Promise<void> {
  // Dynamic import so typecheck / tests without the model cache don't pay
  // the cold-start cost. The module exports `pipeline`, `env`.
  //
  // NB: `@xenova/transformers` v2 stores its HF cache under
  // `~/.cache/huggingface/transformers` by default; the `EMBEDDING_MODEL_DIR`
  // env var below overrides that.
  type HFEnv = {
    cacheDir?: string;
    localModelPath?: string;
    allowRemoteModels?: boolean;
    allowLocalModels?: boolean;
  };
  const mod = (await import("@xenova/transformers")) as unknown as {
    env: HFEnv;
    pipeline: (
      task: string,
      model: string,
      opts?: { quantized?: boolean },
    ) => Promise<(
      input: string,
      opts: { pooling: "mean" | "cls" | "none"; normalize: boolean },
    ) => Promise<{ data: Float32Array }>>;
  };

  const cacheDir = process.env.EMBEDDING_MODEL_DIR;
  if (cacheDir) {
    mod.env.cacheDir = cacheDir;
    mod.env.localModelPath = cacheDir;
  }
  // Allow remote model download in dev; production images should pre-bake
  // the model under `EMBEDDING_MODEL_DIR` (see WP-13).
  mod.env.allowRemoteModels = process.env.ALLOW_REMOTE_MODELS !== "false";
  mod.env.allowLocalModels = true;

  const extractor = await mod.pipeline("feature-extraction", MODEL_NAME, {
    quantized: false,
  });

  state.encode = async (text: string): Promise<number[] | null> => {
    const output = await extractor(text, {
      pooling: "mean",
      normalize: true,
    });
    const data = output.data;
    if (data.length !== EMBEDDING_DIM) {
      throw new Error(
        `Expected ${EMBEDDING_DIM}-dim embedding, got ${data.length}`,
      );
    }
    return Array.from(data);
  };
  state.available = true;
}

/** Warm the encoder. Safe to call more than once — subsequent calls await the same promise. */
export function initEncoder(): Promise<void> {
  if (state.ready === null) {
    state.ready = loadTransformers().catch((err) => {
      // Leave the cached promise rejected so callers of `encode()` can
      // detect the failure and fall back to BM25-only.
      state.available = false;
      // Reset so later callers may retry (e.g., on model re-download).
      state.ready = null;
      throw err;
    });
  }
  return state.ready;
}

export function isEncoderAvailable(): boolean {
  return state.available;
}

/** Encode a text string or return null when the backend is unavailable. */
export async function encode(text: string): Promise<number[] | null> {
  if (!text) return null;
  if (state.ready === null) {
    try {
      await initEncoder();
    } catch (err) {
      console.warn("[embeddings] encoder init failed:", err);
      return null;
    }
  } else {
    try {
      await state.ready;
    } catch {
      return null;
    }
  }
  try {
    return await state.encode(text);
  } catch (err) {
    console.warn("[embeddings] encode failed:", err);
    return null;
  }
}

/** Format an embedding as a pgvector literal (`[a,b,c]`). */
export function toPgVectorLiteral(vector: readonly number[]): string {
  return toVectorLiteral(vector);
}

export const EMBEDDING_DIMENSION = EMBEDDING_DIM;
export const EMBEDDING_MAX_SEQ_LENGTH = MAX_SEQ_LENGTH;
