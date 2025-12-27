import { render, type Component } from 'solid-js/web';

/**
 * Island Registry
 * 
 * Register Solid components that can be mounted into Jinja2 templates.
 * Uses lazy loading for code splitting.
 */
type IslandLoader = () => Promise<{ default: Component<any> }>;

const islands: Record<string, IslandLoader> = {};

/**
 * Register an island component for lazy loading
 */
export function registerIsland(name: string, loader: IslandLoader): void {
  islands[name] = loader;
}

/**
 * Mount a single island by element
 */
async function mountIsland(element: Element): Promise<void> {
  const islandName = element.getAttribute('data-island');
  if (!islandName) return;

  const loader = islands[islandName];
  if (!loader) {
    console.warn(`[Islands] Unknown island: ${islandName}`);
    return;
  }

  try {
    // Parse props from data-props attribute (JSON)
    const propsAttr = element.getAttribute('data-props');
    const props = propsAttr ? JSON.parse(propsAttr) : {};

    // Load and render the component
    const { default: Component } = await loader();
    render(() => <Component {...props} />, element);

    // Mark as mounted
    element.setAttribute('data-island-mounted', 'true');
  } catch (error) {
    console.error(`[Islands] Failed to mount ${islandName}:`, error);
  }
}

/**
 * Mount all islands on the page
 * Call this on DOMContentLoaded or after HTMX swaps
 */
export function mountAllIslands(): void {
  const islandElements = document.querySelectorAll('[data-island]:not([data-island-mounted])');
  islandElements.forEach(mountIsland);
}

/**
 * Initialize islands system
 * Sets up automatic mounting and mutation observer for dynamic content
 */
export function initIslands(): void {
  // Mount existing islands
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', mountAllIslands);
  } else {
    mountAllIslands();
  }

  // Watch for dynamically added islands (e.g., from HTMX)
  const observer = new MutationObserver((mutations) => {
    for (const mutation of mutations) {
      for (const node of mutation.addedNodes) {
        if (node instanceof Element) {
          // Check if the added node is an island
          if (node.hasAttribute('data-island') && !node.hasAttribute('data-island-mounted')) {
            mountIsland(node);
          }
          // Check for islands within the added node
          const nestedIslands = node.querySelectorAll('[data-island]:not([data-island-mounted])');
          nestedIslands.forEach(mountIsland);
        }
      }
    }
  });

  observer.observe(document.body, {
    childList: true,
    subtree: true,
  });
}

/**
 * Get app configuration from server-rendered JSON
 */
export function getAppConfig(): Record<string, unknown> {
  const configEl = document.getElementById('app-config');
  if (!configEl) return {};
  
  try {
    return JSON.parse(configEl.textContent || '{}');
  } catch {
    return {};
  }
}
