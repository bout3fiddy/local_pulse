import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it } from 'vitest';

describe('Input — field-error-hint class', () => {
  it('renders field-error-hint on error text', async () => {
    const Input = (await import('./ui/Input')).default;
    render(() => <Input error="Required field" value="" />);

    const errorEl = screen.getByText('Required field');
    expect(errorEl.className).toContain('field-error-hint');
    expect(errorEl.className).not.toContain('text-accent-red');
  });
});
