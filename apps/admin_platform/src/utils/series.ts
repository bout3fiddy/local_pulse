export function getLatest<T>(series: T[]): T | null {
  if (!series.length) return null;
  return series[series.length - 1];
}
