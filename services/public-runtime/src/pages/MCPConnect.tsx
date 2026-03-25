import {
  createMemo,
  createSignal,
  For,
  Show,
} from "solid-js";
import { useAuth } from "@/stores/auth";
import { Button } from "@design-system/components/solidui/button";
import ModalShell from "@/components/ui/ModalShell";
import { Header, Footer } from "@/components/layout";
import FilterChipTrack from "@/components/FilterChipTrack";
import {
  NAV_ITEMS,
  type SnippetKey,
  CLI_NAV_ITEMS,
  type NavSectionId,
  TOOL_DOCS,
} from "@/content/mcp/referenceContent";
import { useCliTokenManager } from "@/pages/mcp/useMcpTokenManager";
import { useAdvancedSettings } from "@/pages/mcp/useAdvancedSettings";
import { McpDocSections, CliDocSections, TokenSetupContent } from "@/pages/mcp/McpSections";
import type { McpDeploymentInfo } from "@/pages/mcp/mcpDeploymentTypes";

export { resolveActiveNavSection } from "@/pages/mcp/useMcpScrollSpy";
export type {
  McpDeploymentEnvironment,
  McpDeploymentInfo,
} from "@/pages/mcp/mcpDeploymentTypes";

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

function MCPConnect() {
  const { session, isAuthenticated } = useAuth();
  const [activeSnippet, setActiveSnippet] =
    createSignal<SnippetKey>("initialize");
  const [tokenDialogOpen, setTokenDialogOpen] = createSignal(false);
  const [activeTab, setActiveTab] = createSignal<"mcp" | "cli">("mcp");
  const [activeSection, setActiveSection] = createSignal<NavSectionId>("overview");

  const {
    transportEnvelopeOpen,
    setTransportEnvelopeOpen,
    startupChecklistOpen,
    setStartupChecklistOpen,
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
    canRevealFullSecret,
    createToken,
    error,
    formatTokenExpiry,
    loading,
    newToken,
    revokeToken,
    revokingTokenId,
    setShowSecretToken,
    showSecretToken,
    tokenEnvExample,
    tokens,
    visibleTokenValue,
  } = useCliTokenManager({
    isAuthenticated,
    serverUrl: cliApiUrl,
    session,
  });

  const envExample = createMemo(
    () => `export LOCAL_PULSE_MCP_URL="${serverUrl()}"
export LP_API_URL="${cliApiUrl()}"
# Set LP_TOKEN after creating a CLI token if you plan to submit uploads.`,
  );

  // No mcp-flat-page class injection — page uses standard site styles

  const currentNavItems = createMemo(() =>
    activeTab() === "cli" ? CLI_NAV_ITEMS : NAV_ITEMS,
  );

  const prevSection = createMemo(() => {
    const items = currentNavItems();
    const idx = items.findIndex(i => i.id === activeSection());
    return idx > 0 ? items[idx - 1] : null;
  });

  const nextSection = createMemo(() => {
    const items = currentNavItems();
    const idx = items.findIndex(i => i.id === activeSection());
    return idx < items.length - 1 ? items[idx + 1] : null;
  });

  const agentReference = createMemo(() => {
    const toolLines = TOOL_DOCS.map(t =>
      `${t.name}\n  ${t.purpose}\n  Arguments: ${t.arguments.join(", ")}\n  ${t.notes.join(". ")}`
    ).join("\n\n");

    return `Local Pulse Developer Reference

MCP Endpoint: ${serverUrl()}
Transport: JSON-RPC over Streamable HTTP
Auth: Public read-only (no token needed for MCP)

Tools:
${toolLines}

CLI: localpulse
  localpulse auth login --token <token>  Authenticate
  localpulse ingest <file> --research <payload.json>  Submit event poster (draft by default, --force for direct)
  localpulse search <query>  Search events

Token format: lp_cli_<uuid>_<secret>
Token TTL: 30 days, max 1 active per user
Credentials: ~/.config/localpulse/credentials.json
Env vars: LP_TOKEN (auth), LP_API_URL (endpoint override)`;
  });

  return (
    <>
      <a href="#main-content" class="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-50 focus:px-4 focus:py-2 focus:bg-background focus:text-foreground focus:rounded focus:shadow-lg">
        Skip to content
      </a>
      {/* Agent-readable reference — hidden from visual users, available in DOM for scrapers/agents */}
      <div class="sr-only" aria-hidden="true" data-agent-reference>
        <pre>{agentReference()}</pre>
      </div>
      <Header />
      <div style="background-color: var(--color-bg-secondary); min-height: calc(100vh - 64px);">
      <div class="mcp-flat mx-auto max-w-7xl px-4 md:px-12 py-8" id="main-content">

        <header class="mb-4">
          <div class="mcp-header-top">
            <h1 class="mcp-title font-semibold tracking-tight">
              Developer Reference
            </h1>
            <p class="mcp-body text-muted-foreground">
              Connect MCP clients for read-only event discovery, or use the <code>localpulse</code> CLI to ingest and manage event posters.
            </p>
          </div>
          {/* Mobile doc type + section selector — hidden on desktop */}
          <div class="mcp-mobile-doc-selector">
            <div class="mcp-mobile-doc-tabs">
              <button
                class="mcp-mobile-doc-tab"
                data-active={activeTab() === "mcp"}
                onClick={() => { setActiveTab("mcp"); setActiveSection("overview"); }}
              >
                MCP API
              </button>
              <button
                class="mcp-mobile-doc-tab"
                data-active={activeTab() === "cli"}
                onClick={() => { setActiveTab("cli"); setActiveSection("cli-install"); }}
              >
                CLI
              </button>
            </div>
            <FilterChipTrack
              variant="event-filter"
              items={currentNavItems().map(item => ({
                key: item.id,
                label: item.label,
                active: activeSection() === item.id,
                onClick: () => setActiveSection(item.id),
              }))}
            />
          </div>
        </header>

        <ModalShell
          open={tokenDialogOpen()}
          onOpenChange={setTokenDialogOpen}
          lockScroll={false}
          restoreFocusOnClose={false}
          contentClass="modal-content mcp-token-dialog w-[min(96vw,52rem)] max-h-[88vh] overflow-y-auto border border-border bg-background p-0"
        >
          <div class="mcp-token-dialog-header border-b">
            <div class="mcp-token-dialog-header-row">
              <div class="mcp-token-dialog-copy">
                <h2 class="mcp-subsection-title mcp-token-dialog-title">
                  CLI Token Setup
                </h2>
                <p class="mcp-body mcp-token-dialog-description">
                  Create, copy, and review CLI token metadata for `localpulse ingest`
                  and `localpulse status` without leaving this page.
                </p>
              </div>
              <Button
                variant="outline"
                size="sm"
                class="mcp-token-dialog-close"
                onClick={() => setTokenDialogOpen(false)}
                aria-label="Close dialog"
                style="width: 32px; height: 32px; padding: 0; border-radius: 9999px; border: none; background: transparent; font-size: 18px;"
              >
                ✕
              </Button>
            </div>
          </div>
          <div class="mcp-token-dialog-body">
            <TokenSetupContent
              isAuthenticated={isAuthenticated}
              loading={loading}
              createToken={createToken}
              showSecretToken={showSecretToken}
              setShowSecretToken={setShowSecretToken}
              canRevealFullSecret={canRevealFullSecret}
              visibleTokenValue={visibleTokenValue}
              tokenEnvExample={tokenEnvExample}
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
          <div class="grid grid-cols-1 items-start gap-6 md:grid-cols-[13rem_minmax(0,1fr)] lg:grid-cols-[14rem_minmax(0,1fr)]">
            <aside class="mcp-doc-left hidden p-4 sm:p-5 md:block">
              <div class="mcp-sidebar-switcher">
                <button
                  class="mcp-sidebar-switcher-tab"
                  data-active={activeTab() === "mcp"}
                  onClick={() => { setActiveTab("mcp"); setActiveSection("overview"); }}
                >
                  MCP API
                </button>
                <button
                  class="mcp-sidebar-switcher-tab"
                  data-active={activeTab() === "cli"}
                  onClick={() => { setActiveTab("cli"); setActiveSection("cli-install"); }}
                >
                  CLI
                </button>
              </div>
              <nav aria-label={`${activeTab() === "cli" ? "CLI" : "MCP"} contents`} class="mt-4">
                <ul class="space-y-1">
                  <For each={currentNavItems()}>
                    {(item) => (
                      <li>
                        <a
                          href={`#${item.id}`}
                          class={`mcp-sidebar-link block px-2 py-1.5 text-sm ${
                            activeSection() === item.id
                              ? "mcp-sidebar-link-active"
                              : ""
                          }`}
                          aria-current={
                            activeSection() === item.id ? "location" : undefined
                          }
                          onClick={() => setActiveSection(item.id)}
                        >
                          {item.label}
                        </a>
                      </li>
                    )}
                  </For>
                </ul>
              </nav>
              <div class="mcp-sidebar-actions">
                <Button
                  class="mcp-token-cta"
                  style="width: 100%;"
                  onClick={() =>
                    runWithoutScrollJump(() => setTokenDialogOpen(true))
                  }
                >
                  {isAuthenticated()
                    ? "CLI Token Setup"
                    : "Sign In for Token"}
                </Button>
                <Button
                  class="mcp-token-cta-secondary"
                  style="width: 100%;"
                  title="Copy developer reference to clipboard"
                  aria-label="Copy developer reference to clipboard"
                  onClick={() =>
                    runWithoutScrollJump(() => {
                      void navigator.clipboard.writeText(agentReference());
                    })
                  }
                >
                  <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="1.5" stroke="currentColor" width="14" height="14" style="margin-right: 4px;"><path stroke-linecap="round" stroke-linejoin="round" d="M15.666 3.888A2.25 2.25 0 0 0 13.5 2.25h-3c-1.03 0-1.9.693-2.166 1.638m7.332 0c.055.194.084.4.084.612v0a.75.75 0 0 1-.75.75H9a.75.75 0 0 1-.75-.75v0c0-.212.03-.418.084-.612m7.332 0c.646.049 1.288.11 1.927.184 1.1.128 1.907 1.077 1.907 2.185V19.5a2.25 2.25 0 0 1-2.25 2.25H6.75A2.25 2.25 0 0 1 4.5 19.5V6.257c0-1.108.806-2.057 1.907-2.185a48.208 48.208 0 0 1 1.927-.184" /></svg>
                  Copy Reference
                </Button>
              </div>
            </aside>

            <main class="mcp-doc-main min-w-0 md:p-0">
              <Show when={activeTab() === "mcp"}>
                <McpDocSections
                  activeSection={activeSection}
                  setActiveSection={setActiveSection}
                  activeSnippet={activeSnippet}
                  setActiveSnippet={setActiveSnippet}
                  deployment={deployment}
                  serverUrl={serverUrl}
                  envExample={envExample}
                  transportEnvelopeOpen={transportEnvelopeOpen}
                  setTransportEnvelopeOpen={setTransportEnvelopeOpen}
                  startupChecklistOpen={startupChecklistOpen}
                  setStartupChecklistOpen={setStartupChecklistOpen}
                  runWithoutScrollJump={runWithoutScrollJump}
                />
              </Show>
              <Show when={activeTab() === "cli"}>
                <CliDocSections activeSection={activeSection} runWithoutScrollJump={runWithoutScrollJump} />
              </Show>

              {/* Bottom navigation + actions */}
              <nav class="mcp-bottom-nav" aria-label="Section navigation">
                <div class="mcp-prev-next">
                  <Show when={prevSection()} fallback={<span />}>
                    {(prev) => (
                      <button
                        class="mcp-prev-next-btn"
                        onClick={() => setActiveSection(prev().id)}
                      >
                        <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="2" stroke="currentColor" width="14" height="14"><path stroke-linecap="round" stroke-linejoin="round" d="M15.75 19.5 8.25 12l7.5-7.5" /></svg>
                        {prev().label}
                      </button>
                    )}
                  </Show>
                  <Show when={nextSection()}>
                    {(next) => (
                      <button
                        class="mcp-prev-next-btn"
                        onClick={() => setActiveSection(next().id)}
                      >
                        {next().label}
                        <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="2" stroke="currentColor" width="14" height="14"><path stroke-linecap="round" stroke-linejoin="round" d="m8.25 4.5 7.5 7.5-7.5 7.5" /></svg>
                      </button>
                    )}
                  </Show>
                </div>
                <div class="mcp-mobile-actions">
                  <Button
                    class="mcp-token-cta"
                    style="flex: 1;"
                    onClick={() =>
                      runWithoutScrollJump(() => setTokenDialogOpen(true))
                    }
                  >
                    {isAuthenticated()
                      ? "CLI Token Setup"
                      : "Sign In for Token"}
                  </Button>
                  <Button
                    class="mcp-token-cta-secondary"
                    style="flex: 1;"
                    title="Copy developer reference to clipboard"
                    aria-label="Copy developer reference to clipboard"
                    onClick={() =>
                      runWithoutScrollJump(() => {
                        void navigator.clipboard.writeText(agentReference());
                      })
                    }
                  >
                    <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="1.5" stroke="currentColor" width="14" height="14" style="margin-right: 4px;"><path stroke-linecap="round" stroke-linejoin="round" d="M15.666 3.888A2.25 2.25 0 0 0 13.5 2.25h-3c-1.03 0-1.9.693-2.166 1.638m7.332 0c.055.194.084.4.084.612v0a.75.75 0 0 1-.75.75H9a.75.75 0 0 1-.75-.75v0c0-.212.03-.418.084-.612m7.332 0c.646.049 1.288.11 1.927.184 1.1.128 1.907 1.077 1.907 2.185V19.5a2.25 2.25 0 0 1-2.25 2.25H6.75A2.25 2.25 0 0 1 4.5 19.5V6.257c0-1.108.806-2.057 1.907-2.185a48.208 48.208 0 0 1 1.927-.184" /></svg>
                    Copy Reference
                  </Button>
                </div>
              </nav>
            </main>
          </div>
        </div>
      </div>
        <Footer />
      </div>
    </>
  );
}

export default MCPConnect;
