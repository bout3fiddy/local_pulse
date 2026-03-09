import { render, screen, fireEvent, waitFor } from '@solidjs/testing-library';
import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest';
import type { JSX } from 'solid-js';
import ShareModal from './ShareModal';
import type { EventSummary } from '@/types/event';
import { resetMockToastStore, toastStoreMock } from '@/test-utils/mockToast';

vi.mock('@/components/ui', () => ({
  MODAL_SURFACE_MD: 'modal-surface-md',
  MODAL_SURFACE_MD_SCROLLABLE: 'modal-surface-md-scrollable',
  MODAL_SURFACE_MD_SCROLLABLE_NO_SHEET: 'modal-surface-md-scrollable-no-sheet',
  ModalHeader: (props: { title: string; onClose: () => void }) => (
    <div class="flex items-center justify-between mb-4">
      <h2>{props.title}</h2>
      <button type="button" onClick={props.onClose} aria-label="Close" />
    </div>
  ),
  ModalShell: (props: { open: boolean; children: JSX.Element }) => (
    <div data-testid="modal-shell" data-open={props.open}>
      {props.children}
    </div>
  ),
  Button: (props: { onClick?: () => void; children: JSX.Element; variant?: string; size?: string }) => (
    <button type="button" onClick={props.onClick} data-variant={props.variant}>
      {props.children}
    </button>
  ),
}));

vi.mock('@kobalte/core/dialog', () => {
  const Dialog = (props: { children: JSX.Element; open: boolean }) => (
    <div data-testid="dialog" data-open={props.open}>{props.children}</div>
  );
  const Portal = (props: { children: JSX.Element }) => <>{props.children}</>;
  const Overlay = () => <div data-testid="overlay" />;
  const Content = (props: { children: JSX.Element; class?: string }) => (
    <div data-testid="content" class={props.class}>{props.children}</div>
  );
  const Title = (props: { children: JSX.Element }) => <h2>{props.children}</h2>;
  const Description = (props: { children: JSX.Element }) => <p>{props.children}</p>;
  const CloseButton = (props: { onClick: () => void; children: JSX.Element }) => (
    <button type="button" onClick={props.onClick} data-testid="close-btn">{props.children}</button>
  );

  const DialogComponent = Dialog as typeof Dialog & {
    Portal: typeof Portal;
    Overlay: typeof Overlay;
    Content: typeof Content;
    Title: typeof Title;
    Description: typeof Description;
    CloseButton: typeof CloseButton;
  };

  DialogComponent.Portal = Portal;
  DialogComponent.Overlay = Overlay;
  DialogComponent.Content = Content;
  DialogComponent.Title = Title;
  DialogComponent.Description = Description;
  DialogComponent.CloseButton = CloseButton;

  return { Dialog: DialogComponent };
});

vi.mock('@/components/icons', () => ({
  CloseIcon: () => <span>×</span>,
}));

vi.mock('@/lib/toast/runtime', async () => (await import('@/test-utils/mockToast')).mockToastStore());

const mockShowSuccess = toastStoreMock.showSuccess;
const mockShowError = toastStoreMock.showError;

vi.mock('@/lib/telemetry', () => ({
  submitCopyLinkTelemetry: vi.fn(),
  submitShareClickedTelemetry: vi.fn(),
}));

vi.mock('@/utils/event', () => ({
  createEventSlug: (event: EventSummary) => `${event.poster_id}-${event.title.toLowerCase().replace(/\s+/g, '-')}`,
  buildEventShareUrl: (event: EventSummary) =>
    `https://example.com/events/e/${event.poster_id}-${event.title.toLowerCase().replace(/\s+/g, '-')}/`,
}));

const mockEvent: EventSummary = {
  poster_id: 'test-123',
  title: 'Test Event',
  schedule: null,
  event_datetime: '2026-01-15T20:00:00Z',
  event_datetimes: null,
  location: 'Test Venue',
  venue_name: 'Test Venue',
  venue_city: 'Amsterdam',
  venue_maps_url: null,
  performers: ['Artist 1'],
  pricing: null,
  overall_theme: null,
  atmosphere: null,
  atmosphere_tags: null,
  event_type: 'concert',
  poster_url: 'https://example.com/poster.jpg',
  poster_media: [],
  is_recurring: false,
  recurrence_pattern: null,
  is_multi_day: false,
  is_series_instance: false,
  series_name: null,
  is_rejected: false,
  rejection_reason: null,
  rejection_details: null,
};

