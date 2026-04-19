#!/usr/bin/env bun
/**
 * Convenience wrapper for local development. Equivalent to
 * `bun --watch src/server.ts`. Kept as a script so Railway/CI can invoke it
 * identically.
 */

import "../src/server";
