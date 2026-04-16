import { render, screen } from '@solidjs/testing-library';
import { createSignal } from 'solid-js';
import { describe, expect, it, vi } from 'vitest';
import { asYamlList, inlineCodeFromTicks, CodeSnippet } from './DevDocsPrimitives';
import { McpDocSections } from './mcp/McpDocSections';
import type { McpDeploymentInfo } from './mcp/mcpDeploymentTypes';
import type { NavSectionId, SnippetKey } from '@/content/mcp/referenceContent';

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

describe('McpDocSections', () => {
  const createTestProps = (sectionId: NavSectionId = 'overview') => {
    const [activeSnippet, setActiveSnippet] = createSignal<SnippetKey>('initialize');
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
      activeSnippet,
      setActiveSnippet,
      deployment: () => deployment,
      serverUrl: () => 'http://localhost:3000/mcp',
      envExample: () => 'export LOCAL_PULSE_MCP_URL="http://localhost:3000/mcp"',
      transportEnvelopeOpen: () => false,
      setTransportEnvelopeOpen: vi.fn(),
      startupChecklistOpen: () => false,
      setStartupChecklistOpen: vi.fn(),
      runWithoutScrollJump: (action: () => void) => action(),
    };
  };

  it('renders active documentation section', () => {
    render(() => <McpDocSections {...createTestProps('overview')} />);
    expect(screen.getByRole('heading', { name: /^overview$/i })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: /^quickstart$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: /^tools$/i })).not.toBeInTheDocument();
  });

  it('renders quickstart section when active', () => {
    render(() => <McpDocSections {...createTestProps('quickstart')} />);
    expect(screen.getByRole('heading', { name: /^quickstart$/i })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: /^overview$/i })).not.toBeInTheDocument();
  });

  it('renders tools section when active', () => {
    render(() => <McpDocSections {...createTestProps('tools')} />);
    expect(screen.getByRole('heading', { name: /^tools$/i })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: /^overview$/i })).not.toBeInTheDocument();
  });

  it('renders active section element with correct id', () => {
    const { container } = render(() => <McpDocSections {...createTestProps('overview')} />);
    expect(container.querySelector('#overview')).toBeTruthy();
    expect(container.querySelector('#quickstart')).toBeFalsy();
    expect(container.querySelector('#tools')).toBeFalsy();
  });
});
