/// <reference types="node" />
import { readFileSync } from 'node:fs';
import { render, screen, waitFor, fireEvent } from '@solidjs/testing-library';
import type { JSX } from 'solid-js';
import { createSignal } from 'solid-js';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { EventDetail, EventSummary } from '@/types/event';
import type { ExpansionAnchor } from '@/types/expansion';
import EventExpansion from './EventExpansion';

const checkCanEditMock = vi.fn();
const fetchEventDetailMock = vi.fn();
let shouldTriggerSave = false;
const fetchEventDetailCachedMock = vi.fn();
const getCachedEventDetailMock = vi.fn();
const setCachedEventDetailMock = vi.fn();
const subscribeEventDetailInvalidationMock = vi.fn();

vi.mock('@/lib/api', () => ({
  checkCanEdit: (...args: unknown[]) => checkCanEditMock(...args),
}));

vi.mock('@/lib/api/events', () => ({
  fetchEventDetail: (...args: unknown[]) => fetchEventDetailMock(...args),
}));

vi.mock('@/stores/auth', () => ({
  useAuth: () => ({
    isAuthenticated: () => true,
  }),
  getAccessToken: () => 'token-123',
  isAuthBypassed: () => false,
}));

vi.mock('@/lib/cache/eventDetails', () => ({
  fetchEventDetailCached: (...args: unknown[]) => fetchEventDetailCachedMock(...args),
  getCachedEventDetail: (...args: unknown[]) => getCachedEventDetailMock(...args),
  setCachedEventDetail: (...args: unknown[]) => setCachedEventDetailMock(...args),
  subscribeEventDetailInvalidation: (listener: (posterIds: string[]) => void) => {
    subscribeEventDetailInvalidationMock(listener);
    return () => undefined;
  },
}));

vi.mock('@/components/LikeButton', () => ({
  default: () => <div data-testid="like-button" />,
}));

vi.mock('@/components/PulseScriptRenderer', () => ({
  default: (props: { markdown: string; venueMapsUrl?: string }) => (
    <div data-testid="pulse-script">{props.markdown}</div>
  ),
}));

vi.mock('@/components/PulseEditor', () => ({
  default: (props: { onSaveSuccess: (content: string) => void }) => {
    if (shouldTriggerSave) {
      props.onSaveSuccess('Updated content');
    }
    return <div data-testid="pulse-editor" />;
  },
}));

vi.mock('@/components/ShareModal', () => ({
  default: () => <div data-testid="share-modal" />,
}));

vi.mock('@/lib/telemetry', () => ({
  submitEventViewTelemetry: vi.fn(),
  submitEventDwellTelemetry: vi.fn(),
}));

vi.mock('@/components/ui', () => ({
  DateBadge: () => <div data-testid="date-badge" />,
  Spinner: () => <div data-testid="spinner" />,
  Button: (props: {
    as?: 'button' | 'a';
    children?: JSX.Element;
    class?: string;
    href?: string;
    onClick?: () => void;
    rel?: string;
    target?: string;
    variant?: string;
  }) =>
    props.as === 'a' ? (
      <a
        href={props.href}
        class={props.class}
        data-variant={props.variant}
        onClick={props.onClick}
        target={props.target}
        rel={props.rel}
      >
        {props.children}
      </a>
    ) : (
      <button type="button" class={props.class} data-variant={props.variant} onClick={props.onClick}>
        {props.children}
      </button>
    ),
  ModalShell: (props: {
    children?: JSX.Element;
    contentProps?: { ref?: (el: HTMLDivElement) => void };
  }) => (
    <div data-testid="modal-shell">
      <div data-testid="modal-content" ref={props.contentProps?.ref}>
        {props.children}
      </div>
    </div>
  ),
}));

