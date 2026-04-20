import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import {
  asYamlList,
  inlineCodeFromTicks,
  CodeSnippet,
  TokenSetupContent,
} from './DevDocsPrimitives';
import type { CliTokenRecord } from '@/lib/api/mcp';
import { McpDocSections } from './mcp/McpDocSections';
import type { McpDeploymentInfo } from './mcp/mcpDeploymentTypes';
import type { NavSectionId } from '@/content/devdocs/types';

vi.mock('@/stores/auth', () => ({
  useAuth: () => ({
    user: () => null,
    profile: () => null,
    loading: () => false,
    initialized: () => true,
    session: () => null,
    isAuthenticated: () => false,
  }),
  getAccessToken: () => null,
  isAuthBypassed: () => false,
}));

vi.mock('@/lib/api/mcp', () => ({
  listCliTokens: vi.fn(async () => []),
  createCliToken: vi.fn(),
  revokeCliToken: vi.fn(),
}));

describe('asYamlList', () => {
  it('formats items as a YAML-style bulleted list', () => {
    expect(asYamlList(['alpha', 'beta'])).toBe('- alpha\n- beta');
  });

  it('returns empty string for empty array', () => {
    expect(asYamlList([])).toBe('');
  });
});

describe('inlineCodeFromTicks', () => {
  it('renders backtick-wrapped text as <code> elements', () => {
    const { container } = render(() => inlineCodeFromTicks('Use `foo` and `bar` here'));
    const codes = container.querySelectorAll('code');
    expect(codes.length).toBe(2);
    expect(codes[0].textContent).toBe('foo');
    expect(codes[1].textContent).toBe('bar');
  });

  it('renders plain text without code elements', () => {
    const { container } = render(() => inlineCodeFromTicks('no code here'));
    expect(container.querySelectorAll('code').length).toBe(0);
    expect(container.textContent).toBe('no code here');
  });

  it('renders **bold** as <strong>', () => {
    const { container } = render(() =>
      inlineCodeFromTicks('a **draft** is a workspace'),
    );
    const strongs = container.querySelectorAll('strong');
    expect(strongs.length).toBe(1);
    expect(strongs[0].textContent).toBe('draft');
    expect(container.textContent).toBe('a draft is a workspace');
  });

  // Regression: the flat-alternation regex used to consume the inner `code`
  // first, leaving the outer ** unmatched and visible.
  it('renders nested `code` inside **bold**', () => {
    const { container } = render(() =>
      inlineCodeFromTicks('**bold with `code` inside** trailing'),
    );
    const strong = container.querySelector('strong');
    expect(strong).toBeTruthy();
    expect(strong?.querySelector('code')?.textContent).toBe('code');
    expect(container.textContent).toBe('bold with code inside trailing');
    expect(container.textContent).not.toContain('**');
  });
});

describe('CodeSnippet', () => {
  it('renders code content with copy button by default', () => {
    const noop = () => {};
    render(() => (
      <CodeSnippet
        code="echo hello"
        label="Test snippet"
        lang="bash"
        runWithoutScrollJump={noop}
      />
    ));

    expect(screen.getByRole('button', { name: /copy test snippet/i })).toBeInTheDocument();
  });

  it('hides copy button when copyable is false', () => {
    const noop = () => {};
    render(() => (
      <CodeSnippet
        code="echo hello"
        label="Test snippet"
        lang="bash"
        copyable={false}
        runWithoutScrollJump={noop}
      />
    ));

    expect(screen.queryByRole('button', { name: /copy/i })).not.toBeInTheDocument();
  });

  it('applies w-full class for width constraint', () => {
    const noop = () => {};
    const { container } = render(() => (
      <CodeSnippet
        code="test code"
        lang="bash"
        runWithoutScrollJump={noop}
      />
    ));

    const snippet = container.querySelector('.mcp-code');
    expect(snippet).toBeTruthy();
    expect(snippet!.className).toContain('w-full');
  });
});

