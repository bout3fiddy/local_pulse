import type { Accessor } from 'solid-js';
import {
  handlePlainTextDrop,
  handlePlainTextPaste,
} from '@/utils/plainTextEditing';

interface EventPageTitleFieldProps {
  title: Accessor<string>;
  isEditing: Accessor<boolean>;
  onCommit: (title: string) => void;
}

export default function EventPageTitleField(props: EventPageTitleFieldProps) {
  let originalTitle = '';

  return (
    <h1
      class="event-page-title"
      contentEditable={props.isEditing()}
      classList={{ 'event-page-editable': props.isEditing() }}
      onPaste={handlePlainTextPaste}
      onDrop={handlePlainTextDrop}
      onFocus={(e) => {
        originalTitle = e.currentTarget.textContent ?? '';
      }}
      onKeyDown={(e) => {
        if (e.key === 'Enter') {
          e.preventDefault();
          e.currentTarget.blur();
        }
        if (e.key === 'Escape') {
          e.preventDefault();
          e.stopPropagation();
          e.currentTarget.textContent = originalTitle;
          e.currentTarget.blur();
        }
      }}
      onBlur={(e) => {
        if (props.isEditing()) {
          props.onCommit((e.currentTarget.textContent ?? '').trim());
        }
      }}
    >
      {props.title()}
    </h1>
  );
}
