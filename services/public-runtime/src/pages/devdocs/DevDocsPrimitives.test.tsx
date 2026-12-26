import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import { asYamlList, inlineCodeFromTicks, CodeSnippet } from './DevDocsPrimitives';
import { McpDocSections } from './mcp/McpDocSections';
import type { McpDeploymentInfo } from './mcp/mcpDeploymentTypes';
import type { NavSectionId } from '@/content/devdocs/types';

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

  it('renders nested `code` inside **bold**', () => {
    const { container } = render(() =>
      inlineCodeFromTicks('**bold with `code` inside** trailing'),
    );
    const strong = container.querySelector('strong');
    expect(strong?.querySelector('code')?.textContent).toBe('code');
  });
});

describe('CodeSnippet', () => {
  it('renders code content with copy button by default', () => {
    render(() => (
      <CodeSnippet
        code="echo hello"
        label="Test snippet"
        lang="bash"
        runWithoutScrollJump={() => {}}
      />
    ));

    expect(screen.getByRole('button', { name: /copy test snippet/i })).toBeInTheDocument();
  });

  it('hides copy button when copyable is false', () => {
    render(() => (
      <CodeSnippet
        code="echo hello"
        label="Test snippet"
        lang="bash"
        copyable={false}
        runWithoutScrollJump={() => {}}
      />
    ));

    expect(screen.queryByRole('button', { name: /copy/i })).not.toBeInTheDocument();
  });
});

describe('McpDocSections', () => {
  const createTestProps = (sectionId: NavSectionId = 'mcp-tutorial-first-query') => {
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
    render(() => <McpDocSections {...createTestProps('mcp-tutorial-first-query')} />);
    expect(
      screen.getByRole('heading', { name: /connect an mcp client/i }),
    ).toBeInTheDocument();
  });

  it('renders the Tools reference section when active', () => {
    render(() => <McpDocSections {...createTestProps('mcp-ref-tools')} />);
    expect(screen.getByRole('heading', { name: /^tools$/i })).toBeInTheDocument();
  });
});
