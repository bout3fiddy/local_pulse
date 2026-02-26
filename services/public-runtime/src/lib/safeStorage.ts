const DEFAULT_STORAGE_TEST_KEY = 'localpulse.storage-test';

export function storageAvailable(testKey = DEFAULT_STORAGE_TEST_KEY): boolean {
  if (typeof localStorage === 'undefined') {
    return false;
  }

  if (typeof localStorage.setItem !== 'function') {
    return false;
  }

  try {
    localStorage.setItem(testKey, testKey);
    localStorage.removeItem(testKey);
    return true;
  } catch {
    return false;
  }
}

export function safeGetItem(key: string, testKey = DEFAULT_STORAGE_TEST_KEY): string | null {
  if (!storageAvailable(testKey)) return null;
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

export function safeSetItem(
  key: string,
  value: string,
  testKey = DEFAULT_STORAGE_TEST_KEY
): boolean {
  if (!storageAvailable(testKey)) return false;
  try {
    localStorage.setItem(key, value);
    return true;
  } catch {
    return false;
  }
}

export function safeRemoveItem(key: string, testKey = DEFAULT_STORAGE_TEST_KEY): boolean {
  if (!storageAvailable(testKey)) return false;
  try {
    localStorage.removeItem(key);
    return true;
  } catch {
    return false;
  }
}
