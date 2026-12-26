import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it } from 'vitest';
import ErrorMessage from './ErrorMessage';

describe('ErrorMessage', () => {
  it('renders nothing when message is null', () => {
    const { container } = render(() => <ErrorMessage message={null} />);
    expect(container.firstElementChild).toBeNull();
  });

  it('renders nothing when message is undefined', () => {
    const { container } = render(() => <ErrorMessage message={undefined} />);
    expect(container.firstElementChild).toBeNull();
  });

  it('renders inline variant by default', () => {
    render(() => <ErrorMessage message="Something went wrong" />);
    const el = screen.getByText('Something went wrong');
    expect(el.className).toContain('font-sans');
    expect(el.className).toContain('text-accent-red');
    expect(el.className).not.toContain('border');
  });

  it('renders banner variant with border styling', () => {
    render(() => <ErrorMessage message="Error" variant="banner" />);
    const el = screen.getByText('Error');
    expect(el.className).toContain('border');
    expect(el.className).toContain('p-3');
    expect(el.className).toContain('text-accent-red');
  });

  it('applies custom class alongside defaults', () => {
    render(() => <ErrorMessage message="Err" class="mt-2" />);
    const el = screen.getByText('Err');
    expect(el.className).toContain('mt-2');
    expect(el.className).toContain('font-sans');
  });
});
