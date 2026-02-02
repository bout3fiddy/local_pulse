import { For, Show, createEffect, createMemo, createSignal, onCleanup, onMount } from 'solid-js';
import { render } from 'solid-js/web';
import './styles.css';
import { DEFAULT_SETTINGS, loadSettings, saveSettings, type Settings } from './lib/settings';
import { sendMessage } from './lib/messages';
import type { AuthState, RunEntry } from './types';
import Button from './components/Button';
import IconButton from './components/IconButton';
import {
  IconArrowUpTray,
  IconClock,
  IconCog6Tooth,
  IconPaperAirplane,
  IconUser,
  IconUserCircle,
  IconXMark,
} from './components/icons';

type RunsResponse = { ok?: boolean; runs?: RunEntry[] };
type AuthResponse = { ok?: boolean; auth?: AuthState | null; warning?: string | null; error?: string };
type BulkIngestResponse = {
  ok?: boolean;
  total?: number;
  failed?: number;
  errors?: string[];
  error?: string;
};

type TraceTone = 'neutral' | 'info' | 'warn' | 'error' | 'success';
type TraceKind = 'agent' | 'tool' | 'status' | 'error' | 'user' | 'system';

type TraceLine = {
  id: string;
  runId: string;
  timestamp: string;
  label: string;
  detail?: string;
  tone: TraceTone;
  kind: TraceKind;
};

type TraceGroup = {
  runId: string;
  createdAt: string;
  status?: string | null;
  postUrl?: string | null;
  lines: TraceLine[];
};

const FINAL_RUN_STATUSES = new Set(['compiled', 'failed', 'duplicate', 'rejected', 'missing']);
const MAX_TRACE_LINES_PER_RUN = 200;

let ws: WebSocket | null = null;
let streamRunId: string | null = null;

function makeId(): string {
  if (globalThis.crypto?.randomUUID) {
    return globalThis.crypto.randomUUID();
  }
  return `trace-${Math.random().toString(36).slice(2)}`;
}

async function fetchAuth(): Promise<{ auth: AuthState | null; warning: string | null }> {
  const response = (await sendMessage<AuthResponse>({ type: 'auth:get' })) || {};
  return { auth: response.auth ?? null, warning: response.warning ?? null };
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
  streamRunId = null;
}

function toneForTrace(label: string, detail?: string): TraceTone {
  const text = `${label} ${detail ?? ''}`.toLowerCase();
  if (text.includes('error') || text.includes('failed') || text.includes('reject')) return 'error';
  if (text.includes('warn') || text.includes('missing')) return 'warn';
  if (text.includes('finished') || text.includes('complete') || text.includes('compiled'))
    return 'success';
  if (text.includes('status') || text.includes('started')) return 'info';
  return 'neutral';
}

function pushTrace(
  setGroups: (value: TraceGroup[] | ((prev: TraceGroup[]) => TraceGroup[])) => void,
  runId: string,
  label: string,
  detail?: string,
  kind: TraceKind = 'system'
): void {
  const tone = toneForTrace(label, detail);
  const nextLine: TraceLine = {
    id: makeId(),
    runId,
    timestamp: new Date().toISOString(),
    label,
    detail,
    tone,
    kind,
  };
  setGroups((prev) => {
    const index = prev.findIndex((group) => group.runId === runId);
    if (index === -1) {
      return [
        ...prev,
        {
          runId,
          createdAt: new Date().toISOString(),
          status: null,
          postUrl: null,
          lines: [nextLine],
        },
      ];
    }
    const group = prev[index];
    const updated: TraceGroup = {
      ...group,
      lines: [...group.lines, nextLine].slice(-MAX_TRACE_LINES_PER_RUN),
    };
    return [...prev.slice(0, index), updated, ...prev.slice(index + 1)];
  });
}

function wsUrl(apiBaseUrl: string, runId: string, token?: string | null): string {
  const url = new URL(apiBaseUrl);
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
  url.pathname = `/api/agentic/runs/${runId}/events/ws`;
  if (token) {
    url.searchParams.set('token', token);
  }
  return url.toString();
}

