import { render, screen, fireEvent } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import ConsentBanner from './ConsentBanner';

describe('ConsentBanner', () => {
  it('does not render when closed', () => {
    render(() => (
      <ConsentBanner
        open={false}
        onEnableRicher={vi.fn()}
        onOptOut={vi.fn()}
      />
    ));

    expect(
      screen.queryByRole('region', { name: /analytics consent/i })
    ).not.toBeInTheDocument();
  });

  it('renders and calls handlers when open', () => {
    const onEnableRicher = vi.fn();
    const onOptOut = vi.fn();

    render(() => (
      <ConsentBanner
        open={true}
        onEnableRicher={onEnableRicher}
        onOptOut={onOptOut}
      />
    ));

    fireEvent.click(screen.getByRole('button', { name: /decline/i }));
    fireEvent.click(screen.getByRole('button', { name: /accept/i }));

    expect(onOptOut).toHaveBeenCalledTimes(1);
    expect(onEnableRicher).toHaveBeenCalledTimes(1);
  });
});
