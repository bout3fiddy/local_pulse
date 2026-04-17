/**
 * pgvector helpers.
 *
 * We do not register a custom type adapter in postgres.js. Instead callers
 * format vector parameters as a string literal `[a,b,c]` and cast them on the
 * SQL side with `::vector`. This matches the convention used by the Python
 * codebase and avoids a driver-level dependency.
 *
 * Usage:
 *   const literal = toVectorLiteral([0.1, 0.2]);
 *   await sql`SELECT * FROM t WHERE embedding <-> ${literal}::vector < 0.3`;
 */

export function toVectorLiteral(vector: readonly number[]): string {
  if (vector.length === 0) {
    return "[]";
  }
  const parts: string[] = [];
  for (const value of vector) {
    if (!Number.isFinite(value)) {
      throw new Error(
        `Refusing to serialize non-finite vector component: ${value}`,
      );
    }
    parts.push(String(value));
  }
  return `[${parts.join(",")}]`;
}
