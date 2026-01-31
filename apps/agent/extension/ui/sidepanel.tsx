import { For, Show, createEffect, createMemo, createSignal, onCleanup, onMount } from 'solid-js';
import { render } from 'solid-js/web';
import './styles.css';
import { DEFAULT_SETTINGS, loadSettings, saveSettings, type Settings } from './lib/settings';
import { sendMessage } from './lib/messages';
import type { AuthState, RunEntry } from './types';

type RunsResponse = { ok?: boolean; runs?: RunEntry[] };
type AuthResponse = { ok?: boolean; auth?: AuthState | null; error?: string };

type TraceLine = {
  id: string;
  timestamp: string;
  label: string;
  detail?: string;
};

const FINAL_RUN_STATUSES = new Set(['compiled', 'failed', 'duplicate', 'rejected', 'missing']);
const MAX_TRACE_LINES = 300;

let ws: WebSocket | null = null;

function makeId(): string {
  if (globalThis.crypto?.randomUUID) {
    return globalThis.crypto.randomUUID();
  }
  return `trace-${Math.random().toString(36).slice(2)}`;
}

async function fetchAuth(): Promise<AuthState | null> {
  const response = (await sendMessage<AuthResponse>({ type: 'auth:get' })) || {};
  return response.auth ?? null;
}

async function fetchRuns(): Promise<RunEntry[]> {
  const response = (await sendMessage<RunsResponse>({ type: 'runs:list' })) || {};
  return response.runs ?? [];
}

function closeStream(): void {
  if (ws) {
    ws.close();
    ws = null;
  }
}

function pushTrace(
  setTrace: (value: TraceLine[] | ((prev: TraceLine[]) => TraceLine[])) => void,
  label: string,
  detail?: string
): void {
  const next: TraceLine = {
    id: makeId(),
    timestamp: new Date().toISOString(),
    label,
    detail,
  };
  setTrace((prev) => [...prev, next].slice(-MAX_TRACE_LINES));
}

function wsUrl(apiBaseUrl: string, runId: string, token: string): string {
  const url = new URL(apiBaseUrl);
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
  url.pathname = `/api/agentic/runs/${runId}/events/ws`;
  url.searchParams.set('token', token);
  return url.toString();
}

function extractToolName(payload: Record<string, unknown> | undefined): string | null {
  if (!payload) return null;
  const candidate =
    payload.tool || payload.toolName || payload.tool_name || payload.name || payload.toolName;
  return typeof candidate === 'string' ? candidate : null;
}

function describeEvent(message: Record<string, unknown>): { label: string; detail?: string } {
  const messageType = String(message.type || '');
  if (messageType === 'agent_log_line') {
    const line = typeof message.line === 'string' ? message.line : '';
    return { label: line || 'Agent log', detail: undefined };
  }
  if (messageType === 'status') {
    return { label: `Status → ${message.status}` };
  }
  if (messageType === 'tool_started' || messageType === 'tool_finished') {
    const payload = message.payload as Record<string, unknown> | undefined;
    const toolName = extractToolName(payload) || 'tool';
    const verb = messageType === 'tool_started' ? 'started' : 'finished';
    return { label: `Tool ${verb}: ${toolName}` };
  }
  if (messageType === 'run_event') {
    const event = message.event as Record<string, unknown> | undefined;
    const eventType = event?.type ? String(event.type) : 'run_event';
    return { label: `Run: ${eventType}` };
  }
  if (messageType === 'pi_event') {
    const event = message.event as Record<string, unknown> | undefined;
    const eventType = event?.type ? String(event.type) : 'pi_event';
    if (eventType === 'agent_log_line') {
      const line = typeof event?.line === 'string' ? event.line : '';
      return { label: line || 'Agent log', detail: undefined };
    }
    if (eventType === 'tool_started' || eventType === 'tool_finished') {
      const payload = event?.payload as Record<string, unknown> | undefined;
      const toolName = extractToolName(payload) || 'tool';
      const verb = eventType === 'tool_started' ? 'started' : 'finished';
      return { label: `Tool ${verb}: ${toolName}` };
    }
    return { label: `Agent: ${eventType}` };
  }
  return { label: messageType || 'event' };
}

