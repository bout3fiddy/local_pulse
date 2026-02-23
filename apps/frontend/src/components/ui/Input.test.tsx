import { fireEvent, render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import Input from './Input';

describe('Input', () => {
  it('renders label, required marker, hint, and forwards input events', () => {
    const onInput = vi.fn();

    render(() => (
      <Input
        label="Display name"
        required
        hint="Used on your profile"
        onInput={onInput}
        value=""
      />
    ));

    const input = screen.getByRole('textbox');
    expect(screen.getByText('Display name')).toBeInTheDocument();
    expect(screen.getByText('*')).toBeInTheDocument();
    expect(screen.getByText('Used on your profile')).toBeInTheDocument();

    fireEvent.input(input, { target: { value: 'Local Pulse' } });
    expect(onInput).toHaveBeenCalledTimes(1);
  });

  it('renders error state and prioritizes error text over hint', () => {
    render(() => (
      <Input
        label="Email"
        type="email"
        hint="Never shared"
        error="Email is invalid"
        class="custom-input"
        value=""
      />
    ));

    const input = screen.getByRole('textbox');
    expect(input.className).toContain('border-accent-red');
    expect(input.className).toContain('custom-input');
    expect(screen.getByText('Email is invalid')).toBeInTheDocument();
    expect(screen.queryByText('Never shared')).not.toBeInTheDocument();
  });
});
