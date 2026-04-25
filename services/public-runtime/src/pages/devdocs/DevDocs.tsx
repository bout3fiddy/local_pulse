/**
 * `/dev` developer docs page. Renders the MCP API and CLI section tabs
 * side-by-side inside a shared page shell, plus the CLI token setup modal.
 * Consumer: `src/App.tsx` (lazy-loaded on `/dev` and `/mcp-api` redirect).
 */

import { createMemo, createSignal, For, onMount, Show } from "solid-js";
import { useAuth } from "@/stores/auth";
import { Button } from "@/design-system/primitives/Button";
import ModalShell from "@/design-system/primitives/ModalShell";
import { Header, Footer } from "@/components/layout";
import { CopyIcon } from "@/components/icons";
import {
  buildAgentReference,
  CHARTER_NAV_ITEMS,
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
import { useCliTokenManager } from "@/pages/devdocs/mcp/useMcpTokenManager";
import { useAdvancedSettings } from "@/pages/devdocs/useAdvancedSettings";
import { copyMcpText } from "@/pages/devdocs/mcp/copyMcpText";
import {
  QuadrantGroupHeader,
  TokenSetupContent,
} from "@/pages/devdocs/DevDocsPrimitives";
import { McpDocSections } from "@/pages/devdocs/mcp/McpDocSections";
import { CliDocSections } from "@/pages/devdocs/cli/CliDocSections";
import { isReferenceCommandSection } from "@/pages/devdocs/cli/ReferenceCommandsSection";
import { CharterSection } from "@/pages/devdocs/cli/CharterSection";
import { DeviceApprovalCard } from "@/pages/devdocs/auth/DeviceApprovalCard";
import type { McpDeploymentInfo } from "@/pages/devdocs/mcp/mcpDeploymentTypes";
import { usePageTitle } from "@/hooks/usePageTitle";

/**
 * True when `item` is the active sidebar/tab entry for `currentId` — either
 * a direct match, or an ancestor of a deeper sub-page. Two separators count:
 * `:` (devdocs section → sub-page, e.g. `cli-ref-commands` ← `cli-ref-commands:drafts`)
 * and `.` (CLI parent command → subcommand, e.g. `cli-ref-commands:drafts` ←
 * `cli-ref-commands:drafts.lint`). Without the `.` case, intermediate parent
 * commands like `auth` / `drafts` / `config` would lose their sidebar
 * highlight whenever a subcommand page is active.
 */
const isSectionActive = (item: NavItem, currentId: NavSectionId): boolean =>
  item.id === currentId ||
  currentId.startsWith(`${item.id}:`) ||
  currentId.startsWith(`${item.id}.`);

/**
 * Mobile tab strips must not flood with hidden sub-items (e.g. per-command
 * pages under `cli-ref-commands`). Sub-items carry `parentId`; top-level
 * entries don't.
 */
const isTopLevelSection = (item: NavItem): boolean =>
  !("parentId" in item) || !item.parentId;

/**
 * Map a URL hash to the owning tab + section. Used to resolve direct visits
 * like `/dev#cli-ref-commands:search` — without this, deep-link URLs would
 * always land on the default MCP tab regardless of hash.
 */
export const resolveTabFromHash = (
  hash: string,
): { tab: DevDocsTab; section: NavSectionId } | null => {
  const id = hash.replace(/^#/, "");
  if (!id) return null;
  if (MCP_SECTION_ITEMS.some((i) => i.id === id)) return { tab: "mcp", section: id };
  if (CLI_SECTION_ITEMS.some((i) => i.id === id)) return { tab: "cli", section: id };
  if (CHARTER_NAV_ITEMS.some((i) => i.id === id)) return { tab: "charter", section: id };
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
  usePageTitle(() => 'Developers');
  const { session, isAuthenticated, user } = useAuth();
  const [tokenDialogOpen, setTokenDialogOpen] = createSignal(false);
  const [activeTab, setActiveTab] = createSignal<DevDocsTab>("mcp");
  const [activeSection, setActiveSection] = createSignal<NavSectionId>(
    "mcp-tutorial-first-search",
  );

  const TAB_DEFAULT_SECTION: Record<DevDocsTab, NavSectionId> = {
    mcp: "mcp-tutorial-first-search",
    cli: "cli-tutorial-install",
    charter: CHARTER_NAV_ITEMS[0]?.id ?? "architecture",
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
  /** Sidebar-rendered nav (includes quadrant group headers). */
  const tabNavItems: Record<DevDocsTab, readonly NavItem[]> = {
    mcp: NAV_ITEMS,
    cli: CLI_NAV_ITEMS,
    charter: CHARTER_NAV_ITEMS,
  };
  /** Section-only nav used for prev/next (group headers filtered out). */
  const tabSectionItems: Record<DevDocsTab, readonly NavItem[]> = {
    mcp: MCP_SECTION_ITEMS,
    cli: CLI_SECTION_ITEMS,
    charter: CHARTER_NAV_ITEMS,
  };
  const tabLabel: Record<DevDocsTab, string> = {
    mcp: "MCP",
    cli: "CLI",
    charter: "Charter",
  };

  const {
    runWithoutScrollJump,
  } = useAdvancedSettings();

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
  const {
    createToken,
    error,
    formatTokenExpiry,
    loading,
    newToken,
    revokeToken,
    revokingTokenId,
    tokens,
  } = useCliTokenManager({
    isAuthenticated,
    session,
    user,
  });

  const envExample = createMemo(
    () => `export LOCAL_PULSE_MCP_URL="${serverUrl()}"
export LP_API_URL="${cliApiUrl()}"
# Set LP_TOKEN after creating a CLI token if you plan to submit uploads.`,
  );

  const tokenButtonLabel = () =>
    isAuthenticated() ? "CLI Token Setup" : "Sign In for Token";

  const handleTokenClick = () =>
    runWithoutScrollJump(() => setTokenDialogOpen(true));

  const handleCopyReference = () =>
    runWithoutScrollJump(() => {
      void copyMcpText(agentReference(), "Developer reference copied");
    });

  function CtaButtons() {
    return (
      <>
        <Button class="mcp-token-cta" onClick={handleTokenClick}>
          {tokenButtonLabel()}
        </Button>
        <Button
          class="mcp-token-cta-secondary"
          title="Copy developer reference to clipboard"
          aria-label="Copy developer reference to clipboard"
          onClick={handleCopyReference}
        >
          <CopyIcon class="mcp-copy-reference-icon" />
          Copy Reference
        </Button>
      </>
    );
  }

  const currentNavItems = createMemo(() => tabNavItems[activeTab()]);
  const currentSectionItems = createMemo(() => tabSectionItems[activeTab()]);

  // Collapse state for the CLI `cli-ref-commands` tree is kept separate from
  // `activeSection` — folding the sidebar branch is orthogonal to navigation,
  // so clicking "All commands" can both toggle the fold and route to the
  // overview in one gesture.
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

  const agentReference = createMemo(() => buildAgentReference(serverUrl()));

  return (
    <>
      <a href="#main-content" class="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-50 focus:px-4 focus:py-2 focus:bg-background focus:text-foreground focus:rounded focus:shadow-lg">
        Skip to content
      </a>
      {/* Agent-readable reference — hidden from visual users, available in DOM for scrapers/agents */}
      <pre class="sr-only" aria-hidden="true" data-agent-reference>{agentReference()}</pre>
      <Header />
      <div class="page-content-shell">
      <div class="mcp-flat w-full mx-auto max-w-7xl px-4 md:px-12 py-8" id="main-content">

        {/* Renders only when ?user_code=... is present — top-of-page so a
            CLI-pairing landing is the first thing the operator sees. */}
        <DeviceApprovalCard />

        <header class="mb-4">
          <div class="mcp-header-top">
            <h1 class="mcp-title font-semibold tracking-tight">
              Developer Reference
              <Show when={activeTab() === "cli"}>
                <span class="mcp-version-chip" aria-label={`CLI version ${CLI_VERSION}`}>
                  CLI v{CLI_VERSION}
                </span>
              </Show>
            </h1>
            <p class="mcp-body text-muted-foreground">
              Connect MCP clients for read-only event discovery, or use the <code>localpulse</code> CLI to publish and manage event posters.
            </p>
          </div>
          {/* Mobile doc type + section selector — hidden on desktop */}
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

        <ModalShell
          open={tokenDialogOpen()}
          onOpenChange={setTokenDialogOpen}
          lockScroll={false}
          restoreFocusOnClose={false}
          contentClass="modal-content mcp-token-dialog w-[min(96vw,32.5rem)] max-h-[88vh] overflow-y-auto p-0"
        >
          <div class="mcp-token-dialog-header">
            <div class="mcp-token-dialog-header-row">
              <div class="mcp-token-dialog-copy">
                <h2 class="mcp-subsection-title mcp-token-dialog-title">
                  CLI Token Setup
                </h2>
                <p class="mcp-token-dialog-description">
                  Create and manage CLI tokens for localpulse events publish and localpulse events search.
                </p>
              </div>
              <button
                type="button"
                class="mcp-token-dialog-close"
                onClick={() => setTokenDialogOpen(false)}
                aria-label="Close dialog"
              >
                ✕
              </button>
            </div>
          </div>
          <div class="mcp-token-dialog-body">
            <TokenSetupContent
              isAuthenticated={isAuthenticated}
              loading={loading}
              createToken={createToken}
              newToken={newToken}
              tokens={tokens}
              error={error}
              revokeToken={revokeToken}
              revokingTokenId={revokingTokenId}
              formatTokenExpiry={formatTokenExpiry}
              runWithoutScrollJump={runWithoutScrollJump}
            />
          </div>
        </ModalShell>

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
              <nav aria-label={`${tabLabel[activeTab()]} contents`} class="mt-4">
                <ul class="space-y-1">
                  <For each={currentNavItems()}>
                    {(item) => (
                      <Show
                        when={isNavSectionLink(item)}
                        fallback={<QuadrantGroupHeader quadrant={item.quadrant} />}
                      >
                        <Show when={!isItemHiddenByAllCommandsCollapse(item)}>
                          <li>
                            <a
                              href={`#${item.id}`}
                              class={`mcp-sidebar-link block px-2 py-1.5 text-sm ${
                                isSectionActive(item, activeSection())
                                  ? "mcp-sidebar-link-active"
                                  : ""
                              }`}
                              data-depth={
                                "depth" in item && item.depth ? item.depth : 0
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
                <CtaButtons />
                <p class="mcp-sidebar-cta-note">
                  Most agents don't need Copy Reference — they can discover
                  the CLI via <code>--help</code>. See the agent tutorial.
                </p>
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
              <Show when={activeTab() === "charter"}>
                <CharterSection
                  activeSection={activeSection}
                  setActiveSection={setActiveSection}
                  prevSection={prevSection}
                  nextSection={nextSection}
                />
              </Show>

            </main>
          </div>

        </div>
      </div>
        {/* Mobile-only sticky CTA strip — sidebar hidden on mobile */}
        <div class="mcp-mobile-cta-strip">
          <CtaButtons />
        </div>
        <Footer />
      </div>
    </>
  );
}

export default DevDocs;
