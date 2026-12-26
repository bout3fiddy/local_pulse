/**
 * `/dev` developer docs page. Renders read-only MCP and CLI documentation.
 */

import { createMemo, createSignal, For, onMount, Show } from "solid-js";
import { Button } from "@/design-system/primitives/Button";
import { Header, Footer } from "@/components/layout";
import { CopyIcon } from "@/components/icons";
import {
  buildAgentReference,
  CLI_NAV_ITEMS,
  CLI_SECTION_ITEMS,
  CLI_VERSION,
} from "@/content/devdocs/cliContent";
import { MCP_SECTION_ITEMS, NAV_ITEMS } from "@/content/devdocs/mcpContent";
import {
  CLI_REF_COMMANDS_ROOT_ID,
  isNavSectionLink,
  type DevDocsTab,
  type NavItem,
  type NavSectionId,
} from "@/content/devdocs/types";
import { useAdvancedSettings } from "@/pages/devdocs/useAdvancedSettings";
import { copyMcpText } from "@/pages/devdocs/mcp/copyMcpText";
import { QuadrantGroupHeader } from "@/pages/devdocs/DevDocsPrimitives";
import { McpDocSections } from "@/pages/devdocs/mcp/McpDocSections";
import { CliDocSections } from "@/pages/devdocs/cli/CliDocSections";
import { isReferenceCommandSection } from "@/pages/devdocs/cli/ReferenceCommandsSection";
import type { McpDeploymentInfo } from "@/pages/devdocs/mcp/mcpDeploymentTypes";
import { usePageTitle } from "@/hooks/usePageTitle";

const isSectionActive = (item: NavItem, currentId: NavSectionId): boolean =>
  item.id === currentId ||
  currentId.startsWith(`${item.id}:`) ||
  currentId.startsWith(`${item.id}.`);

const isTopLevelSection = (item: NavItem): boolean =>
  !("parentId" in item) || !item.parentId;