describe('ShareModal', () => {
  let originalClipboard: Clipboard;
  let originalOpen: typeof window.open;
  let originalLocation: Location;

  beforeEach(() => {
    originalClipboard = navigator.clipboard;
    originalOpen = window.open;
    originalLocation = window.location;

    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: vi.fn().mockResolvedValue(undefined) },
      writable: true,
    });

    window.open = vi.fn();

    Object.defineProperty(window, 'location', {
      value: {
        ...originalLocation,
        origin: 'https://localpulse.app',
        href: 'https://localpulse.app',
      },
      writable: true,
      configurable: true,
    });

    resetMockToastStore();
  });

  afterEach(() => {
    Object.defineProperty(navigator, 'clipboard', {
      value: originalClipboard,
      writable: true,
    });
    window.open = originalOpen;
    Object.defineProperty(window, 'location', {
      value: originalLocation,
      writable: true,
      configurable: true,
    });
  });

  it('renders when open', () => {
    render(() => (
      <ShareModal open={true} onOpenChange={vi.fn()} event={mockEvent} />
    ));

    expect(screen.getByText('Share Event')).toBeInTheDocument();
    expect(screen.getByText('Copy Link')).toBeInTheDocument();
  });

  it('displays the copy link button', () => {
    render(() => (
      <ShareModal open={true} onOpenChange={vi.fn()} event={mockEvent} />
    ));

    expect(screen.getByText('Copy Link')).toBeInTheDocument();
  });

  it('copies link to clipboard on click', async () => {
    render(() => (
      <ShareModal open={true} onOpenChange={vi.fn()} event={mockEvent} />
    ));

    fireEvent.click(screen.getByText('Copy Link'));

    await waitFor(() => {
      expect(navigator.clipboard.writeText).toHaveBeenCalledWith(
        'https://example.com/events/e/test-123-test-event/'
      );
      expect(mockShowSuccess).toHaveBeenCalledWith('Link copied to clipboard');
    });
  });

  it('shows Copied! after copying', async () => {
    render(() => (
      <ShareModal open={true} onOpenChange={vi.fn()} event={mockEvent} />
    ));

    fireEvent.click(screen.getByText('Copy Link'));

    await waitFor(() => {
      expect(screen.getByText('Copied!')).toBeInTheDocument();
    });
  });

  it('shows error when clipboard fails', async () => {
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: vi.fn().mockRejectedValue(new Error('Failed')) },
      writable: true,
    });

    render(() => (
      <ShareModal open={true} onOpenChange={vi.fn()} event={mockEvent} />
    ));

    fireEvent.click(screen.getByText('Copy Link'));

    await waitFor(() => {
      expect(mockShowError).toHaveBeenCalledWith('Failed to copy link');
    });
  });

  it('renders all share options', () => {
    render(() => (
      <ShareModal open={true} onOpenChange={vi.fn()} event={mockEvent} />
    ));

    expect(screen.getByText('WhatsApp')).toBeInTheDocument();
    expect(screen.getByText('Telegram')).toBeInTheDocument();
    expect(screen.getByText('X')).toBeInTheDocument();
    expect(screen.getByText('Facebook')).toBeInTheDocument();
    expect(screen.getByText('Instagram')).toBeInTheDocument();
    expect(screen.getByText('TikTok')).toBeInTheDocument();
    expect(screen.getByText('Snapchat')).toBeInTheDocument();
    expect(screen.getByText('WeChat')).toBeInTheDocument();
    expect(screen.getByText('Email')).toBeInTheDocument();
  });

  it('opens WhatsApp share link', () => {
    render(() => (
      <ShareModal open={true} onOpenChange={vi.fn()} event={mockEvent} />
    ));

    fireEvent.click(screen.getByText('WhatsApp'));

    expect(window.open).toHaveBeenCalledWith(
      expect.stringContaining('wa.me'),
      '_blank'
    );
  });

  it('opens Telegram share link', () => {
    render(() => (
      <ShareModal open={true} onOpenChange={vi.fn()} event={mockEvent} />
    ));

    fireEvent.click(screen.getByText('Telegram'));

    expect(window.open).toHaveBeenCalledWith(
      expect.stringContaining('t.me/share'),
      '_blank'
    );
  });

  it('opens Twitter share link', () => {
    render(() => (
      <ShareModal open={true} onOpenChange={vi.fn()} event={mockEvent} />
    ));

    fireEvent.click(screen.getByText('X'));

    expect(window.open).toHaveBeenCalledWith(
      expect.stringContaining('twitter.com/intent/tweet'),
      '_blank'
    );
  });

  it('opens Facebook share link', () => {
    render(() => (
      <ShareModal open={true} onOpenChange={vi.fn()} event={mockEvent} />
    ));

    fireEvent.click(screen.getByText('Facebook'));

    expect(window.open).toHaveBeenCalledWith(
      expect.stringContaining('facebook.com/sharer'),
      '_blank'
    );
  });

  it('copies link for Instagram', async () => {
    render(() => (
      <ShareModal open={true} onOpenChange={vi.fn()} event={mockEvent} />
    ));

    fireEvent.click(screen.getByText('Instagram'));

    await waitFor(() => {
      expect(navigator.clipboard.writeText).toHaveBeenCalled();
      expect(mockShowSuccess).toHaveBeenCalledWith('Link copied! Paste it in Instagram');
    });
  });

  it('copies link for TikTok', async () => {
    render(() => (
      <ShareModal open={true} onOpenChange={vi.fn()} event={mockEvent} />
    ));

    fireEvent.click(screen.getByText('TikTok'));

    await waitFor(() => {
      expect(navigator.clipboard.writeText).toHaveBeenCalled();
      expect(mockShowSuccess).toHaveBeenCalledWith('Link copied! Paste it in TikTok');
    });
  });

  it('copies link for Snapchat', async () => {
    render(() => (
      <ShareModal open={true} onOpenChange={vi.fn()} event={mockEvent} />
    ));

    fireEvent.click(screen.getByText('Snapchat'));

    await waitFor(() => {
      expect(navigator.clipboard.writeText).toHaveBeenCalled();
      expect(mockShowSuccess).toHaveBeenCalledWith('Link copied! Paste it in Snapchat');
    });
  });
});
