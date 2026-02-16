import type { JSX } from 'solid-js';
import {
  SEARCH_FIELD_LABEL,
  getSearchFieldId,
  type SearchFieldContext,
} from '@/components/search/constants';
import { useSearchInputBehavior } from '@/hooks/useSearchInputBehavior';

interface SearchInputFieldProps {
  context: SearchFieldContext;
  value: string;
  onInput: (value: string) => void;
  placeholder: string;
  class: string;
  onSubmit?: () => void;
  onEscape?: () => void;
  submitDisabled?: boolean;
  autoFocus?: boolean;
  selectOnFocus?: boolean;
}

function SearchInputField(props: SearchInputFieldProps): JSX.Element {
  const { setInputRef, handleKeyDown } = useSearchInputBehavior({
    onSubmit: () => props.onSubmit,
    onEscape: () => props.onEscape,
    submitDisabled: () => props.submitDisabled ?? false,
    autoFocus: props.autoFocus ?? false,
    selectOnFocus: props.selectOnFocus ?? false,
  });

  return (
    <>
      <label class="sr-only" for={getSearchFieldId(props.context)}>
        {SEARCH_FIELD_LABEL}
      </label>
      <input
        id={getSearchFieldId(props.context)}
        ref={setInputRef}
        type="search"
        class={props.class}
        placeholder={props.placeholder}
        value={props.value}
        onInput={(event) => props.onInput(event.currentTarget.value)}
        onKeyDown={handleKeyDown}
        aria-label={SEARCH_FIELD_LABEL}
        autocomplete="off"
        spellcheck={false}
      />
    </>
  );
}

export default SearchInputField;
