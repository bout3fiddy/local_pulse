import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it } from 'vitest';
import ErrorMessage from './ErrorMessage';
import Skeleton from './Skeleton';
import Spinner from './Spinner';

describe('primitives', () => {
  it('renders skeletons and spinners', () => {
    render(() => (
      <div>
        <Skeleton class="test-skeleton" />
        <Spinner size="sm" />
      </div>
    ));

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
});
