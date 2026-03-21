const DEFAULT_SERVICE_WORKER_PATH = '/sw.js';

export function buildServiceWorkerPath(buildId: string): string {
  const normalizedBuildId = buildId.trim();
  if (!normalizedBuildId) {
    return DEFAULT_SERVICE_WORKER_PATH;
  }

  return `${DEFAULT_SERVICE_WORKER_PATH}?build=${encodeURIComponent(normalizedBuildId)}`;
}
