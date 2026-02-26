import { fireEvent, render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import { Badge } from '@design-system/components/solidui/badge';
import AutocompleteInput from './AutocompleteInput';
import ErrorMessage from './ErrorMessage';
import Skeleton from './Skeleton';
import Spinner from './Spinner';

describe('ui basics', () => {
  it('renders badges and skeletons', () => {
    render(() => (
      <div>
        <Badge>New</Badge>
        <Skeleton class="test-skeleton" />
        <Spinner size="sm" />
        <Badge variant="success">Done</Badge>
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
});
