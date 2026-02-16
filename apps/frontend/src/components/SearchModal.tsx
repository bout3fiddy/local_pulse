import { Show } from 'solid-js';
import { CloseIcon, ArrowRightIcon } from '@/components/icons';
import { SEARCH_PLACEHOLDER } from '@/pages/landing/searchConstants';
import { ModalShell } from '@/components/ui';
import SearchIntentChips, { type SearchTimeIntent } from '@/components/SearchIntentChips';
import SearchInputField from '@/components/ui/SearchInputField';

interface SearchModalProps {
  open: boolean;
  query: string;
  timeIntent: SearchTimeIntent | null;
  onTimeIntentChange: (intent: SearchTimeIntent | null) => void;
  city: string | null;
  cityOptions: string[];
  onCityChange: (city: string | null) => void;
  onOpenChange: (open: boolean) => void;
  onInput: (value: string) => void;
  onClear: () => void;
  onSubmit: () => void;
  submitDisabled: boolean;
}

function SearchModal(props: SearchModalProps) {
  return (
    <ModalShell
      open={props.open}
      onOpenChange={props.onOpenChange}
      overlayClass="search-modal-overlay"
      containerClass="search-modal-shell"
      contentClass="search-modal-content"
    >
      <div class="search-modal-input-row">
        <SearchInputField
          context="modal"
          class="search-modal-input"
          placeholder={SEARCH_PLACEHOLDER}
          value={props.query}
          onInput={props.onInput}
          onSubmit={props.onSubmit}
          onEscape={() => props.onOpenChange(false)}
          submitDisabled={props.submitDisabled}
          autoFocus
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
      <div class="search-modal-intents">
        <SearchIntentChips
          timeIntent={props.timeIntent}
          onTimeIntentChange={props.onTimeIntentChange}
          city={props.city}
          cityOptions={props.cityOptions}
          onCityChange={props.onCityChange}
        />
      </div>
    </ModalShell>
  );
}

export default SearchModal;
