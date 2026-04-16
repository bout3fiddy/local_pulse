import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it } from 'vitest';
import { Badge } from './Badge';
import ErrorMessage from './ErrorMessage';
import Skeleton from './Skeleton';
import Spinner from './Spinner';

describe('primitives', () => {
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
});
