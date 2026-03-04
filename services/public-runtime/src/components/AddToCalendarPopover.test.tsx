import { render, screen, fireEvent } from '@solidjs/testing-library';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import AddToCalendarPopover from './AddToCalendarPopover';

const downloadIcsFileMock = vi.fn();
const openMock = vi.fn();

vi.mock('@/lib/calendar', () => ({
  buildCalendarPayload: vi.fn((opts) => ({
    title: opts.title,
    start: opts.datetime,
    end: null,
    location: opts.location,
    description: opts.description,
    isAllDay: false,
  })),
  buildGoogleCalendarUrl: vi.fn(() => 'https://calendar.google.com/test'),
  buildOutlookCalendarUrl: vi.fn(() => 'https://outlook.live.com/test'),
  downloadIcsFile: (...args: unknown[]) => downloadIcsFileMock(...args),
}));

vi.mock('@/utils/date', () => ({
  formatCompactDate: (iso: string) => `compact:${iso}`,
  formatTime: (iso: string) => `time:${iso}`,
}));

beforeEach(() => {
  vi.clearAllMocks();
  openMock.mockReturnValue({});
  vi.stubGlobal('open', openMock);
});

describe('AddToCalendarPopover', () => {
  it('renders the ADD TO CALENDAR button when datetime is present', () => {
    render(() => (
      <AddToCalendarPopover
        title="Test Event"
        datetime="2026-06-15T20:00:00Z"
        datetimes={null}
        location="Amsterdam"
        eventUrl="https://localpulse.nl/events/test"
      />
    ));
    expect(screen.getByText('ADD TO CALENDAR')).toBeTruthy();
  });

  it('does not render when no dates are available', () => {
    render(() => (
      <AddToCalendarPopover
        title="No Date Event"
        datetime={null}
        datetimes={null}
        location={null}
        eventUrl="https://localpulse.nl/events/test"
      />
    ));
    expect(screen.queryByText('ADD TO CALENDAR')).toBeNull();
  });

  it('shows provider options on click for single-date event', async () => {
    render(() => (
      <AddToCalendarPopover
        title="Single Date"
        datetime="2026-06-15T20:00:00Z"
        datetimes={null}
        location={null}
        eventUrl="https://localpulse.nl/events/test"
      />
    ));
    await fireEvent.click(screen.getByText('ADD TO CALENDAR'));
    expect(screen.getByText('Google Calendar')).toBeTruthy();
    expect(screen.getByText('Outlook Web')).toBeTruthy();
    expect(screen.getByText('Download .ics')).toBeTruthy();
  });

  it('shows date selection for multi-date events', async () => {
    render(() => (
      <AddToCalendarPopover
        title="Multi Date"
        datetime={null}
        datetimes={['2026-06-15T20:00:00Z', '2026-06-22T20:00:00Z']}
        location={null}
        eventUrl="https://localpulse.nl/events/test"
      />
    ));
    await fireEvent.click(screen.getByText('ADD TO CALENDAR'));
    expect(screen.getByText('Select date')).toBeTruthy();
    // Should not show providers yet
    expect(screen.queryByText('Google Calendar')).toBeNull();
  });

  it('shows providers after selecting a date in multi-date mode', async () => {
    render(() => (
      <AddToCalendarPopover
        title="Multi Date"
        datetime={null}
        datetimes={['2026-06-15T20:00:00Z', '2026-06-22T20:00:00Z']}
        location={null}
        eventUrl="https://localpulse.nl/events/test"
      />
    ));
    await fireEvent.click(screen.getByText('ADD TO CALENDAR'));
    // Select first date option
    const dateButtons = screen.getAllByRole('button');
    const dateOption = dateButtons.find((btn) =>
      btn.textContent?.includes('compact:2026-06-15T20:00:00Z')
    );
    expect(dateOption).toBeTruthy();
    await fireEvent.click(dateOption!);
    expect(screen.getByText('Google Calendar')).toBeTruthy();
  });

  it('opens Google Calendar URL when provider is clicked', async () => {
    render(() => (
      <AddToCalendarPopover
        title="Test"
        datetime="2026-06-15T20:00:00Z"
        datetimes={null}
        location={null}
        eventUrl="https://localpulse.nl/events/test"
      />
    ));
    await fireEvent.click(screen.getByText('ADD TO CALENDAR'));
    await fireEvent.click(screen.getByText('Google Calendar'));
    expect(openMock).toHaveBeenCalledWith(
      'https://calendar.google.com/test',
      '_blank',
      'noopener,noreferrer'
    );
  });

  it('triggers .ics download when Download .ics is clicked', async () => {
    render(() => (
      <AddToCalendarPopover
        title="ICS Test"
        datetime="2026-06-15T20:00:00Z"
        datetimes={null}
        location={null}
        eventUrl="https://localpulse.nl/events/test"
      />
    ));
    await fireEvent.click(screen.getByText('ADD TO CALENDAR'));
    await fireEvent.click(screen.getByText('Download .ics'));
    expect(downloadIcsFileMock).toHaveBeenCalled();
  });
});
