import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it } from 'vitest';
import Button from './Button';

describe('Button', () => {
  it('disables the button while loading', () => {
    render(() => <Button loading>Save</Button>);

    const button = screen.getByRole('button', { name: 'Save' });
    expect(button).toBeDisabled();
    expect(button.className).toContain('font-mono');
  });

  it('renders anchor mode with aria-disabled semantics', () => {
    render(() => (
      <Button as="a" href="/docs" disabled>
        Docs
      </Button>
    ));

    const link = screen.getByRole('link', { name: 'Docs' });
    expect(link).toHaveAttribute('href', '/docs');
    expect(link).toHaveAttribute('aria-disabled', 'true');
    expect(link.className).toContain('inline-flex');
  });

  it('preserves legacy action styling via class mapping', () => {
    render(() => <Button variant="action">Publish</Button>);

    const button = screen.getByRole('button', { name: 'Publish' });
    expect(button.className).toContain('bg-[var(--color-action-primary)]');
  });
});