function SidePanelApp() {
  const [settings, setSettings] = createSignal<Settings>(DEFAULT_SETTINGS);
  const [auth, setAuth] = createSignal<AuthState | null>(null);
  const [runs, setRuns] = createSignal<RunEntry[]>([]);
  const [selectedRunId, setSelectedRunId] = createSignal<string | null>(null);
  const [traceLines, setTraceLines] = createSignal<TraceLine[]>([]);
  const [authMessage, setAuthMessage] = createSignal<string | null>(null);
  const [isRefreshing, setIsRefreshing] = createSignal(false);
  const [ingestStatus, setIngestStatus] = createSignal<string | null>(null);

  const selectedRun = createMemo(() => runs().find((run) => run.runId === selectedRunId()) || null);

  const refreshAll = async () => {
    setSettings(await loadSettings());
    setAuth(await fetchAuth());
    setRuns(await fetchRuns());
  };

  const refreshRuns = async () => {
    setIsRefreshing(true);
    await sendMessage({ type: 'runs:refresh' });
    setRuns(await fetchRuns());
    setIsRefreshing(false);
  };

  const handleAuthAction = async () => {
    if (auth()?.accessToken) {
      await sendMessage({ type: 'auth:clear' });
      setAuth(await fetchAuth());
      return;
    }
    const response = (await sendMessage<AuthResponse>({ type: 'auth:connect' })) || {};
    if (response.error) {
      setAuthMessage(response.error);
    }
  };

  const handleModeChange = async (value: Settings['ingestMode']) => {
    await saveSettings({ ingestMode: value });
    setSettings((current) => ({ ...current, ingestMode: value }));
  };

  const handleDeleteRun = async (run: RunEntry) => {
    const confirmText = run.draftId
      ? 'Delete this draft and remove the run from the extension? This cannot be undone.'
      : 'Remove this run from the extension?';
    if (!window.confirm(confirmText)) return;
    await sendMessage({
      type: 'runs:delete',
      payload: { runId: run.runId, deleteDraft: Boolean(run.draftId) },
    });
    if (selectedRunId() === run.runId) {
      setSelectedRunId(null);
      setTraceLines([]);
      closeStream();
    }
    setRuns(await fetchRuns());
  };

  const handleReviewDraft = (run: RunEntry) => {
    if (!run.draftId) return;
    const url = `${settings().webAppOrigin}/?upload=1&draftId=${encodeURIComponent(run.draftId)}`;
    chrome.tabs.create({ url, active: true });
  };

  const handleIngestActive = async () => {
    setIngestStatus('Sending ingest request…');
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab?.id) {
      setIngestStatus('No active tab');
      return;
    }
    chrome.tabs.sendMessage(
      tab.id,
      { type: 'ingest:active' },
      (response: { ok?: boolean; error?: string } | undefined) => {
        if (chrome.runtime.lastError) {
          setIngestStatus('Unable to reach the page.');
          return;
        }
        if (!response?.ok) {
          setIngestStatus(response?.error || 'Ingest failed');
          return;
        }
        setIngestStatus('Ingest queued.');
        void refreshRuns();
      }
    );
  };

  const openSettings = () => chrome.runtime.openOptionsPage();

  const startStream = (run: RunEntry, token: string) => {
    closeStream();
    setTraceLines([]);
    try {
      const socket = new WebSocket(wsUrl(settings().apiBaseUrl, run.runId, token));
      ws = socket;
      socket.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data) as Record<string, unknown>;
          const { label, detail } = describeEvent(payload);
          pushTrace(setTraceLines, label, detail);
          if (payload.type === 'status') {
            void sendMessage({
              type: 'runs:update',
              payload: { runId: run.runId, updates: { status: payload.status } },
            });
          }
        } catch {
          // Ignore malformed events.
        }
      };
      socket.onclose = () => {
        if (ws === socket) ws = null;
      };
    } catch {
      pushTrace(setTraceLines, 'Failed to open live trace.');
    }
  };

  onMount(async () => {
    await refreshAll();
    await refreshRuns();
  });

  createEffect(() => {
    const currentRuns = runs();
    const selected = selectedRunId();
    if (selected && !currentRuns.find((run) => run.runId === selected)) {
      setSelectedRunId(currentRuns[0]?.runId ?? null);
      return;
    }
    if (!selected && currentRuns.length > 0) {
      setSelectedRunId(currentRuns[0].runId);
    }
  });

  createEffect(() => {
    const token = auth()?.accessToken;
    const run = selectedRun();
    if (!token || !run) {
      closeStream();
      return;
    }
    startStream(run, token);
  });

  createEffect(() => {
    const run = selectedRun();
    if (!run) return;
    if (FINAL_RUN_STATUSES.has(run.status)) {
      closeStream();
    }
  });

  const storageListener = () => {
    void refreshAll();
  };

  chrome.storage.onChanged.addListener(storageListener);
  onCleanup(() => {
    chrome.storage.onChanged.removeListener(storageListener);
    closeStream();
  });

  return (
    <main class="app sidepanel">
      <header>
        <div class="title-block">
          <small>Local Pulse</small>
          <h1>Agent Panel</h1>
        </div>
        <button class="button ghost" onClick={openSettings}>
          Settings
        </button>
      </header>

      <section class="card">
        <div class="auth-row">
          <div>
            <p class="muted">Auth</p>
            <p class="status">
              <Show when={auth()?.accessToken} fallback={authMessage() || 'Not connected'}>
                {auth()?.userEmail ? `Connected · ${auth()?.userEmail}` : 'Connected'}
              </Show>
            </p>
          </div>
          <button class="button primary" onClick={handleAuthAction}>
            {auth()?.accessToken ? 'Sign out' : 'Connect'}
          </button>
        </div>
      </section>

      <section class="card">
        <div class="card-header">
          <div>
            <h2>Ingest</h2>
            <p class="muted">Trigger an ingest from the active Instagram post.</p>
          </div>
          <button
            class="button primary"
            onClick={handleIngestActive}
            disabled={!auth()?.accessToken}
          >
            Ingest active
          </button>
        </div>
        <Show when={ingestStatus()}>
          <p class="muted">{ingestStatus()}</p>
        </Show>
      </section>

      <section class="card">
        <div class="card-header">
          <div>
            <h2>Mode</h2>
            <p class="muted">Choose how inputs are gathered.</p>
          </div>
          <span class="pill">{settings().ingestMode}</span>
        </div>
        <div class="mode-grid">
          <label class={`mode-card ${settings().ingestMode === 'agentic' ? 'selected' : ''}`}>
            <div class="mode-title">
              <input
                type="radio"
                name="mode"
                checked={settings().ingestMode === 'agentic'}
                onChange={() => handleModeChange('agentic')}
              />
              Agentic
            </div>
            <small>Auto-searches event details</small>
          </label>
          <label class={`mode-card ${settings().ingestMode === 'manual' ? 'selected' : ''}`}>
            <div class="mode-title">
              <input
                type="radio"
                name="mode"
                checked={settings().ingestMode === 'manual'}
                onChange={() => handleModeChange('manual')}
              />
              Manual
            </div>
            <small>Opens the web upload flow</small>
          </label>
        </div>
      </section>

      <section class="card">
        <div class="card-header">
          <div>
            <h2>Recent runs</h2>
            <p class="muted">Latest agentic ingests.</p>
          </div>
          <button class="button ghost" onClick={refreshRuns} disabled={isRefreshing()}>
            {isRefreshing() ? 'Refreshing…' : 'Refresh'}
          </button>
        </div>
        <div class="runs-list">
          <Show when={runs().length > 0} fallback={<p class="muted">No runs yet.</p>}>
            <For each={runs()}>
              {(run) => {
                const progress = typeof run.progress === 'number' ? ` · ${run.progress}%` : '';
                const duplicate = run.idempotencyHit ? ' · already ingested' : '';
                const draftReady = run.draftStatus === 'ready' && run.draftId;
                return (
                  <div
                    class={`run-card ${selectedRunId() === run.runId ? 'selected' : ''}`}
                    onClick={() => setSelectedRunId(run.runId)}
                  >
                    <div class="run-header">
                      <strong>{run.mode === 'manual' ? 'Manual run' : 'Agentic run'}</strong>
                      <span class={`run-status ${run.status}`}>{run.status}</span>
                    </div>
                    <div class="run-meta">
                      {run.postUrl
                        ? `${run.postUrl}${progress}${duplicate}`
                        : `Run ${run.runId.slice(0, 8)}${progress}${duplicate}`}
                    </div>
                    <div class="run-actions">
                      <Show
                        when={draftReady}
                        fallback={
                          <span class="muted">
                            {run.status === 'missing' || run.status === 'failed'
                              ? run.errorMessage || (run.status === 'failed' ? 'Run failed' : 'Run missing')
                              : run.draftStatus
                                ? `Draft: ${run.draftStatus}`
                                : 'Draft pending'}
                          </span>
                        }
                      >
                        <button
                          class="button primary"
                          onClick={(event) => {
                            event.stopPropagation();
                            handleReviewDraft(run);
                          }}
                        >
                          Review draft
                        </button>
                      </Show>
                      <button
                        class="button danger"
                        onClick={(event) => {
                          event.stopPropagation();
                          void handleDeleteRun(run);
                        }}
                      >
                        {run.draftId ? 'Delete draft' : 'Clear run'}
                      </button>
                    </div>
                  </div>
                );
              }}
            </For>
          </Show>
        </div>
      </section>

      <section class="card trace-card">
        <div class="card-header">
          <div>
            <h2>Live trace</h2>
            <p class="muted">
              Streaming tool calls, statuses, and agent log lines (no chain-of-thought).
            </p>
          </div>
          <Show when={selectedRun()}>
            <span class="pill">{selectedRun()?.runId.slice(0, 8)}</span>
          </Show>
        </div>
        <div class="trace-list">
          <Show when={traceLines().length > 0} fallback={<p class="muted">No trace yet.</p>}>
            <For each={traceLines()}>
              {(line) => (
                <div class="trace-line">
                  <span class="trace-time">{new Date(line.timestamp).toLocaleTimeString()}</span>
                  <span class="trace-text">{line.label}</span>
                  <Show when={line.detail}>
                    <span class="trace-detail">{line.detail}</span>
                  </Show>
                </div>
              )}
            </For>
          </Show>
        </div>
      </section>
    </main>
  );
}

render(() => <SidePanelApp />, document.getElementById('app')!);
