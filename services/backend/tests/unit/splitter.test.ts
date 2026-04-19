/**
 * SQL splitter tests. Mirror the Python fixtures at
 * `tests/shared/test_schema_migrations.py` where applicable. Every branch
 * (line comment, block comment, single quotes, escaped quotes, double
 * quotes, dollar-quoted strings with and without tag) gets exercised.
 */

import { describe, expect, test } from "bun:test";

import {
  hasExecutableSql,
  splitSqlStatements,
} from "../../src/migrations/splitter";

describe("hasExecutableSql", () => {
  test("returns false for empty string", () => {
    expect(hasExecutableSql("")).toBe(false);
  });

  test("returns false for comment-only SQL", () => {
    expect(hasExecutableSql("-- just a comment\n-- another")).toBe(false);
  });

  test("returns true for an executable statement", () => {
    expect(hasExecutableSql("SELECT 1;")).toBe(true);
  });

  test("mixed comments + statement → true", () => {
    expect(hasExecutableSql("-- note\nSELECT 1;")).toBe(true);
  });
});

describe("splitSqlStatements", () => {
  test("splits two simple statements on unquoted semicolon", () => {
    const sql = "SELECT 1; SELECT 2;";
    expect(splitSqlStatements(sql)).toEqual(["SELECT 1", "SELECT 2"]);
  });

  test("no trailing semicolon — returns single statement", () => {
    expect(splitSqlStatements("SELECT 1")).toEqual(["SELECT 1"]);
  });

  test("ignores semicolons inside single-quoted strings", () => {
    const sql = "INSERT INTO t VALUES ('a; b'); SELECT 2;";
    expect(splitSqlStatements(sql)).toEqual([
      "INSERT INTO t VALUES ('a; b')",
      "SELECT 2",
    ]);
  });

  test("handles escaped single quote ('')", () => {
    const sql = "SELECT 'it''s fine; here'; SELECT 2;";
    expect(splitSqlStatements(sql)).toEqual([
      "SELECT 'it''s fine; here'",
      "SELECT 2",
    ]);
  });

  test("ignores semicolons inside double-quoted identifiers", () => {
    const sql = 'SELECT "a; column" FROM t; SELECT 2;';
    expect(splitSqlStatements(sql)).toEqual([
      'SELECT "a; column" FROM t',
      "SELECT 2",
    ]);
  });

  test("ignores semicolons inside line comments", () => {
    const sql = "SELECT 1 -- comment; with semicolon\n; SELECT 2;";
    expect(splitSqlStatements(sql)).toEqual([
      "SELECT 1 -- comment; with semicolon",
      "SELECT 2",
    ]);
  });

  test("ignores semicolons inside block comments", () => {
    const sql = "SELECT 1 /* a;b */; SELECT 2;";
    expect(splitSqlStatements(sql)).toEqual([
      "SELECT 1 /* a;b */",
      "SELECT 2",
    ]);
  });

  test("handles dollar-quoted string without tag", () => {
    const sql =
      "DO $$ BEGIN RAISE NOTICE 'hi; there'; END $$; SELECT 2;";
    expect(splitSqlStatements(sql)).toEqual([
      "DO $$ BEGIN RAISE NOTICE 'hi; there'; END $$",
      "SELECT 2",
    ]);
  });

  test("handles dollar-quoted string with tag", () => {
    const sql = "SELECT $mytag$ a;b $mytag$; SELECT 2;";
    expect(splitSqlStatements(sql)).toEqual([
      "SELECT $mytag$ a;b $mytag$",
      "SELECT 2",
    ]);
  });

  test("dollar sign not followed by valid tag is a literal char", () => {
    const sql = "SELECT $1::int FROM t; SELECT 2;";
    expect(splitSqlStatements(sql)).toEqual([
      "SELECT $1::int FROM t",
      "SELECT 2",
    ]);
  });

  test("keeps leading line-comment attached to the following statement", () => {
    // Matches Python `_split_sql_statements`: the line comment is part of the
    // same statement buffer; `hasExecutableSql` still flags it because a
    // non-comment line follows.
    const sql = "-- just a comment;\nSELECT 1;";
    expect(splitSqlStatements(sql)).toEqual([
      "-- just a comment;\nSELECT 1",
    ]);
  });

  test("drops statement containing only comments", () => {
    const sql = "-- only a comment;\n-- another comment;";
    expect(splitSqlStatements(sql)).toEqual([]);
  });

  test("trims whitespace around statements", () => {
    const sql = "   SELECT 1   ;   SELECT 2  ;  ";
    expect(splitSqlStatements(sql)).toEqual(["SELECT 1", "SELECT 2"]);
  });

  test("nested quotes inside block comment", () => {
    const sql = "SELECT 1 /* 'still; in comment' */; SELECT 2;";
    expect(splitSqlStatements(sql)).toEqual([
      "SELECT 1 /* 'still; in comment' */",
      "SELECT 2",
    ]);
  });

  test("CREATE FUNCTION with complex dollar-quoted body", () => {
    const sql = `
      CREATE FUNCTION foo() RETURNS void LANGUAGE plpgsql AS $body$
      BEGIN
        INSERT INTO t(x) VALUES ('has; semi');
        RAISE NOTICE 'some; notice';
      END;
      $body$;
      SELECT 'after';
    `;
    const parts = splitSqlStatements(sql);
    expect(parts).toHaveLength(2);
    expect(parts[0]).toContain("CREATE FUNCTION foo()");
    expect(parts[0]).toContain("END;");
    expect(parts[0].endsWith("$body$")).toBe(true);
    expect(parts[1]).toBe("SELECT 'after'");
  });
});
