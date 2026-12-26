import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it } from 'vitest';
import Button from './Button';

describe('Button', () => {
  it('disables the button while loading', () => {
    render(() => <Button loading>Save</Button>);

    const button = screen.getByRole('button', { name: 'Save' });
    expect(button).toBeDisabled();
    expect(button.className).toContain('font-sans');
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

  it('applies action variant styling', () => {
    render(() => <Button variant="action">Publish</Button>);

    const button = screen.getByRole('button', { name: 'Publish' });
    expect(button.className).toContain('bg-action-primary');
  });
});

describe('shared control type floor', () => {
  it('never uses the sub-13px text steps in shared UI', async () => {
    // In this token scale text-sm is 12px and text-xs is 11px; the spec floor is 13px.
    const { readFileSync } = await import('node:fs');
    for (const file of [
      'src/components/ui/Button.tsx',
      'src/components/ui/Input.tsx',
      'src/components/ui/ConfirmDialog.tsx',
      'src/design-system/primitives/ErrorMessage.tsx',
      'src/design-system/primitives/Toast.tsx',
    ]) {
      expect(readFileSync(file, 'utf8'), file).not.toMatch(/\btext-(?:sm|xs|2xs|3xs)\b/);
    }
  });
});