function extractToolName(payload: Record<string, unknown> | undefined): string | null {
  if (!payload) return null;
  const candidate =
    payload.tool || payload.toolName || payload.tool_name || payload.name || payload.toolName;
  return typeof candidate === 'string' ? candidate : null;
}

function describeEvent(message: Record<string, unknown>): {
  label: string;
  detail?: string;
  kind: TraceKind;
} {
  const messageType = String(message.type || '');

  if (messageType === 'ws_command') {
    const payload = message.payload as Record<string, unknown> | undefined;
    const text = typeof payload?.text === 'string' ? payload.text : 'Command sent';
    return { label: text, kind: 'user' };
  }

  if (messageType === 'agent_log_line') {
    const line = typeof message.line === 'string' ? message.line : '';
    return { label: line || 'Agent log', detail: undefined, kind: 'agent' };
  }
  if (messageType === 'status') {
    return { label: `Status → ${message.status}`, kind: 'status' };
  }
  if (messageType === 'tool_started' || messageType === 'tool_finished') {
    const payload = message.payload as Record<string, unknown> | undefined;
    const toolName = extractToolName(payload) || 'tool';
    const verb = messageType === 'tool_started' ? 'started' : 'finished';
    return { label: `Tool ${verb}: ${toolName}`, kind: 'tool' };
  }
  if (messageType === 'run_event') {
    const event = message.event as Record<string, unknown> | undefined;
    const eventType = event?.type ? String(event.type) : 'run_event';
    return { label: `Run: ${eventType}`, kind: 'system' };
  }
  if (messageType === 'pi_event') {
    const event = message.event as Record<string, unknown> | undefined;
    const eventType = event?.type ? String(event.type) : 'pi_event';
    if (eventType === 'agent_log_line') {
      const line = typeof event?.line === 'string' ? event.line : '';
      return { label: line || 'Agent log', detail: undefined, kind: 'agent' };
    }
    if (eventType === 'tool_started' || eventType === 'tool_finished') {
      const payload = event?.payload as Record<string, unknown> | undefined;
      const toolName = extractToolName(payload) || 'tool';
      const verb = eventType === 'tool_started' ? 'started' : 'finished';
      return { label: `Tool ${verb}: ${toolName}`, kind: 'tool' };
    }
    return { label: `Agent: ${eventType}`, kind: 'system' };
  }
  return { label: messageType || 'event', kind: 'system' };
}