export const resolveTabFromHash = (
  hash: string,
): { tab: DevDocsTab; section: NavSectionId } | null => {
  const id = hash.replace(/^#/, "");
  if (!id) return null;
  if (MCP_SECTION_ITEMS.some((i) => i.id === id)) return { tab: "mcp", section: id };
  if (CLI_SECTION_ITEMS.some((i) => i.id === id)) return { tab: "cli", section: id };
  return null;
};

export { resolveActiveNavSection } from "@/pages/devdocs/useDevDocsScrollSpy";
export type {
  McpDeploymentEnvironment,
  McpDeploymentInfo,
} from "@/pages/devdocs/mcp/mcpDeploymentTypes";

const PRODUCTION_MCP_HOST = "localpulse.nl";
const PRODUCTION_MCP_ENDPOINT = `https://${PRODUCTION_MCP_HOST}/mcp`;

const normalizeOrigin = (origin: string): string => origin.replace(/\/+$/, "");

export const resolveMcpDeployment = (
  origin: string,
  hostname: string,
): McpDeploymentInfo => {
  const normalizedOrigin = normalizeOrigin(origin);
  const normalizedHost = hostname.toLowerCase();
  const endpointFromOrigin = `${normalizedOrigin}/mcp`;

  const isLocalHost =
    normalizedHost === "localhost" ||
    normalizedHost === "127.0.0.1" ||
    normalizedHost === "::1" ||
    normalizedHost === "[::1]" ||
    normalizedHost === "host.docker.internal" ||
    normalizedHost.endsWith(".local");
  if (isLocalHost) {
    return {
      environment: "local",
      label: "Local",
      endpoint: endpointFromOrigin,
    };
  }

  const isProductionHost =
    normalizedHost === PRODUCTION_MCP_HOST ||
    normalizedHost === `www.${PRODUCTION_MCP_HOST}`;
  if (isProductionHost) {
    return {
      environment: "production",
      label: "Production",
      endpoint: PRODUCTION_MCP_ENDPOINT,
    };
  }

  return {
    environment: "custom",
    label: "Custom",
    endpoint: endpointFromOrigin,
  };
};

function DevDocs() {
  usePageTitle(() => "CLI & MCP");
  const [activeTab, setActiveTab] = createSignal<DevDocsTab>("mcp");
  const [activeSection, setActiveSection] = createSignal<NavSectionId>(
    "mcp-tutorial-first-query",
  );

  const TAB_DEFAULT_SECTION: Record<DevDocsTab, NavSectionId> = {
    mcp: "mcp-tutorial-first-query",
    cli: "cli-tutorial-install",
  };

  onMount(() => {
    if (typeof window === "undefined") return;
    const resolved = resolveTabFromHash(window.location.hash);
    if (!resolved) return;
    setActiveTab(resolved.tab);
    setActiveSection(resolved.section);
  });

  const switchTab = (tab: DevDocsTab) => {
    setActiveTab(tab);
    setActiveSection(TAB_DEFAULT_SECTION[tab]);
  };

  const tabNavItems: Record<DevDocsTab, readonly NavItem[]> = {
    mcp: NAV_ITEMS,
    cli: CLI_NAV_ITEMS,
  };
  const tabSectionItems: Record<DevDocsTab, readonly NavItem[]> = {
    mcp: MCP_SECTION_ITEMS,
    cli: CLI_SECTION_ITEMS,
  };
  const tabLabel: Record<DevDocsTab, string> = {
    mcp: "MCP",
    cli: "CLI",
  };

  const { runWithoutScrollJump } = useAdvancedSettings();

  const deployment = createMemo<McpDeploymentInfo>(() => {
    if (typeof window === "undefined") {
      return {
        environment: "custom",
        label: "Custom",
        endpoint: "/mcp",
      };
    }
    return resolveMcpDeployment(
      window.location.origin,
      window.location.hostname,
    );
  });
  const serverUrl = createMemo(() => deployment().endpoint);
  const cliApiUrl = createMemo(() => serverUrl().replace(/\/mcp$/, ""));

  const envExample = createMemo(
    () => `export LOCAL_PULSE_MCP_URL="${serverUrl()}"
export LP_API_URL="${cliApiUrl()}"`,
  );

  const agentReference = createMemo(() => buildAgentReference(serverUrl()));

  const handleCopyReference = () =>
    runWithoutScrollJump(() => {
      void copyMcpText(agentReference(), "Developer reference copied");
    });

  const currentNavItems = createMemo(() => tabNavItems[activeTab()]);
  const currentSectionItems = createMemo(() => tabSectionItems[activeTab()]);

  const [allCommandsCollapsed, setAllCommandsCollapsed] = createSignal(false);
  const isItemHiddenByAllCommandsCollapse = (item: NavItem): boolean => {
    if (!allCommandsCollapsed()) return false;
    if (!("parentId" in item) || !item.parentId) return false;
    return isReferenceCommandSection(item.parentId);
  };

  const prevSection = createMemo(() => {
    const items = currentSectionItems();
    const idx = items.findIndex((i) => i.id === activeSection());
    return idx > 0 ? items[idx - 1] : null;
  });

  const nextSection = createMemo(() => {
    const items = currentSectionItems();
    const idx = items.findIndex((i) => i.id === activeSection());
    return idx >= 0 && idx < items.length - 1 ? items[idx + 1] : null;
  });

  return (
    <>
      <a
        href="#main-content"
        class="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-50 focus:px-4 focus:py-2 focus:bg-background focus:text-foreground focus:rounded focus:shadow-lg"
      >
        Skip to content
      </a>
      <pre class="sr-only" aria-hidden="true" data-agent-reference>
        {agentReference()}
      </pre>
      <Header />
      <div class="page-content-shell">
        <div
          class="mcp-flat w-full mx-auto max-w-7xl px-5 md:px-6 xl:px-10 py-8"
          id="main-content"
        >
          <header class="mb-4">
            <div class="mcp-header-top">
              <h1 class="mcp-title font-semibold tracking-tight">
                CLI &amp; MCP Reference
                <Show when={activeTab() === "cli"}>
                  <span
                    class="mcp-version-chip"
                    aria-label={`CLI version ${CLI_VERSION}`}
                  >
                    CLI v{CLI_VERSION}
                  </span>
                </Show>
              </h1>
              <p class="mcp-body text-muted-foreground">
                Public, read-only access to the Local Pulse event catalog via
                MCP, the <code>localpulse</code> CLI, or per-city JSON and
                iCalendar feeds.
              </p>
            </div>
            <div class="mcp-mobile-doc-selector">
              <div class="mcp-mobile-doc-tabs">
                <For each={Object.keys(tabLabel) as DevDocsTab[]}>
                  {(tab) => (
                    <button
                      class="mcp-mobile-doc-tab"
                      data-active={activeTab() === tab}
                      onClick={() => switchTab(tab)}
                    >
                      {tabLabel[tab]}
                    </button>
                  )}
                </For>
              </div>
              <div class="mcp-mobile-section-tabs">
                <For each={currentSectionItems().filter(isTopLevelSection)}>
                  {(item) => (
                    <button
                      class="mcp-mobile-section-tab"
                      data-active={isSectionActive(item, activeSection())}
                      onClick={() => setActiveSection(item.id)}
                    >
                      {item.label}
                    </button>
                  )}
                </For>
              </div>
            </div>
          </header>

          <div class="mcp-shell">
            <div class="grid grid-cols-1 items-stretch gap-6 md:grid-cols-[13rem_minmax(0,1fr)] lg:grid-cols-[14rem_minmax(0,1fr)]">
              <aside class="mcp-doc-left hidden pt-4 pr-4 sm:pt-5 sm:pr-5">
                <div class="mcp-sidebar-nav-sticky">
                  <div class="mcp-sidebar-switcher">
                    <For each={Object.keys(tabLabel) as DevDocsTab[]}>
                      {(tab) => (
                        <button
                          class="mcp-sidebar-switcher-tab"
                          data-active={activeTab() === tab}
                          onClick={() => switchTab(tab)}
                        >
                          {tabLabel[tab]}
                        </button>
                      )}
                    </For>
                  </div>
                  <nav
                    aria-label={`${tabLabel[activeTab()]} contents`}
                    class="mt-4"
                  >
                    <ul class="space-y-1">
                      <For each={currentNavItems()}>
                        {(item) => (
                          <Show
                            when={isNavSectionLink(item)}
                            fallback={
                              <QuadrantGroupHeader quadrant={item.quadrant} />
                            }
                          >
                            <Show
                              when={!isItemHiddenByAllCommandsCollapse(item)}
                            >
                              <li>
                                <a
                                  href={`#${item.id}`}
                                  class={`mcp-sidebar-link block px-2 py-1.5 text-sm ${
                                    isSectionActive(item, activeSection())
                                      ? "mcp-sidebar-link-active"
                                      : ""
                                  }`}
                                  data-depth={
                                    "depth" in item && item.depth
                                      ? item.depth
                                      : 0
                                  }
                                  aria-expanded={
                                    item.id === CLI_REF_COMMANDS_ROOT_ID
                                      ? !allCommandsCollapsed()
                                      : undefined
                                  }
                                  aria-current={
                                    isSectionActive(item, activeSection())
                                      ? "location"
                                      : undefined
                                  }
                                  onClick={() => {
                                    if (item.id === CLI_REF_COMMANDS_ROOT_ID) {
                                      setAllCommandsCollapsed((prev) => !prev);
                                    }
                                    setActiveSection(item.id);
                                  }}
                                >
                                  {item.label}
                                </a>
                              </li>
                            </Show>
                          </Show>
                        )}
                      </For>
                    </ul>
                  </nav>
                  <div class="mcp-sidebar-cta-group">
                    <Button
                      class="mcp-token-cta-secondary"
                      title="Copy developer reference to clipboard"
                      aria-label="Copy developer reference to clipboard"
                      onClick={handleCopyReference}
                    >
                      <CopyIcon class="mcp-copy-reference-icon" />
                      Copy Reference
                    </Button>
                  </div>
                </div>
              </aside>

              <main class="mcp-doc-main min-w-0 sm:pt-5 flex flex-col">
                <Show when={activeTab() === "mcp"}>
                  <McpDocSections
                    activeSection={activeSection}
                    setActiveSection={setActiveSection}
                    prevSection={prevSection}
                    nextSection={nextSection}
                    deployment={deployment}
                    serverUrl={serverUrl}
                    envExample={envExample}
                    runWithoutScrollJump={runWithoutScrollJump}
                  />
                </Show>
                <Show when={activeTab() === "cli"}>
                  <CliDocSections
                    activeSection={activeSection}
                    setActiveSection={setActiveSection}
                    prevSection={prevSection}
                    nextSection={nextSection}
                    runWithoutScrollJump={runWithoutScrollJump}
                  />
                </Show>
              </main>
            </div>
          </div>
        </div>
        <div class="mcp-mobile-cta-strip">
          <Button
            class="mcp-token-cta-secondary"
            title="Copy developer reference to clipboard"
            aria-label="Copy developer reference to clipboard"
            onClick={handleCopyReference}
          >
            <CopyIcon class="mcp-copy-reference-icon" />
            Copy Reference
          </Button>
        </div>
        <Footer />
      </div>
    </>
  );
}

export default DevDocs;
