import { render, screen } from '@solidjs/testing-library';
import type { JSX } from 'solid-js';
import { describe, expect, it } from 'vitest';
import About from './About';

vi.mock('@/components/layout', () => ({
  PageContainer: (props: { children: JSX.Element }) => <div>{props.children}</div>,
  PageHeader: (props: { title: string; description?: string }) => (
    <div>
      <h1>{props.title}</h1>
      <p>{props.description}</p>
    </div>
  ),
  Section: (props: { children: JSX.Element }) => <section>{props.children}</section>,
}));

describe('About', () => {
  it('renders the About page content', () => {
    render(() => <About />);

    expect(screen.getByRole('heading', { name: /about local pulse/i })).toBeInTheDocument();
    expect(screen.getByText(/discover what's happening in your city/i)).toBeInTheDocument();
    expect(screen.getByText(/features/i)).toBeInTheDocument();
    expect(screen.getByText(/solid\.js/i)).toBeInTheDocument();
  });
});