function SidePanelApp() {
  const [settings, setSettings] = createSignal<Settings>(DEFAULT_SETTINGS);
  const [auth, setAuth] = createSignal<AuthState | null>(null);
  const [runs, setRuns] = createSignal<RunEntry[]>([]);
  const [activeRunId, setActiveRunId] = createSignal<string | null>(null);
  const [traceGroups, setTraceGroups] = createSignal<TraceGroup[]>([]);
  const [authMessage, setAuthMessage] = createSignal<string | null>(null);
  const [isRefreshing, setIsRefreshing] = createSignal(false);
  const [ingestStatus, setIngestStatus] = createSignal<string | null>(null);
  const [settingsOpen, setSettingsOpen] = createSignal(false);
  const [settingsStatus, setSettingsStatus] = createSignal<string | null>(null);
  const [inputValue, setInputValue] = createSignal('');

  const selectedRun = createMemo(
    () => runs().find((run) => run.runId === activeRunId()) || null
  );

  const handleSend = async (e?: Event) => {
    e?.preventDefault();
    const text = inputValue().trim();
    if (!text) return;

    // Optimistic UI update
    const runId = activeRunId();
    if (runId) {
      pushTrace(setTraceGroups, runId, text, undefined, 'user');
    }

    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: 'steer', payload: { text } }));
      setInputValue('');
    } else {
      console.warn('WebSocket not open, cannot send message');
    }
  };

  const refreshAll = async () => {
    const loaded = await loadSettings();
    if (loaded.ingestMode !== 'agentic') {
      await saveSettings({ ingestMode: 'agentic' });
      loaded.ingestMode = 'agentic';
    }
    setSettings(loaded);
    const authResult = await fetchAuth();
    setAuth(authResult.auth);
    setAuthMessage(authResult.warning);
    setRuns(await fetchRuns());
  };


  const refreshRuns = async () => {
    setIsRefreshing(true);
    await sendMessage({ type: 'runs:refresh' });
    setRuns(await fetchRuns());
    setIsRefreshing(false);
  };

  const handleAuthAction = async () => {
    setAuthMessage(null);
    if (auth()?.accessToken) {
      await sendMessage({ type: 'auth:clear' });
      const authResult = await fetchAuth();
      setAuth(authResult.auth);
      setAuthMessage(authResult.warning);
      return;
    }
    const response = (await sendMessage<AuthResponse>({ type: 'auth:connect' })) || {};
    if (response.error) {
      setAuthMessage(response.error);
    }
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
    if (activeRunId() === run.runId) {
      setActiveRunId(null);
      closeStream();
    }
    setTraceGroups((prev) => prev.filter((group) => group.runId !== run.runId));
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

  const handleIngestVisible = async () => {
    setIngestStatus('Queueing visible posts…');
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab?.id) {
      setIngestStatus('No active tab');
      return;
    }
    chrome.tabs.sendMessage(
      tab.id,
      { type: 'ingest:visible' },
      (response: BulkIngestResponse | undefined) => {
        if (chrome.runtime.lastError) {
          setIngestStatus('Unable to reach the page.');
          return;
        }
        if (!response?.ok) {
          const error = response?.error || response?.errors?.[0] || 'Ingest failed';
          setIngestStatus(error);
          return;
        }
        const total = response?.total ?? 0;
        const failed = response?.failed ?? 0;
        const successCount = Math.max(0, total - failed);
        if (failed > 0) {
          setIngestStatus(`Queued ${successCount}/${total} posts (failed ${failed}).`);
        } else {
          setIngestStatus(`Queued ${total} posts.`);
        }
        void refreshRuns();
      }
    );
  };

  const openSettings = () => setSettingsOpen(true);

  const formatTimestamp = (value: string) => {
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return value;
    return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  };

  const formatRunLabel = (group: TraceGroup) => {
    if (group.postUrl) return group.postUrl;
    return `Run ${group.runId.slice(0, 8)}`;
  };

  const runRefs = new Map<string, HTMLDivElement>();
  const registerRunRef = (runId: string) => (element: HTMLDivElement) => {
    if (element) runRefs.set(runId, element);
  };
  const scrollToRun = (runId: string) => {
    const target = runRefs.get(runId);
    if (!target) return;
    target.scrollIntoView({ behavior: 'smooth', block: 'start' });
    setSettingsOpen(false);
  };

  const startStream = (run: RunEntry, token: string) => {
    closeStream();
    streamRunId = run.runId;
    try {
      const socket = new WebSocket(wsUrl(settings().apiBaseUrl, run.runId, token));
      ws = socket;
      socket.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data) as Record<string, unknown>;
          const { label, detail, kind } = describeEvent(payload);
          pushTrace(setTraceGroups, run.runId, label, detail, kind);
          if (payload.type === 'status') {
            void sendMessage({
              type: 'runs:update',
              payload: { runId: run.runId, updates: { status: payload.status } },
            });
            if (typeof payload.status === 'string') {
              setTraceGroups((prev) =>
                prev.map((group) =>
                  group.runId === run.runId ? { ...group, status: payload.status as string } : group
                )
              );
            }
          }
        } catch {
          // Ignore malformed events.
        }
      };
      socket.onclose = () => {
        if (ws === socket) ws = null;
      };
    } catch {
      pushTrace(setTraceGroups, run.runId, 'Failed to open live trace.', undefined, 'error');
    }
  };

  onMount(async () => {
    await refreshAll();
    await refreshRuns();
  });

  createEffect(() => {
    const currentRuns = runs();
    if (currentRuns.length === 0) {
      setActiveRunId(null);
      return;
    }
    const sorted = [...currentRuns].sort((a, b) => {
      const aTime = a.createdAt ? Date.parse(a.createdAt) : 0;
      const bTime = b.createdAt ? Date.parse(b.createdAt) : 0;
      if (aTime === bTime) return 0;
      return bTime - aTime;
    });
    const newest = sorted[0];
    if (newest && activeRunId() !== newest.runId) {
      setActiveRunId(newest.runId);
    }
  });

  createEffect(() => {
    const currentRuns = runs();
    setTraceGroups((prev) => {
      const updated = prev.map((group) => {
        const run = currentRuns.find((entry) => entry.runId === group.runId);
        if (!run) return group;
        return {
          ...group,
          status: run.status,
          postUrl: run.postUrl ?? group.postUrl,
          createdAt: run.createdAt ?? group.createdAt,
        };
      });
      const known = new Set(updated.map((group) => group.runId));
      const additions = currentRuns
        .filter((run) => !known.has(run.runId))
        .map((run) => ({
          runId: run.runId,
          createdAt: run.createdAt ?? new Date().toISOString(),
          status: run.status,
          postUrl: run.postUrl ?? null,
          lines: [],
        }));
      return [...updated, ...additions];
    });
  });

  createEffect(() => {
    const token = auth()?.accessToken ?? null;
    const runId = activeRunId();
    if (!runId) {
      closeStream();
      return;
    }
    const run = runs().find((entry) => entry.runId === runId);
    if (!run) {
      closeStream();
      return;
    }
    if (streamRunId === run.runId && ws) {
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

  const orderedGroups = createMemo(() => {
    const groupMap = new Map(traceGroups().map((group) => [group.runId, group]));
    const runList = [...runs()].sort((a, b) => {
      const aTime = a.createdAt ? Date.parse(a.createdAt) : 0;
      const bTime = b.createdAt ? Date.parse(b.createdAt) : 0;
      if (aTime === bTime) return 0;
      return aTime - bTime;
    });
    const ordered = runList.map((run) => {
      const group = groupMap.get(run.runId);
      return {
        runId: run.runId,
        createdAt: run.createdAt ?? group?.createdAt ?? new Date().toISOString(),
        status: run.status ?? group?.status ?? null,
        postUrl: run.postUrl ?? group?.postUrl ?? null,
        lines: group?.lines ?? [],
      } as TraceGroup;
    });
    const known = new Set(ordered.map((group) => group.runId));
    const extras = traceGroups()
      .filter((group) => !known.has(group.runId))
      .sort((a, b) => {
        const aTime = Date.parse(a.createdAt);
        const bTime = Date.parse(b.createdAt);
        if (aTime === bTime) return 0;
        return aTime - bTime;
      });
    return [...ordered, ...extras];
  });

  const totalTraceLines = createMemo(() =>
    orderedGroups().reduce((count, group) => count + group.lines.length, 0)
  );

  let traceFeedRef: HTMLDivElement | undefined;
  let shouldAutoScroll = true;

  const handleFeedScroll = () => {
    if (!traceFeedRef) return;
    const distance =
      traceFeedRef.scrollHeight - traceFeedRef.scrollTop - traceFeedRef.clientHeight;
    shouldAutoScroll = distance < 60;
  };

  createEffect(() => {
    totalTraceLines();
    if (!traceFeedRef || !shouldAutoScroll) return;
    requestAnimationFrame(() => {
      traceFeedRef?.scrollTo({ top: traceFeedRef.scrollHeight, behavior: 'smooth' });
    });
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
      <header class="panel-header">
        <div class="brand">
          <img class="brand-icon" src="../icons/icon-48.png" alt="Local Pulse" />
          <div class="brand-text">
            <span class="brand-kicker">Local Pulse</span>
            <h1>Agent Panel</h1>
          </div>
        </div>
        <div class="header-actions">
          <IconButton
            label={auth()?.accessToken ? 'Connected' : 'Connect'}
            variant="outline"
            size="md"
            class="auth-button"
            onClick={handleAuthAction}
          >
            <Show when={auth()?.accessToken} fallback={<IconUser class="icon" />}>
              <IconUserCircle class="icon" />
            </Show>
            <span class={`status-dot ${auth()?.accessToken ? 'online' : 'offline'}`} />
          </IconButton>
          <IconButton label="Settings" variant="outline" size="md" onClick={openSettings}>
            <IconCog6Tooth class="icon" />
          </IconButton>
        </div>
      </header>

      <section class="trace-feed" ref={(element) => (traceFeedRef = element)} onScroll={handleFeedScroll}>
        <Show
          when={orderedGroups().length > 0}
          fallback={
            <div class="empty-state">
              <p class="muted">No active chat.</p>
            </div>
          }
        >
          <For each={orderedGroups()}>
            {(group, index) => (
              <div class="trace-group" ref={registerRunRef(group.runId)}>
                <Show when={index() !== 0}>
                  <div class="trace-divider" />
                </Show>

                {/* Optional: Show a small timestamp/header for the run start */}
                <div class="run-start-marker">
                  <span class="trace-time">{formatTimestamp(group.createdAt)}</span>
                </div>

                <div class="trace-lines">
                  <Show when={group.lines.length > 0} fallback={<p class="muted">Starting...</p>}>
                    <For each={group.lines}>
                      {(line) => {
                        const isSpeech = line.kind === 'agent';
                        const isUser = line.kind === 'user';
                        const isSystem = !isSpeech && !isUser;

                        return (
                          <div class={`message-row ${line.kind}`}>
                            <Show when={isSpeech}>
                              <div class="chat-bubble agent">{line.label}</div>
                            </Show>

                            <Show when={isUser}>
                              <div class="chat-bubble user">{line.label}</div>
                            </Show>

                            <Show when={isSystem}>
                              <div class="system-log">
                                <span class="mono-time">{formatTimestamp(line.timestamp)}</span>
                                <span class="cmd">{line.label}</span>
                                <Show when={line.detail}>
                                  <span class="detail"> - {line.detail}</span>
                                </Show>
                              </div>
                            </Show>
                          </div>
                        );
                      }}
                    </For>
                  </Show>
                </div>
              </div>
            )}
          </For>
        </Show>
      </section>

      <footer class="chat-input-area">
        <form onSubmit={handleSend}>
          <input
            type="text"
            placeholder="Message the agent..."
            value={inputValue()}
            onInput={(event) => setInputValue(event.currentTarget.value)}
            disabled={!activeRunId() || !auth()?.accessToken}
          />
          <IconButton
            type="submit"
            variant="primary"
            size="sm"
            disabled={!inputValue() || !activeRunId()}
            label="Send"
          >
            <IconPaperAirplane class="icon small" />
          </IconButton>
        </form>
      </footer>

      <Show when={settingsOpen()}>
        <div class="drawer-backdrop" onClick={() => setSettingsOpen(false)} />
        <aside class="panel-drawer">
          <div class="drawer-header">
            <div>
              <h2>Settings</h2>
              <p class="muted">Agentic controls and configuration.</p>
            </div>
            <IconButton
              label="Close settings"
              variant="ghost"
              size="sm"
              onClick={() => setSettingsOpen(false)}
            >
              <IconXMark class="icon" />
            </IconButton>
          </div>
          <section class="drawer-section">
            <div class="drawer-section-header">
              <h3>Auth</h3>
              <span class={`status-dot ${auth()?.accessToken ? 'online' : 'offline'}`} />
            </div>
            <p class="muted">
              <Show when={auth()?.accessToken} fallback={authMessage() || 'Not connected'}>
                {auth()?.userEmail ? `Connected · ${auth()?.userEmail}` : 'Connected'}
              </Show>
            </p>
            <Button variant="outline" size="sm" onClick={handleAuthAction}>
              {auth()?.accessToken ? 'Sign out' : 'Connect'}
            </Button>
          </section>

          <section class="drawer-section">
            <div>
              <h3>Ingest</h3>
              <p class="muted">Trigger ingest for the active or visible Instagram posts.</p>
            </div>
            <Button
              variant="primary"
              size="md"
              onClick={handleIngestActive}
              disabled={!auth()?.accessToken}
              class="button-with-icon"
            >
              <IconArrowUpTray class="icon" />
              Ingest active
            </Button>
            <Button
              variant="outline"
              size="md"
              onClick={handleIngestVisible}
              disabled={!auth()?.accessToken}
              class="button-with-icon"
            >
              <IconArrowUpTray class="icon" />
              Ingest visible
            </Button>
            <Show when={ingestStatus()}>
              <span class="muted">{ingestStatus()}</span>
            </Show>
          </section>

          <section class="drawer-section">
            <div class="drawer-header inline">
              <div>
                <h3>Recent runs</h3>
                <p class="muted">Latest agentic ingests.</p>
              </div>
              <Button variant="ghost" size="sm" onClick={refreshRuns} disabled={isRefreshing()}>
                {isRefreshing() ? 'Refreshing…' : 'Refresh'}
              </Button>
            </div>
            <div class="runs-list compact">
              <Show when={runs().length > 0} fallback={<p class="muted">No runs yet.</p>}>
                <For each={runs()}>
                  {(run) => {
                    const progress = typeof run.progress === 'number' ? ` · ${run.progress}%` : '';
                    const duplicate = run.idempotencyHit ? ' · already ingested' : '';
                    const draftReady = run.draftStatus === 'ready' && run.draftId;
                    return (
                      <div class="run-row">
                        <button class="run-link" onClick={() => scrollToRun(run.runId)}>
                          <span class="run-title">
                            {run.postUrl
                              ? run.postUrl
                              : `Run ${run.runId.slice(0, 8)}${progress}${duplicate}`}
                          </span>
                          <span class="run-meta">
                            {run.createdAt ? formatTimestamp(run.createdAt) : 'Just now'}
                          </span>
                        </button>
                        <span class={`run-status ${run.status}`}>{run.status}</span>
                        <div class="run-actions">
                          <Show
                            when={draftReady}
                            fallback={
                              <span class="muted">
                                {run.status === 'missing' || run.status === 'failed'
                                  ? run.errorMessage ||
                                    (run.status === 'failed' ? 'Run failed' : 'Run missing')
                                  : run.draftStatus
                                    ? `Draft: ${run.draftStatus}`
                                    : 'Draft pending'}
                              </span>
                            }
                          >
                            <Button
                              variant="primary"
                              size="sm"
                              onClick={(event) => {
                                event.stopPropagation();
                                handleReviewDraft(run);
                              }}
                            >
                              Review
                            </Button>
                          </Show>
                          <Button
                            variant="danger"
                            size="sm"
                            onClick={(event) => {
                              event.stopPropagation();
                              void handleDeleteRun(run);
                            }}
                          >
                            {run.draftId ? 'Delete' : 'Clear'}
                          </Button>
                        </div>
                      </div>
                    );
                  }}
                </For>
              </Show>
            </div>
          </section>

          <form
            class="options-grid drawer-section"
            onSubmit={async (event) => {
              event.preventDefault();
              await saveSettings({
                apiBaseUrl: settings().apiBaseUrl,
                webAppOrigin: settings().webAppOrigin,
                debugDomSnapshot: settings().debugDomSnapshot,
              });
              setSettingsStatus('Saved.');
              setTimeout(() => setSettingsStatus(null), 2000);
            }}
          >
            <div>
              <h3>Configuration</h3>
              <p class="muted">Local URLs and diagnostics.</p>
            </div>
            <div class="field">
              <label for="api-base">API Base URL</label>
              <input
                id="api-base"
                type="text"
                value={settings().apiBaseUrl}
                onInput={(event) =>
                  setSettings((current) => ({ ...current, apiBaseUrl: event.currentTarget.value }))
                }
                required
              />
            </div>
            <div class="field">
              <label for="web-origin">Web App Origin</label>
              <input
                id="web-origin"
                type="text"
                value={settings().webAppOrigin}
                onInput={(event) =>
                  setSettings((current) => ({
                    ...current,
                    webAppOrigin: event.currentTarget.value,
                  }))
                }
                required
              />
            </div>
              <label class="field checkbox-field">
                <span>Debug DOM snapshot logging</span>
                <input
                  type="checkbox"
                  checked={settings().debugDomSnapshot}
                onChange={(event) =>
                  setSettings((current) => ({
                    ...current,
                    debugDomSnapshot: event.currentTarget.checked,
                  }))
                }
              />
            </label>
            <div class="drawer-actions">
              <Button variant="primary" size="sm" type="submit">
                Save settings
              </Button>
              <Show when={settingsStatus()}>
                <span class="muted">{settingsStatus()}</span>
              </Show>
            </div>
          </form>
        </aside>
      </Show>
    </main>
  );
}

render(() => <SidePanelApp />, document.getElementById('app')!);
