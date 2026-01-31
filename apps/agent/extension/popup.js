function sendMessage(message) {
  return new Promise((resolve) => {
    chrome.runtime.sendMessage(message, (response) => resolve(response));
  });
}

let cachedSettings = null;
let cachedAuth = null;

function setText(id, text) {
  const el = document.getElementById(id);
  if (el) {
    el.textContent = text;
  }
}

function buildRunCard(run, webAppOrigin) {
  const card = document.createElement('div');
  card.className = 'run-card';

  const header = document.createElement('div');
  header.className = 'run-row';

  const title = document.createElement('div');
  title.innerHTML = `<strong>${run.mode === 'manual' ? 'Manual' : 'Agentic'} run</strong>`;

  const status = document.createElement('div');
  status.className = `run-status ${run.status}`;
  status.textContent = run.status;

  header.appendChild(title);
  header.appendChild(status);

  const meta = document.createElement('div');
  meta.className = 'muted';
  const progress = typeof run.progress === 'number' ? ` · ${run.progress}%` : '';
  const duplicate = run.idempotencyHit ? ' · already ingested' : '';
  meta.textContent = run.postUrl
    ? `${run.postUrl}${progress}${duplicate}`
    : `Run ${run.runId.slice(0, 8)}${progress}${duplicate}`;

  const actions = document.createElement('div');
  actions.className = 'run-actions';

  const draftReady = run.draftStatus === 'ready' && run.draftId;
  if (draftReady) {
    const reviewButton = document.createElement('button');
    reviewButton.textContent = 'Review draft';
    reviewButton.addEventListener('click', () => {
      const url = `${webAppOrigin}/?upload=1&draftId=${encodeURIComponent(run.draftId)}`;
      chrome.tabs.create({ url, active: true });
    });
    actions.appendChild(reviewButton);
  } else {
    const note = document.createElement('span');
    note.className = 'muted';
    if (run.status === 'missing' || run.status === 'failed') {
      const fallback = run.status === 'failed' ? 'Run failed' : 'Run missing';
      note.textContent = run.errorMessage || fallback;
    } else {
      note.textContent = run.draftStatus ? `Draft: ${run.draftStatus}` : 'Draft pending';
    }
    actions.appendChild(note);
  }

  const deleteButton = document.createElement('button');
  deleteButton.className = 'danger';
  deleteButton.textContent = run.draftId ? 'Delete draft' : 'Clear run';
  deleteButton.addEventListener('click', async () => {
    const confirmText = run.draftId
      ? 'Delete this draft and remove the run from the extension? This cannot be undone.'
      : 'Remove this run from the extension?';
    if (!window.confirm(confirmText)) return;
    if (run.runId) {
      await sendMessage({
        type: 'runs:delete',
        payload: { runId: run.runId, deleteDraft: Boolean(run.draftId) },
      });
      stopEventStream(run.runId);
      void renderRuns();
    }
  });
  actions.appendChild(deleteButton);

  card.appendChild(header);
  card.appendChild(meta);
  card.appendChild(actions);
  return card;
}

async function renderRuns() {
  const runsList = document.getElementById('runs-list');
  if (!runsList) return;
  runsList.innerHTML = '';

  const settings = await loadSettings();
  const response = await sendMessage({ type: 'runs:list' });
  const runs = response?.runs || [];

  if (!runs.length) {
    const empty = document.createElement('p');
    empty.className = 'muted empty';
    empty.textContent = 'No runs yet.';
    runsList.appendChild(empty);
    return;
  }

  runs.forEach((run) => {
    runsList.appendChild(buildRunCard(run, settings.webAppOrigin));
  });
  runs.forEach(startEventStream);
}

async function refreshRuns() {
  await sendMessage({ type: 'runs:refresh' });
  await renderRuns();
}

const streamControllers = new Map();

function stopEventStream(runId) {
  const controller = streamControllers.get(runId);
  if (controller) {
    controller.abort();
    streamControllers.delete(runId);
  }
}

