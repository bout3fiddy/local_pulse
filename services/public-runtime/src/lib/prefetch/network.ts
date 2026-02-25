export interface PrefetchConnectionInfo {
  saveData?: boolean;
  effectiveType?: string;
}

const DISALLOWED_EFFECTIVE_TYPES = new Set(['slow-2g', '2g']);

export function getNavigatorConnection(): PrefetchConnectionInfo | null {
  if (typeof navigator === 'undefined') {
    return null;
  }

  const connection =
    (navigator as unknown as { connection?: PrefetchConnectionInfo }).connection ??
    (navigator as unknown as { mozConnection?: PrefetchConnectionInfo }).mozConnection ??
    (navigator as unknown as { webkitConnection?: PrefetchConnectionInfo }).webkitConnection;

  if (!connection) {
    return null;
  }

  return {
    saveData: connection.saveData,
    effectiveType: connection.effectiveType,
  };
}

export function shouldPrefetch(connection?: PrefetchConnectionInfo | null): boolean {
  if (!connection) {
    return true;
  }

  if (connection.saveData) {
    return false;
  }

  if (connection.effectiveType && DISALLOWED_EFFECTIVE_TYPES.has(connection.effectiveType)) {
    return false;
  }

  return true;
}
