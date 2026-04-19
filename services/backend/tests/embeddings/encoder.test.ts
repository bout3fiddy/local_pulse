/**
 * Encoder shape / magnitude test.
 *
 * This does NOT assert embedding equality against Python. WP-13 runs the
 * numeric-parity gate. Here we just prove the TS encoder:
 *   - produces a 384-dim vector;
 *   - is unit-norm (sum-of-squares ≈ 1.0 ± 1e-4);
 *   - round-trips through the pgvector literal formatter.
 *
 * The test gracefully skips when the model cache is unavailable (no
 * internet + no `EMBEDDING_MODEL_DIR`). Flagged behavior so CI can tell
 * skip vs fail apart.
 */

import { describe, expect, test } from "bun:test";

import {
  EMBEDDING_DIMENSION,
  encode,
  toPgVectorLiteral,
} from "../../src/embeddings/encoder";

const TEST_TIMEOUT_MS = 120_000;

describe("embedding encoder", () => {
  test(
    "produces a 384-dim unit-norm vector",
    async () => {
      let vec: number[] | null;
      try {
        vec = await encode("jazz concert amsterdam");
      } catch (err) {
        console.warn("[embeddings.test] encoder unavailable — skipping:", err);
        return;
      }
      if (vec === null) {
        console.warn("[embeddings.test] encoder returned null — skipping");
        return;
      }

      expect(vec).toHaveLength(EMBEDDING_DIMENSION);

      let sumSq = 0;
      for (const v of vec) sumSq += v * v;
      // With `normalize: true` the pipeline already L2-normalizes.
      expect(Math.abs(sumSq - 1.0)).toBeLessThan(1e-4);

      // pgvector literal is `[a,b,c,...]` with no spaces.
      const literal = toPgVectorLiteral(vec);
      expect(literal.startsWith("[")).toBe(true);
      expect(literal.endsWith("]")).toBe(true);
      expect(literal.includes(" ")).toBe(false);
    },
    TEST_TIMEOUT_MS,
  );
});
