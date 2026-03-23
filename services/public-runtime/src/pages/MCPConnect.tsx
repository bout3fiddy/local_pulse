import {
  createEffect,
  createMemo,
  createSignal,
  For,
  Show,
  onCleanup,
} from "solid-js";
import { useAuth } from "@/stores/auth";
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbSeparator,
} from "@design-system/components/solidui/breadcrumb";
import { Button } from "@design-system/components/solidui/button";
import ModalShell from "@/components/ui/ModalShell";
import { Header, Footer } from "@/components/layout";
import {
  ADVANCED_USE_CASE_POINTS,
  ADVANCED_USE_CASE_SUMMARY,
  AUTHENTICATION_POINTS,
  type CodeLang,
  ERROR_POINTS,
  FAQ_DOC_POINTS,
  LIMIT_ROWS,
  MESSAGE_ENVELOPE_EXAMPLE,
  NAV_ITEMS,
  OVERVIEW_AT_A_GLANCE,
  OVERVIEW_USAGE_EXAMPLES,
  QUICKSTART_SETUP_POINTS,
  QUICKSTART_SNIPPETS,
  SECURITY_POINTS,
  type SnippetKey,
  STARTUP_CHECKLIST_POINTS,
  TOOL_DOCS,
  TRANSPORT_POINTS,
  WORKFLOW_SNIPPETS,
  CLI_NAV_ITEMS,
} from "@/content/mcp/referenceContent";
import { useMcpScrollSpy } from "@/pages/mcp/useMcpScrollSpy";
import { copyMcpText } from "@/pages/mcp/copyMcpText";
import { useCliTokenManager } from "@/pages/mcp/useMcpTokenManager";
import { useAdvancedSettings } from "@/pages/mcp/useAdvancedSettings";
import { McpDocSections, CliDocSections, TokenSetupContent } from "@/pages/mcp/McpSections";
import { Tabs, TabsList, TabsTrigger, TabsContent, TabsIndicator } from "@design-system/components/solidui/tabs";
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

  const {
    mobileContentsOpen,
    setMobileContentsOpen,
    transportEnvelopeOpen,
    setTransportEnvelopeOpen,
    startupChecklistOpen,
    setStartupChecklistOpen,
    runWithoutScrollJump,
  } = useAdvancedSettings();

  const { activeSection, setActiveSection } = useMcpScrollSpy({
    onHashSectionChange: () => setMobileContentsOpen(false),
  });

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

  const llmInstructionsMarkdown = createMemo(() => {
    const lines: string[] = [];
    const append = (...items: string[]) => {
      lines.push(...items);
    };
    const appendNumbered = (items: readonly string[]) => {
      items.forEach((item, index) => append(`${index + 1}. ${item}`));
      append("");
    };
    const appendCodeBlock = (lang: CodeLang, code: string) => {
      append(`\`\`\`${lang}`, code, "```", "");
    };

    append("# Local Pulse MCP API Reference", "");
    append(
      "Instructions for your AI Agent to understand Local Pulse MCP capabilities, limits, and recommended workflows.",
      "",
    );

    append("## Overview", "");
    append(
      "Local Pulse MCP exposes read-only event discovery and ingestion directives through JSON-RPC on Streamable HTTP. Authenticated event submission happens through the `lp` CLI.",
      "",
    );
    append("### At a glance", "");
    OVERVIEW_AT_A_GLANCE.forEach((row, index) => {
      append(`${index + 1}. **${row.topic}**: ${row.detail}`);
    });
    append("");
    append(
      "MCP calls are public and read-only. Use `LP_TOKEN` with the `lp` CLI for authenticated submission and run-status polling.",
      "",
    );

    append("### Usage examples", "");
    OVERVIEW_USAGE_EXAMPLES.forEach((example) => {
      append(`#### ${example.heading}`, "");
      append(example.purpose, "");
      append("Prompt to paste into your AI Agent:", "");
      appendCodeBlock("text", example.prompt);
      append("Typical agent flow:", "");
      appendNumbered(example.agentActions);
      append(`Aftermath: ${example.aftermath}`, "");
    });

    append("### Advanced use cases", "");
    append(ADVANCED_USE_CASE_SUMMARY, "");
    appendNumbered(ADVANCED_USE_CASE_POINTS);

    append("## Quickstart", "");
    appendNumbered(QUICKSTART_SETUP_POINTS(deployment().label, serverUrl()));
    appendCodeBlock("bash", envExample());
    append("### Quickstart command examples", "");
    QUICKSTART_SNIPPETS.forEach((snippet) => {
      append(`#### ${snippet.label}`, "");
      appendCodeBlock("bash", snippet.code);
    });

    append("## Authentication", "");
    appendNumbered(AUTHENTICATION_POINTS);

    append("## Transport Protocol", "");
    appendNumbered(TRANSPORT_POINTS(deployment().label, serverUrl()));
    append("Message envelope example:", "");
    appendCodeBlock("json", MESSAGE_ENVELOPE_EXAMPLE);

    append("## Tool Reference", "");
    TOOL_DOCS.forEach((tool) => {
      append(`### \`${tool.name}\``, "");
      appendNumbered([
        "Auth: none (public read-only MCP)",
        `Purpose: ${tool.purpose}`,
      ]);
      append("Arguments:", "");
      appendNumbered(tool.arguments);
      append("Notes:", "");
      appendNumbered(tool.notes);
    });

    append("## Workflow Recipes", "");
    WORKFLOW_SNIPPETS.forEach((workflow) => {
      append(`### ${workflow.heading}`, "");
      appendCodeBlock("bash", workflow.code);
    });

    append("## Limits & Constraints", "");
    append("| Parameter | Bound | Notes |");
    append("| --- | --- | --- |");
    LIMIT_ROWS.forEach((row) => {
      append(`| \`${row.parameter}\` | ${row.bound} | ${row.notes} |`);
    });
    append("");

    append("## Errors & Troubleshooting", "");
    appendNumbered(ERROR_POINTS);
    append("Startup checklist:", "");
    appendNumbered(STARTUP_CHECKLIST_POINTS);

    append("## Security Model", "");
    appendNumbered(SECURITY_POINTS);

    append("## FAQ", "");
    FAQ_DOC_POINTS.forEach((item) => {
      append(`### ${item.heading}`, "");
      append(item.answer, "");
    });

    append("---", "");
    append("## CLI Reference", "");
    append(
      "The `lp` CLI is a Bun-powered tool for ingesting event posters and searching events from the terminal.",
      "",
    );

    append("### Install", "");
    append("Requires Bun v1.3+. Clone the repo, then:", "");
    appendCodeBlock("bash", "cd packages/lp-cli && bun link");

    append("### Authentication", "");
    append("Create a CLI token on the developer page, then:", "");
    appendCodeBlock("bash", "lp auth login --token <your-token>");

    append("### Ingest", "");
    append(
      "Default: creates a draft for review on the publish dashboard. Use `--force` for direct submission.",
      "",
    );
    appendCodeBlock(
      "bash",
      "# Draft (default)\nlp ingest ./poster.jpg --research research.json\n\n# Direct submission\nlp ingest ./poster.jpg --research research.json --force",
    );

    append("### Search", "");
    appendCodeBlock(
      "bash",
      'lp search "techno amsterdam" --city Amsterdam --date weekend --tz Europe/Amsterdam',
    );

    return lines.join("\n").trim();
  });

  createEffect(() => {
    if (typeof document === "undefined") return;
    document.documentElement.classList.add("mcp-flat-page");
    document.body.classList.add("mcp-flat-page");
    onCleanup(() => {
      document.documentElement.classList.remove("mcp-flat-page");
      document.body.classList.remove("mcp-flat-page");
    });
  });

  return (
    <>
      <Header />
      <div class="mcp-flat mx-auto max-w-7xl px-4 py-8">
        <div class="mb-6">
          <Breadcrumb>
            <BreadcrumbList>
              <BreadcrumbItem>
                <BreadcrumbLink href="/">Local Pulse</BreadcrumbLink>
              </BreadcrumbItem>
              <BreadcrumbSeparator />
              <BreadcrumbItem>
                <BreadcrumbLink current>Developers</BreadcrumbLink>
              </BreadcrumbItem>
            </BreadcrumbList>
          </Breadcrumb>
        </div>

        <header class="mb-6 space-y-4">
          <div class="space-y-3">
            <h1 class="mcp-title font-semibold tracking-tight">
              Developer Reference
            </h1>
            <p class="mcp-body text-muted-foreground max-w-[40rem]">
              Connect MCP clients for read-only event discovery, or use the
              <code>lp</code> CLI to ingest and manage event posters.
            </p>
          </div>

          <div class="flex flex-wrap gap-3">
            <Button
              class="mcp-token-cta"
              onClick={() =>
                runWithoutScrollJump(() => setTokenDialogOpen(true))
              }
            >
              {isAuthenticated()
                ? "Open CLI Token Setup"
                : "Sign In Then Open CLI Token Setup"}
            </Button>
            <Button
              class="mcp-token-cta-secondary"
              title="Copy instructions for your LLM agent to familiarize it with the MCP server and its features."
              onClick={() =>
                runWithoutScrollJump(() => {
                  void copyMcpText(
                    llmInstructionsMarkdown(),
                    "LLM instructions copied.",
                  );
                })
              }
            >
              Copy LLM Instructions
            </Button>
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
                  Create, copy, and review CLI token metadata for `lp ingest`
                  and `lp status` without leaving this page.
                </p>
              </div>
              <Button
                variant="outline"
                size="sm"
                class="mcp-token-dialog-close"
                onClick={() => setTokenDialogOpen(false)}
                aria-label="Close dialog"
              >
                Close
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

        <Tabs
          defaultValue="mcp"
          class="mcp-shell"
          onChange={(value: string) => {
            setActiveSection(value === "cli" ? "cli-install" : "overview");
            window.scrollTo({ top: 0, behavior: "smooth" });
          }}
        >
          <TabsList class="mb-6 w-full justify-start rounded-none border-b bg-transparent p-0">
            <TabsTrigger value="mcp" class="rounded-none border-b-2 border-transparent px-4 py-2.5 text-sm font-medium data-[selected]:font-semibold data-[selected]:border-transparent data-[selected]:bg-transparent data-[selected]:shadow-none transition-colors duration-200">
              MCP API
            </TabsTrigger>
            <TabsTrigger value="cli" class="rounded-none border-b-2 border-transparent px-4 py-2.5 text-sm font-medium data-[selected]:font-semibold data-[selected]:border-transparent data-[selected]:bg-transparent data-[selected]:shadow-none transition-colors duration-200">
              CLI
            </TabsTrigger>
            <TabsIndicator class="bg-[var(--color-action-primary)]" />
          </TabsList>

          <TabsContent value="mcp">
            <div class="grid grid-cols-1 items-start gap-6 md:grid-cols-[13rem_minmax(0,1fr)] lg:grid-cols-[14rem_minmax(0,1fr)]">
              <aside class="mcp-doc-left hidden border border-border p-4 sm:p-5 md:block">
                <div class="space-y-3">
                  <p class="text-xs font-semibold tracking-wide uppercase">
                    Contents
                  </p>
                </div>
                <nav aria-label="MCP contents" class="mt-4">
                  <ul class="space-y-1">
                    <For each={NAV_ITEMS}>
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
              </aside>

              <main class="mcp-doc-main min-w-0 p-4 sm:p-5 md:p-0">
                <McpDocSections
                  activeSection={activeSection}
                  setActiveSection={setActiveSection}
                  activeSnippet={activeSnippet}
                  setActiveSnippet={setActiveSnippet}
                  deployment={deployment}
                  serverUrl={serverUrl}
                  envExample={envExample}
                  mobileContentsOpen={mobileContentsOpen}
                  setMobileContentsOpen={setMobileContentsOpen}
                  transportEnvelopeOpen={transportEnvelopeOpen}
                  setTransportEnvelopeOpen={setTransportEnvelopeOpen}
                  startupChecklistOpen={startupChecklistOpen}
                  setStartupChecklistOpen={setStartupChecklistOpen}
                  runWithoutScrollJump={runWithoutScrollJump}
                />
              </main>
            </div>
          </TabsContent>

          <TabsContent value="cli">
            <div class="grid grid-cols-1 items-start gap-6 md:grid-cols-[13rem_minmax(0,1fr)] lg:grid-cols-[14rem_minmax(0,1fr)]">
              <aside class="mcp-doc-left hidden border border-border p-4 sm:p-5 md:block">
                <div class="space-y-3">
                  <p class="text-xs font-semibold tracking-wide uppercase">
                    Contents
                  </p>
                </div>
                <nav aria-label="CLI contents" class="mt-4">
                  <ul class="space-y-1">
                    <For each={CLI_NAV_ITEMS}>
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
              </aside>

              <main class="mcp-doc-main min-w-0 p-4 sm:p-5 md:p-0">
                <CliDocSections runWithoutScrollJump={runWithoutScrollJump} />
              </main>
            </div>
          </TabsContent>
        </Tabs>
      </div>
      <Footer />
    </>
  );
}

export default MCPConnect;
