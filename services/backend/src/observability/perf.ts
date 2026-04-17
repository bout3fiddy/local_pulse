/**
 * Lightweight timing helpers for API instrumentation.
 * Port of `public_runtime/utils/perf_logging.py`.
 */

import { PERF_LOG_ALWAYS_MS, PERF_LOG_SLOW_MS } from "../config/constants";

export function startTimer(): number {
  return performance.now();
}

export function elapsedMs(start: number, end?: number): number {
  const endTime = end ?? performance.now();
  return endTime - start;
}

export interface LogTimingOptions {
  readonly label: string;
  readonly start: number;
  readonly thresholdMs?: number;
  readonly logger?: (message: string) => void;
}

export function logTiming(options: LogTimingOptions): number {
  const threshold = options.thresholdMs ?? PERF_LOG_SLOW_MS;
  const durationMs = elapsedMs(options.start);
  if (durationMs >= threshold) {
    const log = options.logger ?? ((m: string) => console.info(m));
    log(`${options.label} ${durationMs.toFixed(1)}ms`);
  }
  return durationMs;
}

export function logTimingAlways(
  options: Omit<LogTimingOptions, "thresholdMs">,
): number {
  return logTiming({ ...options, thresholdMs: PERF_LOG_ALWAYS_MS });
}
