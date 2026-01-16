import { fireEvent, render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import AutocompleteInput from './AutocompleteInput';
import Badge from './Badge';
import ErrorMessage from './ErrorMessage';
import Skeleton from './Skeleton';
import Spinner from './Spinner';
import StatusBadge from './StatusBadge';
import ToastContainer from './ToastContainer';

const toastState = vi.hoisted(() => ({
  toasts: [
    { id: 'toast-1', type: 'success', message: 'Saved' },
  ],
}));

const removeToastMock = vi.hoisted(() => vi.fn());

vi.mock('@/stores/toast', () => ({
  useToasts: () => () => toastState.toasts,
  removeToast: (id: string) => removeToastMock(id),
}));

describe('ui basics', () => {
  it('renders badges and skeletons', () => {
    render(() => (
      <div>
        <Badge>New</Badge>
        <Skeleton class="test-skeleton" />
        <Spinner size="sm" />
        <StatusBadge color="green" label="Done" />
      </div>
    ));

    expect(screen.getByText('New')).toBeInTheDocument();
    expect(screen.getByText('Done')).toBeInTheDocument();
    expect(document.querySelector('.test-skeleton')).toBeInTheDocument();
  });

  it('renders error message variants', () => {
    render(() => (
      <div>
        <ErrorMessage message="Inline error" />
        <ErrorMessage message="Banner error" variant="banner" />
      </div>
    ));

    expect(screen.getByText('Inline error')).toBeInTheDocument();
    expect(screen.getByText('Banner error')).toBeInTheDocument();
  });

  it('renders autocomplete input and handles changes', () => {
    const onValueChange = vi.fn();
    const fetchSuggestions = vi.fn().mockResolvedValue([]);

    render(() => (
      <AutocompleteInput
        value=""
        fetchSuggestions={fetchSuggestions}
        onValueChange={onValueChange}
      />
    ));

    fireEvent.input(screen.getByRole('textbox'), { target: { value: 'tech' } });

    expect(onValueChange).toHaveBeenCalledWith('tech');
  });

  it('renders toast container and removes toast', () => {
    render(() => <ToastContainer />);

    fireEvent.click(screen.getByRole('button'));

    expect(removeToastMock).toHaveBeenCalledWith('toast-1');
  });
});
