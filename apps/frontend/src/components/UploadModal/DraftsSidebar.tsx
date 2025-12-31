import { Show, For } from 'solid-js';
import type { Draft } from '@lib/api/drafts';
import type { UserPoster } from '@lib/api/events';
import { Button, Spinner } from '@/components/ui';
import { signOut } from '@stores/auth';
import DraftListItem from './DraftListItem';
import PublishedListItem from './PublishedListItem';

type ExpandedSection = 'drafts' | 'published' | null;

interface DraftsSidebarProps {
  drafts: Draft[];
  draftsLoading: boolean;
  publishedPosters: UserPoster[];
  publishedLoading: boolean;
  selectedDraftId: string | null;
  onSelectDraft: (draft: Draft) => void;
  onSelectPublished: (poster: UserPoster) => void;
  onDeleteDraft: (draftId: string) => void;
  onDeletePublished: (posterId: string) => Promise<void>;
  onNewUpload: () => void;
  isNewUpload: boolean;
  expandedSection: () => ExpandedSection;
  onExpandedSectionChange: (section: ExpandedSection) => void;
}

function DraftsSidebar(props: DraftsSidebarProps) {
  const toggleSection = (section: 'drafts' | 'published') => {
    props.onExpandedSectionChange(props.expandedSection() === section ? null : section);
  };

  return (
    <div class="flex flex-col h-full border-r border-border bg-bg-secondary">
      <div class="p-4 border-b border-border">
        <Button
          variant="primary"
          size="md"
          onClick={props.onNewUpload}
          class="w-full"
        >
          <svg class="size-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4" />
          </svg>
          New Upload
        </Button>
      </div>

      <div class="flex-1 overflow-y-auto">
        <div class="border-b border-border">
          <button
            type="button"
            onClick={() => toggleSection('drafts')}
            class="w-full flex items-center justify-between p-3 font-mono text-xs font-bold uppercase tracking-wider text-fg-secondary hover:text-fg-primary transition-colors"
          >
            <span class="flex items-center gap-2">
              <svg class="size-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" />
              </svg>
              Drafts
              <Show when={props.drafts.length > 0}>
                <span class="px-1.5 py-0.5 bg-bg-tertiary text-fg-tertiary text-xs">
                  {props.drafts.length}
                </span>
              </Show>
            </span>
            <svg
              class="size-4 transition-transform"
              classList={{ 'rotate-180': props.expandedSection() === 'drafts' }}
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
            </svg>
          </button>

          <Show when={props.expandedSection() === 'drafts'}>
            <div class="pb-2">
              <Show
                when={!props.draftsLoading}
                fallback={
                  <div class="flex justify-center py-4">
                    <Spinner size="sm" />
                  </div>
                }
              >
                <Show
                  when={props.drafts.length > 0}
                  fallback={
                    <p class="px-4 py-3 font-mono text-xs text-fg-tertiary italic">
                      No drafts yet
                    </p>
                  }
                >
                  <For each={props.drafts}>
                    {(draft) => (
                      <DraftListItem
                        draft={draft}
                        isSelected={props.selectedDraftId === draft.id}
                        onClick={() => props.onSelectDraft(draft)}
                        onDelete={() => props.onDeleteDraft(draft.id)}
                      />
                    )}
                  </For>
                </Show>
              </Show>
            </div>
          </Show>
        </div>

        <div>
          <button
            type="button"
            onClick={() => toggleSection('published')}
            class="w-full flex items-center justify-between p-3 font-mono text-xs font-bold uppercase tracking-wider text-fg-secondary hover:text-fg-primary transition-colors"
          >
            <span class="flex items-center gap-2">
              <svg class="size-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
              Published
              <Show when={props.publishedPosters.length > 0}>
                <span class="px-1.5 py-0.5 bg-accent-green/20 text-accent-green text-xs">
                  {props.publishedPosters.length}
                </span>
              </Show>
            </span>
            <svg
              class="size-4 transition-transform"
              classList={{ 'rotate-180': props.expandedSection() === 'published' }}
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
            </svg>
          </button>

          <Show when={props.expandedSection() === 'published'}>
            <div class="pb-2">
              <Show
                when={!props.publishedLoading}
                fallback={
                  <div class="flex justify-center py-4">
                    <Spinner size="sm" />
                  </div>
                }
              >
                <Show
                  when={props.publishedPosters.length > 0}
                  fallback={
                    <p class="px-4 py-3 font-mono text-xs text-fg-tertiary italic">
                      No published posters yet
                    </p>
                  }
                >
                  <For each={props.publishedPosters}>
                    {(poster) => (
                      <PublishedListItem
                        poster={poster}
                        onSelect={() => props.onSelectPublished(poster)}
                        onDelete={() => props.onDeletePublished(poster.poster_id)}
                      />
                    )}
                  </For>
                </Show>
              </Show>
            </div>
          </Show>
        </div>
      </div>

      <div class="p-4 border-t border-border">
        <button
          type="button"
          onClick={() => signOut()}
          class="w-full flex items-center justify-center gap-2 px-3 py-2 font-mono text-xs text-fg-secondary hover:text-accent-red hover:bg-bg-tertiary transition-colors"
        >
          <svg class="size-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1" />
          </svg>
          Sign Out
        </button>
      </div>
    </div>
  );
}

export default DraftsSidebar;
