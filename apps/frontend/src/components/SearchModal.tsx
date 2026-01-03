import { Dialog } from '@kobalte/core/dialog';
import { Show } from 'solid-js';
import { CloseIcon, ArrowRightIcon } from '@/components/icons';
import { SEARCH_INPUT_ID, SEARCH_PLACEHOLDER } from '@/pages/landing/searchConstants';

interface SearchModalProps {
  open: boolean;
  query: string;
  onOpenChange: (open: boolean) => void;
  onInput: (value: string) => void;
  onClear: () => void;
  onSubmit: () => void;
  submitDisabled: boolean;
}

function SearchModal(props: SearchModalProps) {
  const handleKeyDown = (event: KeyboardEvent) => {
    if (event.key === 'Enter' && !props.submitDisabled) {
      event.preventDefault();
      props.onSubmit();
    }
  };

  return (
    <Dialog open={props.open} onOpenChange={props.onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay class="search-modal-overlay" />
        <div class="search-modal-shell">
          <Dialog.Content class="search-modal-content">
            <label class="sr-only" for={SEARCH_INPUT_ID}>Search events</label>
            <div class="search-modal-input-row">
              <input
                id={SEARCH_INPUT_ID}
                type="search"
                class="search-modal-input"
                placeholder={SEARCH_PLACEHOLDER}
                value={props.query}
                onInput={(event) => props.onInput(event.currentTarget.value)}
                onKeyDown={handleKeyDown}
                autofocus
              />
              <Show when={props.query.length > 0}>
                <button
                  type="button"
                  class="search-modal-clear"
                  onClick={(event) => {
                    event.preventDefault();
                    props.onClear();
                  }}
                  aria-label="Clear search"
                >
                  Clear
                </button>
              </Show>
              <button
                type="button"
                class="search-modal-submit"
                onClick={(event) => {
                  event.preventDefault();
                  props.onSubmit();
                }}
                disabled={props.submitDisabled}
                aria-label="Submit search"
              >
                <ArrowRightIcon class="search-modal-submit-icon" />
              </button>
              <button
                type="button"
                class="search-modal-close"
                onClick={(event) => {
                  event.preventDefault();
                  props.onOpenChange(false);
                }}
                aria-label="Close search"
              >
                <CloseIcon class="search-modal-close-icon" />
              </button>
            </div>
          </Dialog.Content>
        </div>
      </Dialog.Portal>
    </Dialog>
  );
}

export default SearchModal;
