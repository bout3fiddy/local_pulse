import { createSignal, For, Show } from 'solid-js';
import { Popover } from '@kobalte/core/popover';
import { Button } from '@/components/ui';
import {
  buildCalendarPayload,
  buildGoogleCalendarUrl,
  buildOutlookCalendarUrl,
  downloadIcsFile,
} from '@/lib/calendar';
import type { CalendarProvider } from '@/lib/calendar';
import { formatCompactDate, formatTime } from '@/utils/date';

const DATE_ONLY_PATTERN = /^\d{4}-\d{2}-\d{2}$/;

interface AddToCalendarPopoverProps {
  title: string;
  datetime: string | null;
  datetimes: string[] | null;
  location: string | null;
  eventUrl: string;
}

interface ProviderOption {
  id: CalendarProvider;
  label: string;
}

const PROVIDERS: ProviderOption[] = [
  { id: 'google', label: 'Google Calendar' },
  { id: 'outlook', label: 'Outlook Web' },
  { id: 'ics', label: 'Download .ics' },
];

function formatDateOption(isoString: string): string {
  const compact = formatCompactDate(isoString);
  if (DATE_ONLY_PATTERN.test(isoString)) return compact;
  return `${compact}, ${formatTime(isoString)}`;
}

function buildDescription(title: string, eventUrl: string): string {
  return `${title}\n\n${eventUrl}`;
}

function handleProviderAction(provider: CalendarProvider, payload: ReturnType<typeof buildCalendarPayload>): void {
  switch (provider) {
    case 'google': {
      const url = buildGoogleCalendarUrl(payload);
      window.open(url, '_blank', 'noopener,noreferrer');
      break;
    }
    case 'outlook': {
      const url = buildOutlookCalendarUrl(payload);
      window.open(url, '_blank', 'noopener,noreferrer');
      break;
    }
    case 'ics':
      downloadIcsFile(payload);
      break;
  }
}

function CalendarIcon() {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      fill="none"
      viewBox="0 0 24 24"
      stroke-width={1.5}
      stroke="currentColor"
      class="size-5"
    >
      <path
        stroke-linecap="round"
        stroke-linejoin="round"
        d="M6.75 3v2.25M17.25 3v2.25M3 18.75V7.5a2.25 2.25 0 0 1 2.25-2.25h13.5A2.25 2.25 0 0 1 21 7.5v11.25m-18 0A2.25 2.25 0 0 0 5.25 21h13.5A2.25 2.25 0 0 0 21 18.75m-18 0v-7.5A2.25 2.25 0 0 1 5.25 9h13.5A2.25 2.25 0 0 1 21 11.25v7.5m-9-6h.008v.008H12v-.008ZM12 15h.008v.008H12V15Zm0 2.25h.008v.008H12v-.008ZM9.75 15h.008v.008H9.75V15Zm0 2.25h.008v.008H9.75v-.008ZM7.5 15h.008v.008H7.5V15Zm0 2.25h.008v.008H7.5v-.008Zm6.75-4.5h.008v.008h-.008v-.008Zm0 2.25h.008v.008h-.008V15Zm0 2.25h.008v.008h-.008v-.008Zm2.25-4.5h.008v.008H16.5v-.008Zm0 2.25h.008v.008H16.5V15Z"
      />
    </svg>
  );
}

function AddToCalendarPopover(props: AddToCalendarPopoverProps) {
  const [selectedDate, setSelectedDate] = createSignal<string | null>(null);
  const [open, setOpen] = createSignal(false);

  const dates = (): string[] => {
    if (props.datetimes && props.datetimes.length > 1) {
      return [...props.datetimes].sort((a, b) => new Date(a).getTime() - new Date(b).getTime());
    }
    return [];
  };

  const hasMultipleDates = () => dates().length > 1;

  const effectiveDatetime = (): string | null => {
    if (hasMultipleDates()) return selectedDate();
    if (props.datetimes?.length === 1) return props.datetimes[0];
    return props.datetime;
  };

  const showProviders = () => !hasMultipleDates() || selectedDate() !== null;

  const handleProviderClick = (provider: CalendarProvider) => {
    const dt = effectiveDatetime();
    if (!dt) return;

    const payload = buildCalendarPayload({
      title: props.title,
      datetime: dt,
      location: props.location,
      description: buildDescription(props.title, props.eventUrl),
    });

    handleProviderAction(provider, payload);
    setOpen(false);
    setSelectedDate(null);
  };

  const handleDateSelect = (date: string) => {
    setSelectedDate(date);
  };

  const handleBack = () => {
    setSelectedDate(null);
  };

  const handleOpenChange = (isOpen: boolean) => {
    setOpen(isOpen);
    if (!isOpen) setSelectedDate(null);
  };

  const hasDate = () => props.datetime || (props.datetimes && props.datetimes.length > 0);

  return (
    <Show when={hasDate()}>
      <Popover open={open()} onOpenChange={handleOpenChange} gutter={8} placement="bottom">
        <Popover.Trigger
          as="button"
          class="calendar-popover-trigger inline-flex h-9 items-center gap-1.5 rounded border border-border bg-transparent px-3 font-mono text-xs font-medium uppercase tracking-wider text-fg-secondary transition-colors duration-150 hover:border-fg-secondary hover:text-fg-primary shrink-0 whitespace-nowrap"
        >
          <CalendarIcon />
          <span>ADD TO CALENDAR</span>
        </Popover.Trigger>
        <Popover.Portal>
          <Popover.Content class="calendar-popover-content">
            <Show
              when={showProviders()}
              fallback={
                <div class="flex flex-col gap-1">
                  <div class="mb-2 font-mono text-[0.65rem] uppercase tracking-widest text-fg-tertiary">
                    Select date
                  </div>
                  <For each={dates()}>
                    {(date) => (
                      <button
                        type="button"
                        class="calendar-popover-item"
                        onClick={() => handleDateSelect(date)}
                      >
                        {formatDateOption(date)}
                      </button>
                    )}
                  </For>
                </div>
              }
            >
              <div class="flex flex-col gap-1">
                <Show when={hasMultipleDates()}>
                  <button
                    type="button"
                    class="calendar-popover-item mb-1 text-fg-tertiary"
                    onClick={handleBack}
                  >
                    <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width={2} stroke="currentColor" class="size-3.5">
                      <path stroke-linecap="round" stroke-linejoin="round" d="M15.75 19.5 8.25 12l7.5-7.5" />
                    </svg>
                    <span>{formatDateOption(selectedDate()!)}</span>
                  </button>
                </Show>
                <For each={PROVIDERS}>
                  {(provider) => (
                    <button
                      type="button"
                      class="calendar-popover-item"
                      onClick={() => handleProviderClick(provider.id)}
                    >
                      {provider.label}
                    </button>
                  )}
                </For>
              </div>
            </Show>
          </Popover.Content>
        </Popover.Portal>
      </Popover>
    </Show>
  );
}

export default AddToCalendarPopover;
