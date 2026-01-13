import { readVersionedCache, writeVersionedCache } from '@/lib/cache/storageCache';

export type OptimisticActionType = 'poster_deleted';

export interface OptimisticAction {
  id: string;
  type: OptimisticActionType;
  entityId: string;
  createdAt: string;
}

interface OptimisticCachePayload {
  version: number;
  actions: OptimisticAction[];
  updatedAt: string;
}

export interface OptimisticCacheResult {
  actions: OptimisticAction[];
  persisted: boolean;
}

const CACHE_VERSION = 1;
const CACHE_PREFIX = 'localpulse.optimistic';
const MAX_OPTIMISTIC_ACTIONS = 200;
const STORAGE_TEST_KEY = `${CACHE_PREFIX}.storage-test`;

function getCacheKey(userKey: string): string {
  return `${CACHE_PREFIX}.v${CACHE_VERSION}.${encodeURIComponent(userKey)}`;
}

function createActionId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function readCache(userKey: string): OptimisticCachePayload {
  const cached = readVersionedCache<OptimisticAction[]>(getCacheKey(userKey), CACHE_VERSION, {
    testKey: STORAGE_TEST_KEY,
    validate: (value): value is OptimisticAction[] => Array.isArray(value),
  });

  if (!cached) {
    return { version: CACHE_VERSION, actions: [], updatedAt: new Date().toISOString() };
  }

  return {
    version: CACHE_VERSION,
    actions: cached.value,
    updatedAt: cached.updatedAt,
  };
}

function writeCache(userKey: string, payload: OptimisticCachePayload): boolean {
  return writeVersionedCache(getCacheKey(userKey), CACHE_VERSION, payload.actions, {
    testKey: STORAGE_TEST_KEY,
    updatedAt: payload.updatedAt,
  });
}

function normalizeActions(actions: OptimisticAction[]): OptimisticAction[] {
  const trimmed = actions.slice(-MAX_OPTIMISTIC_ACTIONS);
  return trimmed;
}

export function addOptimisticAction(
  userKey: string,
  action: Omit<OptimisticAction, 'id' | 'createdAt'>
): OptimisticCacheResult {
  const payload = readCache(userKey);
  const nextAction: OptimisticAction = {
    ...action,
    id: createActionId(),
    createdAt: new Date().toISOString(),
  };
  const filtered = payload.actions.filter(
    (item) => !(item.type === nextAction.type && item.entityId === nextAction.entityId)
  );
  const actions = normalizeActions([...filtered, nextAction]);
  const updatedPayload: OptimisticCachePayload = {
    version: CACHE_VERSION,
    actions,
    updatedAt: new Date().toISOString(),
  };
  const persisted = writeCache(userKey, updatedPayload);
  return { actions, persisted };
}

export function removeOptimisticActions(
  userKey: string,
  predicate: (action: OptimisticAction) => boolean
): OptimisticCacheResult {
  const payload = readCache(userKey);
  const actions = payload.actions.filter((action) => !predicate(action));
  const updatedPayload: OptimisticCachePayload = {
    version: CACHE_VERSION,
    actions,
    updatedAt: new Date().toISOString(),
  };
  const persisted = writeCache(userKey, updatedPayload);
  return { actions, persisted };
}

export function getOptimisticActions(userKey: string): OptimisticAction[] {
  return readCache(userKey).actions;
}

export function markPosterDeleted(userKey: string, posterId: string): OptimisticCacheResult {
  return addOptimisticAction(userKey, { type: 'poster_deleted', entityId: posterId });
}

export function clearPosterDeleted(userKey: string, posterId: string): OptimisticCacheResult {
  return removeOptimisticActions(
    userKey,
    (action) => action.type === 'poster_deleted' && action.entityId === posterId
  );
}

export function getDeletedPosterIds(userKey: string): string[] {
  return getOptimisticActions(userKey)
    .filter((action) => action.type === 'poster_deleted')
    .map((action) => action.entityId);
}
