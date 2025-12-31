/* @refresh reload */
import { render } from 'solid-js/web';
import App from './App';
import './styles.css';

const SERVICE_WORKER_PATH = '/sw.js';

const root = document.getElementById('root');

if (!root) {
  throw new Error('Root element not found. Make sure there is a <div id="root"></div> in your HTML.');
}

render(() => <App />, root);

if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register(SERVICE_WORKER_PATH).catch(() => {
      // Service worker registration failure is non-critical to the user experience.
    });
  });
}
