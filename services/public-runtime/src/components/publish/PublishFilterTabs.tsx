import { Show } from 'solid-js';
import FilterChipTrack, { type FilterChipTrackItem } from '@/components/FilterChipTrack';
import type { PublishFilter } from '@/pages/publish/publishTypes';

interface FilterCounts {
  all: number;
  drafts: number;
  processing: number;
  published: number;
  failed: number;
}

interface PublishFilterTabsProps {
  activeFilter: PublishFilter;
  counts: FilterCounts;
  onFilterChange: (filter: PublishFilter) => void;
}

const TAB_KEYS: { key: PublishFilter; label: string; dot?: boolean }[] = [
  { key: 'all', label: 'All' },
  { key: 'drafts', label: 'Drafts' },
  { key: 'processing', label: 'Processing' },
  { key: 'published', label: 'Published' },
  { key: 'failed', label: 'Failed', dot: true },
];

function PublishFilterTabs(props: PublishFilterTabsProps) {
  const items = (): FilterChipTrackItem[] =>
    TAB_KEYS.map((tab) => ({
      key: tab.key,
      label: (
        <span class="inline-flex items-center gap-[5px]">
          <Show when={tab.dot && props.counts[tab.key] > 0}>
            <span class="size-[5px] rounded-full bg-[var(--color-accent-red)]" />
          </Show>
          {tab.label} {props.counts[tab.key]}
        </span>
      ),
      active: props.activeFilter === tab.key,
      onClick: () => props.onFilterChange(tab.key),
    }));

  return (
    <FilterChipTrack
      items={items()}
      variant="event-filter"
      role="tablist"
      ariaLabel="Filter posters"
    />
  );
}

export default PublishFilterTabs;
