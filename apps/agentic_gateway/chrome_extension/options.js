async function init() {
  const settings = await loadSettings();
  const apiInput = document.getElementById('api-base');
  const webInput = document.getElementById('web-origin');
  const status = document.getElementById('status');

  apiInput.value = settings.apiBaseUrl;
  webInput.value = settings.webAppOrigin;

  const form = document.getElementById('settings-form');
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    await saveSettings({
      apiBaseUrl: apiInput.value,
      webAppOrigin: webInput.value,
    });
    status.textContent = 'Saved! Reconnect in the popup if auth breaks.';
  });
}

document.addEventListener('DOMContentLoaded', () => {
  void init();
});
