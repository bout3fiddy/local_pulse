import { For, type JSX } from 'solid-js';
import ModalShell from '@/design-system/primitives/ModalShell';
import { MODAL_SURFACE_MD_WARM } from '@/design-system/primitives/modalPrimitives';
import {
  CALENDAR_MODAL_COPY,
  CALENDAR_OPTIONS,
  type CalendarOptionId,
} from '@/content/calendar/calendarModalContent';
import type { EventSummary, EventDetail } from '@localpulse/api-contracts';
import {
  buildCalendarEventData,
  openCalendar,
} from '@/utils/calendar';

// ---- Monochrome calendar provider icons (matching ShareModal's icon style) ----

function GoogleIcon(): JSX.Element {
  return (
    <svg viewBox="0 0 24 24" fill="currentColor">
      <path d="M12.48 10.92v3.28h7.84c-.24 1.84-.853 3.187-1.787 4.133-1.147 1.147-2.933 2.4-6.053 2.4-4.827 0-8.6-3.893-8.6-8.72s3.773-8.72 8.6-8.72c2.6 0 4.507 1.027 5.907 2.347l2.307-2.307C18.747 1.44 16.133 0 12.48 0 5.867 0 .307 5.387.307 12s5.56 12 12.173 12c3.573 0 6.267-1.173 8.373-3.36 2.16-2.16 2.84-5.213 2.84-7.667 0-.76-.053-1.467-.173-2.053H12.48z" />
    </svg>
  );
}

function AppleIcon(): JSX.Element {
  return (
    <svg viewBox="0 0 24 24" fill="currentColor">
      <path d="M12.152 6.896c-.948 0-2.415-1.078-3.96-1.04-2.04.027-3.91 1.183-4.961 3.014-2.117 3.675-.546 9.103 1.519 12.09 1.013 1.454 2.208 3.09 3.792 3.039 1.52-.065 2.09-.987 3.935-.987 1.831 0 2.35.987 3.96.948 1.637-.026 2.676-1.48 3.676-2.948 1.156-1.688 1.636-3.325 1.662-3.415-.039-.013-3.182-1.221-3.22-4.857-.026-3.04 2.48-4.494 2.597-4.559-1.429-2.09-3.623-2.324-4.39-2.376-2-.156-3.675 1.09-4.61 1.09zM15.53 3.83c.843-1.012 1.4-2.427 1.245-3.83-1.207.052-2.662.805-3.532 1.818-.78.896-1.454 2.338-1.273 3.714 1.338.104 2.715-.688 3.559-1.701" />
    </svg>
  );
}

function OutlookIcon(): JSX.Element {
  return (
    <svg viewBox="0 0 24 24" fill="currentColor">
      <path d="M7.88 12.04q0 1.325-.3 2.13-.3.81-.87 1.23-.57.42-1.35.42-.765 0-1.35-.42-.585-.42-.885-1.23-.3-.81-.3-2.13 0-1.305.3-2.13.3-.825.885-1.245.585-.42 1.35-.42.78 0 1.35.42.57.42.87 1.245.3.825.3 2.13zm-1.005 0q0-1.095-.21-1.755-.21-.66-.585-.96-.375-.3-.87-.3t-.87.3q-.375.3-.585.96-.21.66-.21 1.755 0 1.11.21 1.77.21.66.585.945.375.285.87.285t.87-.285q.375-.285.585-.945.21-.66.21-1.77zM24 12v9.38q0 .69-.24 1.095-.24.405-.72.585l-8.76 2.85q-.09.03-.18.045-.09.015-.18.015-.135 0-.3-.03-.165-.03-.3-.09l-12-4.41Q.42 21.06.21 20.7 0 20.34 0 19.62V4.38q0-.63.3-1.005.3-.375.75-.525L9.27.105q.195-.06.39-.075Q9.855.015 10.05.03q.105.015.255.045l13.2 3.465q.255.075.375.255.12.18.12.465zm-9.57 1.56V6.27l-6.27 1.74v14.19l6.27-1.74v-6.9z" />
    </svg>
  );
}

function YahooIcon(): JSX.Element {
  return (
    <svg viewBox="0 0 24 24" fill="currentColor">
      <path d="M0 7.97h4.195l3.182 7.817 3.206-7.817h4.098L7.987 22.058h-4.13l1.674-3.876zm14.74-.528h3.94L24 19.686h-3.883zM16.57 3.942a2.328 2.328 0 012.359 2.329 2.345 2.345 0 01-2.359 2.345c-1.309 0-2.36-1.06-2.36-2.345 0-1.299 1.051-2.329 2.36-2.329z" />
    </svg>
  );
}

function calendarIcon(id: CalendarOptionId): JSX.Element {
  switch (id) {
    case 'google': return <GoogleIcon />;
    case 'apple': return <AppleIcon />;
    case 'outlook': return <OutlookIcon />;
    case 'yahoo': return <YahooIcon />;
  }
}

// ---- Component ----

interface CalendarModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  event: EventSummary;
  detail?: EventDetail | null;
}

function CalendarModal(props: CalendarModalProps) {
  const handleSelect = (id: CalendarOptionId) => {
    const data = buildCalendarEventData(props.event, props.detail);
    openCalendar(id, data);
    props.onOpenChange(false);
  };

  return (
    <ModalShell open={props.open} onOpenChange={props.onOpenChange} contentClass={MODAL_SURFACE_MD_WARM}>
      <div class="modal-sheet-handle" aria-hidden="true" />
      <div class="flex items-center justify-between mb-4">
        <div />
        <button
          type="button"
          onClick={() => props.onOpenChange(false)}
          class="close-btn"
          aria-label="Close"
        />
      </div>
      <h2 class="font-mono text-sm font-bold uppercase tracking-wider text-action-primary text-center mb-4">{CALENDAR_MODAL_COPY.title}</h2>
      <div class="flex flex-wrap justify-center gap-x-5 gap-y-5 py-2">
        <For each={CALENDAR_OPTIONS}>
          {(option) => (
            <button
              type="button"
              onClick={() => handleSelect(option.id)}
              class="group flex flex-col items-center gap-2"
            >
              <div
                class="flex items-center justify-center w-11 h-11 rounded-full transition-colors duration-150 text-[#5A524A] group-hover:text-[#262626] group-hover:bg-[rgba(31,24,20,0.04)] [&>svg]:w-5 [&>svg]:h-5"
                style={{ 'box-shadow': 'inset 0 0 0 1px rgba(31, 24, 20, 0.1)' }}
              >
                {calendarIcon(option.id)}
              </div>
              <span
                class="font-mono font-semibold uppercase text-[#8A7E74] transition-colors duration-150 group-hover:text-[#5A524A]"
                style={{ 'font-size': '10px', 'letter-spacing': '0.05em' }}
              >
                {option.label}
              </span>
            </button>
          )}
        </For>
      </div>
    </ModalShell>
  );
}

export default CalendarModal;