describe('TokenSetupContent — new-token fallback', () => {
  // Regression (Codex P1): the freshly-minted plaintext was rendered
  // only inside the matching token-list row. If `listCliTokens` failed
  // after `createCliToken` succeeded, `tokens()` was empty and the
  // secret — which the backend only returns once — was permanently
  // stranded. The standalone fallback panel must render the secret
  // whenever it isn't reachable via a row.
  const buildProps = (opts: {
    newToken: string | null;
    tokens: CliTokenRecord[];
  }) => ({
    isAuthenticated: () => true,
    loading: () => false,
    createToken: async () => {},
    newToken: () => opts.newToken,
    tokens: () => opts.tokens,
    error: () => null,
    revokeToken: async () => {},
    revokingTokenId: () => null,
    formatTokenExpiry: () => 'just now',
    runWithoutScrollJump: (fn: () => void) => fn(),
  });

  const buildToken = (prefix: string): CliTokenRecord => ({
    id: `tok_${prefix}`,
    name: 'alpha',
    scopes: ['publish'],
    token_prefix: prefix,
    created_at: '2026-04-20T00:00:00Z',
    expires_at: '2027-04-20T00:00:00Z',
    last_used_at: null,
  });

  it('renders the standalone fallback when tokens() is empty (list refetch failed)', () => {
    const props = buildProps({
      newToken: 'lp_cli_abcd1234_secretblobxxxxxxxxxxxxxx',
      tokens: [],
    });
    render(() => <TokenSetupContent {...props} />);

    const fallback = screen.getByTestId('cli-token-new-fallback');
    expect(fallback).toBeInTheDocument();
    expect(fallback.textContent).toContain(
      'lp_cli_abcd1234_secretblobxxxxxxxxxxxxxx',
    );
    expect(
      screen.getByRole('button', { name: /copy cli token/i }),
    ).toBeInTheDocument();
  });

  it('suppresses the fallback when the new token is already visible in a row', () => {
    const props = buildProps({
      newToken: 'lp_cli_abcd1234_secretblobxxxxxxxxxxxxxx',
      tokens: [buildToken('lp_cli_abcd1234')],
    });
    render(() => <TokenSetupContent {...props} />);

    expect(screen.queryByTestId('cli-token-new-fallback')).toBeNull();
  });

  it('renders nothing token-related when newToken is null', () => {
    const props = buildProps({ newToken: null, tokens: [] });
    render(() => <TokenSetupContent {...props} />);
    expect(screen.queryByTestId('cli-token-new-fallback')).toBeNull();
  });
});

describe('McpDocSections', () => {
  const createTestProps = (
    sectionId: NavSectionId = 'mcp-tutorial-first-search',
  ) => {
    const deployment: McpDeploymentInfo = {
      environment: 'local',
      label: 'Local',
      endpoint: 'http://localhost:3000/mcp',
    };

    return {
      activeSection: () => sectionId,
      setActiveSection: vi.fn(),
      prevSection: () => null,
      nextSection: () => null,
      deployment: () => deployment,
      serverUrl: () => 'http://localhost:3000/mcp',
      envExample: () => 'export LOCAL_PULSE_MCP_URL="http://localhost:3000/mcp"',
      runWithoutScrollJump: (action: () => void) => action(),
    };
  };

  it('renders the Tutorial section by default', () => {
    render(() => <McpDocSections {...createTestProps('mcp-tutorial-first-search')} />);
    expect(
      screen.getByRole('heading', { name: /your first mcp search/i }),
    ).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: /^tools$/i })).not.toBeInTheDocument();
  });

  it('renders the Tools reference section when active', () => {
    render(() => <McpDocSections {...createTestProps('mcp-ref-tools')} />);
    expect(screen.getByRole('heading', { name: /^tools$/i })).toBeInTheDocument();
    expect(
      screen.queryByRole('heading', { name: /your first mcp search/i }),
    ).not.toBeInTheDocument();
  });

  it('renders the Why-read-only explanation section when active', () => {
    render(() => <McpDocSections {...createTestProps('mcp-explain-readonly')} />);
    expect(
      screen.getByRole('heading', { name: /why mcp is read-only/i }),
    ).toBeInTheDocument();
  });

  it('only the active section element is mounted in the DOM', () => {
    const { container } = render(() => (
      <McpDocSections {...createTestProps('mcp-tutorial-first-search')} />
    ));
    expect(container.querySelector('#mcp-tutorial-first-search')).toBeTruthy();
    expect(container.querySelector('#mcp-ref-tools')).toBeFalsy();
    expect(container.querySelector('#mcp-explain-readonly')).toBeFalsy();
  });
});
