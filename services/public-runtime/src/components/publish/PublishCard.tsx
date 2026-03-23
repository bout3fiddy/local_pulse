import { Show, Switch, Match } from 'solid-js';
import { useNavigate } from '@solidjs/router';
import { Button } from '@/components/ui';
import type { PublishItem, PublishItemStatus } from '@/pages/publish/publishTypes';
import { createSlug, createCitySlug } from '@/utils/eventSlug';

interface PublishCardProps {
  item: PublishItem;
  onDelete: (id: string) => void;
  onRetry: (id: string) => void;
}

const BADGE_STYLES: Record<PublishItemStatus, string> = {
  draft: 'bg-[#1F181499]',
  processing: 'bg-[#0D98BABF]',
  failed: 'bg-[#C2182BBF]',
  published: 'bg-[#337B35BF]',
};

const BADGE_LABELS: Record<PublishItemStatus, string> = {
  draft: 'Draft',
  processing: 'Processing',
  failed: 'Failed',
  published: 'Published',
};

function StatusBadge(props: { status: PublishItemStatus }) {
  return (
    <span
      class={`inline-flex items-center gap-[5px] rounded px-2 py-[3px] text-white font-mono text-[11px] font-semibold uppercase tracking-[0.04em] leading-[14px] ${BADGE_STYLES[props.status]}`}
    >
      <Switch>
        <Match when={props.status === 'processing'}>
          <span class="size-[5px] rounded-full bg-white" />
        </Match>
        <Match when={props.status === 'failed'}>
          <svg class="size-[9px]" viewBox="0 0 9 9" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round">
            <line x1="1.5" y1="1.5" x2="7.5" y2="7.5" />
            <line x1="7.5" y1="1.5" x2="1.5" y2="7.5" />
          </svg>
        </Match>
        <Match when={props.status === 'published'}>
          <svg class="size-[9px]" viewBox="0 0 9 9" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
            <polyline points="1.5,4.5 3.5,7 7.5,2" />
          </svg>
        </Match>
      </Switch>
      {BADGE_LABELS[props.status]}
    </span>
  );
}

const ACTION_CLASS = 'font-mono text-[11px] !font-semibold !uppercase !tracking-[0.04em] !leading-[14px] !px-0 !py-0';

function PublishCard(props: PublishCardProps) {
  const navigate = useNavigate();

  const handlePrimaryAction = () => {
    if (props.item.kind === 'draft') {
      if (props.item.status === 'failed') {
        props.onRetry(props.item.id);
      } else {
        void navigate(`/publish/edit/${props.item.id}`);
      }
    } else {
      const { poster } = props.item;
      const titleSlug = createSlug(poster.title ?? '');
      const eventSlug = titleSlug ? `${titleSlug}--${poster.poster_id}` : poster.poster_id;
      const citySlug = createCitySlug(poster.venue_city);
      const path = citySlug ? `/events/${citySlug}/e/${eventSlug}/` : `/events/e/${eventSlug}/`;
      void navigate(path);
    }
  };

  const handleSecondaryAction = () => props.onDelete(props.item.id);

  const primaryActionLabel = () =>
    props.item.kind === 'draft'
      ? props.item.status === 'failed' ? 'Retry' : 'Continue'
      : 'View';

  const secondaryActionLabel = () =>
    props.item.kind === 'published' ? 'Remove' : 'Delete';

  const showActions = () => props.item.status !== 'processing';

  const statusTextColor = () => {
    switch (props.item.status) {
      case 'processing': return 'text-[var(--color-accent-cyan)]';
      case 'failed': return 'text-[var(--color-accent-red)]';
      default: return 'text-[#857A70]';
    }
  };

  return (
    <div class="flex flex-col rounded-[10px] overflow-clip bg-white border border-[#1F181414] min-w-[260px]">
      <div class="relative aspect-[319/280] bg-[var(--color-bg-secondary)] overflow-hidden">
        <Show when={props.item.posterUrl}>
          {(url) => (
            <img
              src={url()}
              alt={props.item.title ?? 'Event poster'}
              class="size-full object-cover"
              loading="lazy"
            />
          )}
        </Show>
        <div class="absolute top-3 left-3">
          <StatusBadge status={props.item.status} />
        </div>
      </div>

      <div class="flex flex-col gap-2 p-[14px]">
        <div class="flex flex-col">
          <Show when={props.item.title}>
            {(title) => (
              <h3 class="text-[15px] font-semibold leading-[130%] text-[#1F1814] font-sans truncate">
                {title()}
              </h3>
            )}
          </Show>
          <Show when={props.item.status === 'draft' && props.item.timeText}>
            <p class="text-[11px] leading-[16px] font-mono text-[#857A70]">
              {props.item.timeText}
            </p>
          </Show>
          <Show when={props.item.statusText && props.item.status !== 'draft'}>
            <p class={`text-[11px] leading-[16px] font-mono ${statusTextColor()}`}>
              {props.item.statusText}
            </p>
          </Show>
        </div>

        <Show when={props.item.status === 'processing' && props.item.timeText}>
          <p class="text-[11px] leading-[16px] font-mono text-[#857A70]">
            {props.item.timeText}
          </p>
        </Show>

        <Show when={showActions()}>
          <div class="flex items-center gap-3">
            <Button
              variant="text"
              size="sm"
              class={`${ACTION_CLASS} !text-[var(--color-action-primary)] hover:!text-[var(--color-action-primary-hover)] ${
                props.item.status === 'failed' ? '!text-[var(--color-accent-red)] hover:!text-[var(--color-accent-red-hover)]' : ''
              }`}
              onClick={handlePrimaryAction}
            >
              {primaryActionLabel()}
            </Button>
            <Button
              variant="text"
              size="sm"
              class={`${ACTION_CLASS} !text-[#857A70] hover:!text-[#5A524A]`}
              onClick={handleSecondaryAction}
            >
              {secondaryActionLabel()}
            </Button>
          </div>
        </Show>
      </div>
    </div>
  );
}

export default PublishCard;
