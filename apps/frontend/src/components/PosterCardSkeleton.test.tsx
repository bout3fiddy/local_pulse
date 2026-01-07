import { render } from '@solidjs/testing-library';
import { describe, expect, it } from 'vitest';
import PosterCardSkeleton from './PosterCardSkeleton';

describe('PosterCardSkeleton', () => {
  it('renders the skeleton layout', () => {
    const { container } = render(() => <PosterCardSkeleton />);

    expect(container.querySelector('.poster-card')).toBeInTheDocument();
    expect(container.querySelector('.poster-card-footer')).toBeInTheDocument();
  });
});
