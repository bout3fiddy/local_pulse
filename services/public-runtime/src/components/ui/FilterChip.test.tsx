import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it } from 'vitest';
import { FilterChipButton, FilterChipLink, joinClassNames } from './FilterChip';

describe('FilterChipButton', () => {
  it('applies event-filter-tab base class', () => {
    render(() => <FilterChipButton>All</FilterChipButton>);
    const button = screen.getByRole('button', { name: 'All' });
    expect(button).toHaveClass('event-filter-tab');
  });

  it('applies active class when active', () => {
    render(() => (
      <FilterChipButton active activeClass="chip--active">
        Active
      </FilterChipButton>
    ));
    const button = screen.getByRole('button', { name: 'Active' });
    expect(button).toHaveClass('chip--active');
  });

  it('does not apply active class when inactive', () => {
    render(() => (
      <FilterChipButton active={false} activeClass="chip--active">
        Inactive
      </FilterChipButton>
    ));
    const button = screen.getByRole('button', { name: 'Inactive' });
    expect(button).not.toHaveClass('chip--active');
  });

  it('merges custom class prop', () => {
    render(() => <FilterChipButton class="my-chip">Custom</FilterChipButton>);
    const button = screen.getByRole('button', { name: 'Custom' });
    expect(button).toHaveClass('event-filter-tab');
    expect(button).toHaveClass('my-chip');
  });
});

describe('FilterChipLink', () => {
  it('renders as an anchor with event-filter-tab class', () => {
    render(() => <FilterChipLink href="/test">Link</FilterChipLink>);
    const link = screen.getByRole('link', { name: 'Link' });
    expect(link).toHaveClass('event-filter-tab');
    expect(link).toHaveAttribute('href', '/test');
  });

  it('applies active class when active', () => {
    render(() => (
      <FilterChipLink href="/test" active activeClass="link--active">
        Active Link
      </FilterChipLink>
    ));
    const link = screen.getByRole('link', { name: 'Active Link' });
    expect(link).toHaveClass('link--active');
  });
});

describe('joinClassNames (deprecated alias)', () => {
  it('filters falsy values and joins with space', () => {
    const result = joinClassNames('a', undefined, false, 'b');
    expect(result).toContain('a');
    expect(result).toContain('b');
  });
});