const BASE_EVENT: EventSummary = {
  poster_id: 'poster-1',
  title: 'Event One',
  schedule: null,
  event_datetime: null,
  event_datetimes: null,
  location: null,
  venue_name: null,
  venue_city: null,
  venue_maps_url: null,
  performers: null,
  pricing: null,
  overall_theme: null,
  atmosphere: null,
  atmosphere_tags: null,
  event_type: null,
  poster_url: '/poster.jpg',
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

const buildEventSummary = (posterId: string, title: string): EventSummary => ({
  ...BASE_EVENT,
  poster_id: posterId,
  title,
});

const buildDetail = (event: EventSummary, script: string | null = 'Pulse content'): EventDetail => ({
  poster: {
    poster_id: event.poster_id,
    file_path: '/poster.jpg',
    status: 'compiled',
    poster_text: null,
    overall_theme: null,
    visual_style: null,
    atmosphere: null,
    atmosphere_tags: null,
    target_audience: null,
    audience_tags: null,
    website_url: null,
    website_source: null,
    user_provided_urls: null,
    ticketing_url: null,
    vision_status: null,
    vision_completed_at: null,
    enriched_at: null,
    compiled_pulse_script: script,
  },
  event: {
    event_id: event.poster_id,
    title: event.title,
    description: null,
    schedule: null,
    event_datetime: null,
    event_datetimes: null,
    location: null,
    performers: null,
    pricing: null,
    event_page_url: null,
    is_recurring: false,
    recurrence_pattern: null,
    is_cancelled: false,
    is_sold_out: false,
    is_postponed: false,
    is_multi_day: false,
    is_series_instance: false,
    series_name: null,
  },
  performers: [],
  venue: null,
  poster_url: event.poster_url,
  poster_media: event.poster_media ?? [],
});

const buildDraftEvent = (overrides: Partial<EventSummary> = {}): EventSummary => ({
  ...BASE_EVENT,
  ...overrides,
  published: false,
});

const createDeferred = <T,>() => {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((promiseResolve, promiseReject) => {
    resolve = promiseResolve;
    reject = promiseReject;
  });
  return { promise, resolve, reject };
};

type RenderEventExpansionOptions = {
  event?: EventSummary;
  detail?: EventDetail | null;
  open?: boolean;
  onClose?: () => void;
  closing?: boolean;
  onClosed?: () => void;
  onPublishSuccess?: (posterId: string) => void;
  anchor?: ExpansionAnchor | null;
};

const NOOP = () => undefined;

const renderEventExpansion = (options: RenderEventExpansionOptions = {}) => {
  const event = options.event ?? BASE_EVENT;
  return render(() => (
    <EventExpansion
      open={options.open}
      event={event}
      onClose={options.onClose ?? NOOP}
      detail={options.detail}
      anchor={options.anchor}
      closing={options.closing}
      onClosed={options.onClosed}
      onPublishSuccess={options.onPublishSuccess}
    />
  ));
};

const renderExpansionWithDetail = (
  event: EventSummary = BASE_EVENT,
  detail: EventDetail = buildDetail(event),
  options: Omit<RenderEventExpansionOptions, 'event' | 'detail'> = {}
) => renderEventExpansion({ event, detail, ...options });

const clickEditButton = async () => {
  fireEvent.click(await screen.findByRole('button', { name: /edit/i }));
};

describe('EventExpansion', () => {
  beforeEach(() => {
    checkCanEditMock.mockReset();
    fetchEventDetailMock.mockReset();
    shouldTriggerSave = false;
    checkCanEditMock.mockResolvedValue({ can_edit: false, reason: '' });
    fetchEventDetailCachedMock.mockReset();
    getCachedEventDetailMock.mockReset();
    setCachedEventDetailMock.mockReset();
    subscribeEventDetailInvalidationMock.mockReset();
    getCachedEventDetailMock.mockReturnValue(null);
  });

  it('ignores stale can-edit results after event changes', async () => {
    const first = createDeferred<{ can_edit: boolean; reason: string }>();
    const second = createDeferred<{ can_edit: boolean; reason: string }>();

    checkCanEditMock.mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise);

    const initialEvent = buildEventSummary('poster-1', 'Event One');
    const nextEvent = buildEventSummary('poster-2', 'Event Two');

    const [event, setEvent] = createSignal<EventSummary>(initialEvent);
    const [detail, setDetail] = createSignal<EventDetail>(buildDetail(initialEvent));

    render(() => <EventExpansion event={event()} detail={detail()} onClose={NOOP} />);

    await waitFor(() => {
      expect(checkCanEditMock).toHaveBeenCalledTimes(1);
    });

    setEvent(nextEvent);
    setDetail(buildDetail(nextEvent));

    await waitFor(() => {
      expect(checkCanEditMock).toHaveBeenCalledTimes(2);
    });

    second.resolve({ can_edit: false, reason: '' });

    await waitFor(() => {
      expect(screen.queryByRole('button', { name: /edit/i })).not.toBeInTheDocument();
    });

    first.resolve({ can_edit: true, reason: '' });

    await waitFor(() => {
      expect(screen.queryByRole('button', { name: /edit/i })).not.toBeInTheDocument();
    });
  });

  it('refreshes unpublished detail with auth token after editor save', async () => {
    checkCanEditMock.mockResolvedValue({ can_edit: true, reason: '' });
    fetchEventDetailMock.mockResolvedValue(buildDetail(BASE_EVENT));
    shouldTriggerSave = true;

    const unpublishedEvent = buildDraftEvent();
    const detail = buildDetail(unpublishedEvent);

    renderExpansionWithDetail(unpublishedEvent, detail);

    await clickEditButton();

    await waitFor(() => {
      expect(fetchEventDetailMock).toHaveBeenCalledWith('poster-1', 'token-123', {
        cache: 'no-store',
      });
    });
  });

  it('renders editor even when pulse script is missing', async () => {
    checkCanEditMock.mockResolvedValue({ can_edit: true, reason: '' });

    const event = buildEventSummary('poster-1', 'Event One');
    const detail = buildDetail(event, null);

    renderExpansionWithDetail(event, detail);

    await clickEditButton();

    await waitFor(() => {
      expect(screen.getByTestId('pulse-editor')).toBeInTheDocument();
    });
  });

  it('keeps action buttons reachable in a horizontal scroll row on compact screens', async () => {
    checkCanEditMock.mockResolvedValue({ can_edit: true, reason: '' });

    const event = buildEventSummary('poster-1', 'Event One');
    const detail = buildDetail(event);
    detail.poster.ticketing_url = 'https://tickets.example.com/event-one';

    renderExpansionWithDetail(event, detail);

    const actionRow = screen.getByLabelText(/event actions/i);
    expect(actionRow).toHaveClass('event-expansion-actions');
    expect(actionRow).toHaveClass('overflow-x-auto');

    const actionTrack = actionRow.firstElementChild as HTMLElement;
    expect(actionTrack).toHaveClass('min-w-max');

    const ticketsLink = await screen.findByRole('link', { name: /get tickets/i });
    const editButton = await screen.findByRole('button', { name: /edit/i });

    expect(ticketsLink).toHaveClass('whitespace-nowrap');
    expect(ticketsLink).toHaveAttribute('data-variant', 'action');
    expect(editButton).toHaveClass('whitespace-nowrap');
  });

  it('hides action-row scrollbar chrome while preserving horizontal scroll', () => {
    const entryCss = readFileSync(`${process.cwd()}/src/styles/index.css`, 'utf8');
    const expansionCss = readFileSync(
      `${process.cwd()}/../../libs/web/design-system/styles/components/_event-expansion.css`,
      'utf8'
    );

    expect(entryCss).toMatch(
      /@import\s+['"]\.\.\/\.\.\/\.\.\/\.\.\/libs\/web\/design-system\/styles\/components\/_event-expansion\.css['"];/,
    );
    expect(expansionCss).toMatch(/\.event-expansion-actions\s*{[\s\S]*flex-shrink:\s*0;/);
    expect(expansionCss).toMatch(/\.event-expansion-actions\s*{[\s\S]*scrollbar-width:\s*none;/);
    expect(expansionCss).toMatch(
      /\.event-expansion-actions::-webkit-scrollbar\s*{[\s\S]*display:\s*none;/
    );
  });

  it('auto-opens editor for draft events once can-edit resolves', async () => {
    checkCanEditMock.mockResolvedValue({ can_edit: true, reason: '' });

    const draftEvent = buildDraftEvent();
    const detail = buildDetail(draftEvent);

    renderExpansionWithDetail(draftEvent, detail);

    await waitFor(() => {
      expect(screen.getByTestId('pulse-editor')).toBeInTheDocument();
    });
  });

  it('shows a close button while detail is loading', () => {
    const deferred = createDeferred<EventDetail>();
    fetchEventDetailMock.mockReturnValue(deferred.promise);
    checkCanEditMock.mockResolvedValue({ can_edit: false, reason: '' });

    renderEventExpansion({ event: BASE_EVENT });

    expect(screen.getByLabelText('Close')).toBeInTheDocument();
    expect(screen.getByLabelText(/event actions/i)).toBeInTheDocument();
    expect(screen.getByTestId('like-button')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /share/i })).toBeInTheDocument();

    deferred.resolve(buildDetail(BASE_EVENT));
  });
  it('shows retry when event detail fails to load', async () => {
    fetchEventDetailCachedMock.mockRejectedValueOnce(new Error('nope'));
    fetchEventDetailCachedMock.mockResolvedValueOnce(buildDetail(BASE_EVENT));

    renderEventExpansion({ event: buildDraftEvent() });

    await waitFor(() => {
      expect(screen.getByText(/unable to load event details/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /retry/i }));

    await waitFor(() => {
      expect(fetchEventDetailCachedMock).toHaveBeenCalledTimes(2);
    });
  });

  it('defers pulse script mounting until the featured open animation completes', async () => {
    vi.useFakeTimers();
    checkCanEditMock.mockResolvedValue({ can_edit: false, reason: '' });

    const event = buildEventSummary('poster-1', 'Event One');
    const detail = buildDetail(
      event,
      '# Event One\n\n**Type:** Club night\n\n## Lineup\n\nHeadliner'
    );
    const anchor: ExpansionAnchor = {
      posterId: event.poster_id,
      source: 'featured',
      rect: {
        top: 12,
        left: 18,
        width: 220,
        height: 320,
      },
      radiusPx: 18,
    };
    const requestAnimationFrameSpy = vi
      .spyOn(window, 'requestAnimationFrame')
      .mockImplementation((callback: FrameRequestCallback) => {
        callback(0);
        return 1;
      });
    const cancelAnimationFrameSpy = vi
      .spyOn(window, 'cancelAnimationFrame')
      .mockImplementation(() => undefined);

    try {
      renderEventExpansion({ event, detail, open: true, anchor });

      expect(screen.queryAllByTestId('pulse-script')).toHaveLength(0);

      await vi.advanceTimersByTimeAsync(120);

      expect(screen.getAllByTestId('pulse-script')).toHaveLength(2);
    } finally {
      vi.useRealTimers();
      requestAnimationFrameSpy.mockRestore();
      cancelAnimationFrameSpy.mockRestore();
    }
  });

  it('keeps pulse script mounted until the close animation completes', async () => {
    vi.useFakeTimers();
    checkCanEditMock.mockResolvedValue({ can_edit: false, reason: '' });

    const event = buildEventSummary('poster-1', 'Event One');
    const detail = buildDetail(
      event,
      '# Event One\n\n**Type:** Club night\n\n## Lineup\n\nHeadliner'
    );
    const anchor: ExpansionAnchor = {
      posterId: event.poster_id,
      source: 'featured',
      rect: {
        top: 12,
        left: 18,
        width: 220,
        height: 320,
      },
      radiusPx: 18,
    };
    const onClosed = vi.fn();
    const [closing, setClosing] = createSignal(false);
    const requestAnimationFrameSpy = vi
      .spyOn(window, 'requestAnimationFrame')
      .mockImplementation((callback: FrameRequestCallback) => {
        callback(0);
        return 1;
      });
    const cancelAnimationFrameSpy = vi
      .spyOn(window, 'cancelAnimationFrame')
      .mockImplementation(() => undefined);

    try {
      render(() => (
        <EventExpansion
          open={true}
          event={event}
          detail={detail}
          anchor={anchor}
          closing={closing()}
          onClose={NOOP}
          onClosed={onClosed}
        />
      ));

      await vi.advanceTimersByTimeAsync(120);
      expect(screen.getAllByTestId('pulse-script')).toHaveLength(2);

      setClosing(true);

      expect(screen.getAllByTestId('pulse-script')).toHaveLength(2);

      await vi.advanceTimersByTimeAsync(120);
      expect(onClosed).toHaveBeenCalledTimes(1);
    } finally {
      vi.useRealTimers();
      requestAnimationFrameSpy.mockRestore();
      cancelAnimationFrameSpy.mockRestore();
    }
  });

  it('resets closeStarted on reopen when opening without an anchor', async () => {
    checkCanEditMock.mockResolvedValue({ can_edit: false, reason: '' });

    const onClosed = vi.fn();
    const [open, setOpen] = createSignal(false);
    const [closing, setClosing] = createSignal(false);

    render(() => (
      <EventExpansion
        open={open()}
        event={BASE_EVENT}
        onClose={() => setClosing(true)}
        closing={closing()}
        onClosed={() => {
          onClosed();
          // Mirror Landing.tsx behavior: keep component mounted but toggle open/closing.
          setClosing(false);
          setOpen(false);
        }}
      />
    ));

    // 1) Open without anchor -> close -> ensure onClosed runs.
    setOpen(true);
    setClosing(true);
    await waitFor(() => {
      expect(onClosed).toHaveBeenCalledTimes(1);
    });

    // 2) Reopen without anchor -> close again -> should still run onClosed.
    setOpen(true);
    setClosing(true);
    await waitFor(() => {
      expect(onClosed).toHaveBeenCalledTimes(2);
    });
  });
});
