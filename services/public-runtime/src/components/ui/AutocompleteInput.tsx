import {
  createMemo,
  createResource,
  createSignal,
  For,
  mergeProps,
  onCleanup,
  onMount,
  Show,
  Switch,
  Match,
  type JSX,
} from 'solid-js';
import Input from './Input';

const DEFAULT_MIN_QUERY_LENGTH = 3;
const DEFAULT_DEBOUNCE_MS = 250;

export interface AutocompleteSuggestion {
  value: string;
  title: string;
  subtitle?: string;
  placeId?: string;
  mapsUrl?: string;
}

interface AutocompleteInputProps {
  id?: string;
  value: string;
  label?: string;
  hint?: string;
  error?: string;
  placeholder?: string;
  disabled?: boolean;
  minQueryLength?: number;
  debounceMs?: number;
  class?: string;
  fetchSuggestions: (query: string) => Promise<AutocompleteSuggestion[]>;
  onValueChange: (value: string) => void;
  onSelectSuggestion?: (suggestion: AutocompleteSuggestion) => void;
  onKeyDown?: (e: KeyboardEvent) => void;
}

function AutocompleteInput(rawProps: AutocompleteInputProps): JSX.Element {
  const props = mergeProps({ minQueryLength: DEFAULT_MIN_QUERY_LENGTH, debounceMs: DEFAULT_DEBOUNCE_MS }, rawProps);
  const [open, setOpen] = createSignal(false);
  const [debouncedQuery, setDebouncedQuery] = createSignal('');
  const [focused, setFocused] = createSignal(false);
  let debounceTimeout: number | undefined;
  let containerRef: HTMLDivElement | undefined;

  const [suggestions] = createResource(
    debouncedQuery,
    async (query) => {
      if (!query || query.length < props.minQueryLength) {
        return [];
      }
      return props.fetchSuggestions(query);
    },
    { initialValue: [] }
  );

  const showEmptyState = () =>
    !suggestions.loading && debouncedQuery().length >= props.minQueryLength && suggestions().length === 0;

  const shouldShowMenu = createMemo(() => {
    if (!open() || !focused() || props.disabled) {
      return false;
    }
    if (!debouncedQuery()) {
      return false;
    }
    return suggestions.loading || suggestions().length > 0 || showEmptyState();
  });

  const scheduleQuery = (value: string) => {
    if (debounceTimeout) {
      clearTimeout(debounceTimeout);
    }

    const trimmed = value.trim();
    if (trimmed.length < props.minQueryLength) {
      setDebouncedQuery('');
      setOpen(false);
      return;
    }

    debounceTimeout = window.setTimeout(() => {
      setDebouncedQuery(trimmed);
      setOpen(true);
    }, props.debounceMs);
  };

  const handleInput = (e: InputEvent) => {
    const nextValue = (e.target as HTMLInputElement).value;
    props.onValueChange(nextValue);
    scheduleQuery(nextValue);
  };

  const handleSelect = (suggestion: AutocompleteSuggestion) => {
    props.onValueChange(suggestion.value);
    props.onSelectSuggestion?.(suggestion);
    setOpen(false);
    setDebouncedQuery('');
  };

  const handleKeyDown = (e: KeyboardEvent) => {
    if (e.key === 'Escape') {
      setOpen(false);
    }

    if (e.key === 'Enter' && suggestions().length > 0 && open()) {
      e.preventDefault();
      handleSelect(suggestions()[0]);
      return;
    }

    props.onKeyDown?.(e);
  };

  const handleDocumentClick = (event: MouseEvent) => {
    const target = event.target as Node | null;
    if (!containerRef || !target) {
      return;
    }
    if (!containerRef.contains(target)) {
      setOpen(false);
    }
  };

  onMount(() => {
    document.addEventListener('mousedown', handleDocumentClick);
  });
  onCleanup(() => {
    document.removeEventListener('mousedown', handleDocumentClick);
  });

  onCleanup(() => {
    if (debounceTimeout) {
      clearTimeout(debounceTimeout);
    }
  });

  return (
    <div class="autocomplete-field" ref={containerRef}>
      <Input
        id={props.id}
        label={props.label}
        hint={props.hint}
        error={props.error}
        value={props.value}
        placeholder={props.placeholder}
        disabled={props.disabled}
        class={props.class}
        onInput={handleInput}
        onKeyDown={handleKeyDown}
        onFocus={() => {
          setFocused(true);
          if (props.value.trim().length >= props.minQueryLength) {
            scheduleQuery(props.value);
          }
        }}
        onBlur={() => setFocused(false)}
      />

      <Show when={shouldShowMenu()}>
        <div class="autocomplete-menu" role="listbox">
          <Switch>
            <Match when={suggestions.loading}>
              <div class="autocomplete-empty">Searching...</div>
            </Match>
            <Match when={suggestions().length > 0}>
              <For each={suggestions()}>
                {(suggestion) => (
                  <button
                    type="button"
                    class="autocomplete-item"
                    onMouseDown={(event) => event.preventDefault()}
                    onClick={() => handleSelect(suggestion)}
                  >
                    <span class="autocomplete-title">{suggestion.title}</span>
                    <Show when={suggestion.subtitle}>
                      <span class="autocomplete-subtitle">{suggestion.subtitle}</span>
                    </Show>
                  </button>
                )}
              </For>
            </Match>
            <Match when={showEmptyState()}>
              <div class="autocomplete-empty">No matches found</div>
            </Match>
          </Switch>
        </div>
      </Show>
    </div>
  );
}

export default AutocompleteInput;