async function startEventStream(run) {
  if (!run || streamControllers.has(run.runId)) return;
  if (run.status === 'compiled' || run.status === 'failed') return;
  const auth = await sendMessage({ type: 'auth:get' });
  const token = auth?.auth?.accessToken;
  if (!token) return;
  const settings = await loadSettings();
  const controller = new AbortController();
  streamControllers.set(run.runId, controller);

  fetch(`${settings.apiBaseUrl}/api/agentic/runs/${run.runId}/events`, {
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: 'text/event-stream',
    },
    signal: controller.signal,
  })
    .then((response) => {
      if (!response.ok || !response.body) {
        streamControllers.delete(run.runId);
        if (response.status === 404) {
          sendMessage({
            type: 'runs:update',
            payload: {
              runId: run.runId,
              updates: {
                status: 'missing',
                progress: 100,
                errorMessage: 'Run not found (server restarted)',
              },
            },
          }).then(renderRuns);
        }
        return;
      }
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      const readChunk = () =>
        reader.read().then(({ done, value }) => {
          if (done) {
            streamControllers.delete(run.runId);
            return;
          }
          buffer += decoder.decode(value, { stream: true });
          const parts = buffer.split('\n\n');
          buffer = parts.pop() || '';
          parts.forEach((part) => {
            const lines = part.split('\n');
            const dataLine = lines.find((line) => line.startsWith('data:'));
            if (!dataLine) return;
            const jsonPayload = dataLine.replace(/^data:\\s*/, '');
            try {
              const event = JSON.parse(jsonPayload);
              const updates = {};
              if (event.type === 'status') {
                updates.status = event.status;
                updates.progress = event.progress ?? null;
              }
              if (event.type === 'run_event' && event.event?.type === 'run_completed') {
                updates.status = event.event.payload?.status || run.status;
                updates.progress = 100;
              }
              if (Object.keys(updates).length > 0) {
                sendMessage({
                  type: 'runs:update',
                  payload: { runId: run.runId, updates },
                }).then(renderRuns);
              }
            } catch {
              // Ignore malformed events.
            }
          });
          return readChunk();
        });

      return readChunk();
    })
    .catch(() => {
      streamControllers.delete(run.runId);
    });
}

async function renderAuth() {
  const response = await sendMessage({ type: 'auth:get' });
  const auth = response?.auth || null;
  cachedAuth = auth;
  const authAction = document.getElementById('auth-action');
  if (!authAction) return;

  if (auth && auth.accessToken) {
    const label = auth.userEmail ? `Connected · ${auth.userEmail}` : 'Connected';
    setText('auth-status', label);
    authAction.textContent = 'Sign out';
    authAction.classList.remove('primary');
    authAction.classList.add('ghost');
  } else {
    setText('auth-status', 'Not connected');
    authAction.textContent = 'Connect';
    authAction.classList.add('primary');
    authAction.classList.remove('ghost');
  }
}

async function init() {
  const settings = await loadSettings();
  cachedSettings = settings;
  const modeInputs = document.querySelectorAll('input[name="mode"]');
  modeInputs.forEach((input) => {
    input.checked = input.value === settings.ingestMode;
    input.addEventListener('change', async (event) => {
      const value = event.target.value;
      await saveSettings({ ingestMode: value });
    });
  });

  const authAction = document.getElementById('auth-action');
  if (authAction) {
    authAction.addEventListener('click', async () => {
      if (cachedAuth?.accessToken) {
        await sendMessage({ type: 'auth:clear' });
        await renderAuth();
        return;
      }
      const response = await sendMessage({ type: 'auth:connect' });
      if (response?.error) {
        setText('auth-status', response.error);
      }
    });
  }

  const refreshButton = document.getElementById('refresh-runs');
  if (refreshButton) {
    refreshButton.addEventListener('click', refreshRuns);
  }

  const settingsButton = document.getElementById('open-settings');
  if (settingsButton) {
    settingsButton.addEventListener('click', () => chrome.runtime.openOptionsPage());
  }

  chrome.storage.onChanged.addListener(() => {
    void loadSettings().then((next) => {
      cachedSettings = next;
    });
    void renderAuth();
    void renderRuns();
  });

  await renderAuth();
  await refreshRuns();
  const response = await sendMessage({ type: 'runs:list' });
  (response?.runs || []).forEach(startEventStream);
}

document.addEventListener('DOMContentLoaded', () => {
  void init();
});
