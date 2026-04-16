import { render, screen, fireEvent } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import EditActionBar from './EditActionBar';

describe('EditActionBar', () => {
  it('renders the primary label and Cancel, wired to handlers', () => {
    const onPrimary = vi.fn();
    const onCancel = vi.fn();
    render(() => (
      <EditActionBar
        primaryLabel="Publish"
        onPrimary={onPrimary}
        onCancel={onCancel}
      />
    ));
    fireEvent.click(screen.getByRole('button', { name: 'Publish' }));
    expect(onPrimary).toHaveBeenCalledOnce();
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(onCancel).toHaveBeenCalledOnce();
  });

  it('swaps to the pending label and disables the primary button when pending', () => {
    render(() => (
      <EditActionBar
        primaryLabel="Publish"
        pendingLabel="Publishing…"
        pending
        onPrimary={() => {}}
        onCancel={() => {}}
      />
    ));
    const primary = screen.getByRole('button', { name: 'Publishing…' }) as HTMLButtonElement;
    expect(primary.disabled).toBe(true);
  });

  it('respects the disabled prop independently of pending', () => {
    render(() => (
      <EditActionBar
        primaryLabel="Save"
        disabled
        onPrimary={() => {}}
        onCancel={() => {}}
      />
    ));
    const primary = screen.getByRole('button', { name: 'Save' }) as HTMLButtonElement;
    expect(primary.disabled).toBe(true);
  });

  it('renders the error banner when an errorMessage is provided', () => {
    render(() => (
      <EditActionBar
        primaryLabel="Save"
        errorMessage="Something went wrong"
        onPrimary={() => {}}
        onCancel={() => {}}
      />
    ));
    expect(screen.getByText('Something went wrong')).toBeInTheDocument();
  });
});
