/**
 * SQL statement splitter — faithful port of
 * `src/local_pulse/shared/schema_migrations.py:_split_sql_statements`.
 *
 * Handles:
 *   - line comments (`-- ... \n`)
 *   - block comments (`/* ... *\/`)
 *   - single-quote and double-quote strings (with `''` / `""` escape)
 *   - dollar-quoted strings (`$$ ... $$` and `$tag$ ... $tag$`)
 * Splits on unquoted `;` and trims statements. Only statements containing
 * executable SQL (non-blank, non-comment lines) are emitted.
 */

const DOLLAR_TAG_RE = /^\$(?:[A-Za-z_][A-Za-z0-9_]*)?\$/;

export function hasExecutableSql(sql: string): boolean {
  for (const line of sql.split("\n")) {
    const stripped = line.trim();
    if (stripped && !stripped.startsWith("--")) {
      return true;
    }
  }
  return false;
}

function matchDollarQuoteTag(sql: string, start: number): string | null {
  const slice = sql.slice(start);
  const match = DOLLAR_TAG_RE.exec(slice);
  return match ? match[0] : null;
}

export function splitSqlStatements(sql: string): string[] {
  const statements: string[] = [];
  const current: string[] = [];
  let quoteChar: string | null = null;
  let dollarTag: string | null = null;
  let inLineComment = false;
  let inBlockComment = false;
  let index = 0;
  const length = sql.length;

  while (index < length) {
    const char = sql[index];
    const nextChar = index + 1 < length ? sql[index + 1] : "";

    if (inLineComment) {
      current.push(char);
      if (char === "\n") {
        inLineComment = false;
      }
      index += 1;
      continue;
    }

    if (inBlockComment) {
      current.push(char);
      if (char === "*" && nextChar === "/") {
        current.push(nextChar);
        index += 2;
        inBlockComment = false;
        continue;
      }
      index += 1;
      continue;
    }

    if (dollarTag !== null) {
      if (sql.startsWith(dollarTag, index)) {
        current.push(dollarTag);
        index += dollarTag.length;
        dollarTag = null;
        continue;
      }
      current.push(char);
      index += 1;
      continue;
    }

    if (quoteChar !== null) {
      current.push(char);
      if (char === quoteChar) {
        if (nextChar === quoteChar) {
          current.push(nextChar);
          index += 2;
          continue;
        }
        quoteChar = null;
      }
      index += 1;
      continue;
    }

    if (char === "-" && nextChar === "-") {
      current.push(char, nextChar);
      index += 2;
      inLineComment = true;
      continue;
    }

    if (char === "/" && nextChar === "*") {
      current.push(char, nextChar);
      index += 2;
      inBlockComment = true;
      continue;
    }

    if (char === "'" || char === '"') {
      current.push(char);
      quoteChar = char;
      index += 1;
      continue;
    }

    if (char === "$") {
      const matchedTag = matchDollarQuoteTag(sql, index);
      if (matchedTag !== null) {
        current.push(matchedTag);
        index += matchedTag.length;
        dollarTag = matchedTag;
        continue;
      }
    }

    if (char === ";") {
      const statement = current.join("").trim();
      if (statement && hasExecutableSql(statement)) {
        statements.push(statement);
      }
      current.length = 0;
      index += 1;
      continue;
    }

    current.push(char);
    index += 1;
  }

  const trailing = current.join("").trim();
  if (trailing && hasExecutableSql(trailing)) {
    statements.push(trailing);
  }

  return statements;
}
