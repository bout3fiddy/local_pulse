function sendMessage(message) {
  return new Promise((resolve) => {
    chrome.runtime.sendMessage(message, (response) => resolve(response));
  });
}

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
  meta.textContent = run.postUrl ? run.postUrl : `Run ${run.runId.slice(0, 8)}`;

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
    note.textContent = run.draftStatus ? `Draft: ${run.draftStatus}` : 'Draft pending';
    actions.appendChild(note);
  }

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
}

async function refreshRuns() {
  await sendMessage({ type: 'runs:refresh' });
  await renderRuns();
}

async function renderAuth() {
  const response = await sendMessage({ type: 'auth:get' });
  const auth = response?.auth || null;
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
      const auth = await sendMessage({ type: 'auth:get' });
      if (auth?.auth?.accessToken) {
        await sendMessage({ type: 'auth:clear' });
        await renderAuth();
        return;
      }
      await sendMessage({ type: 'auth:connect' });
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
    void renderAuth();
    void renderRuns();
  });

  await renderAuth();
  await refreshRuns();
}

document.addEventListener('DOMContentLoaded', () => {
  void init();
});
