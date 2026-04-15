import { createSignal, type JSX } from "solid-js";
import {
  handlePlainTextPaste,
  handlePlainTextDrop,
} from "@/utils/plainTextEditing";

interface ContentEditableFieldProps {
  /** Initial/current text value (rendered as children) */
  value?: string;
  /** Called when content is committed (blur) */
  onCommit?: (text: string) => void;
  /** Called on every input event */
  onInput?: (text: string) => void;
  /** Whether Enter key blurs the element (default: false for multiline) */
  enterBlurs?: boolean;
  /** Whether Escape reverts to original value (default: false) */
  escapeReverts?: boolean;
  /** Additional CSS class */
  class?: string;
  /** Placeholder text via data-placeholder for CSS :empty state */
  placeholder?: string;
  /** Ref callback — receives the underlying div so callers can read/focus it */
  ref?: (el: HTMLDivElement) => void;
}

export default function ContentEditableField(props: ContentEditableFieldProps) {
  let ref!: HTMLDivElement;
  const [originalText, setOriginalText] = createSignal("");

  const handleFocus: JSX.EventHandler<HTMLDivElement, FocusEvent> = () => {
    if (props.escapeReverts) {
      setOriginalText(ref.innerText);
    }
  };

  const handleKeyDown: JSX.EventHandler<HTMLDivElement, KeyboardEvent> = (
    e,
  ) => {
    if (props.enterBlurs && e.key === "Enter") {
      e.preventDefault();
      ref.blur();
    }
    if (props.escapeReverts && e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      ref.innerText = originalText();
      ref.blur();
    }
  };

  const handleBlur: JSX.EventHandler<HTMLDivElement, FocusEvent> = () => {
    props.onCommit?.(ref.innerText);
  };

  const handleInput: JSX.EventHandler<HTMLDivElement, InputEvent> = () => {
    props.onInput?.(ref.innerText);
  };

  return (
    <div
      ref={(el) => {
        ref = el;
        props.ref?.(el);
      }}
      contentEditable={true}
      class={props.class}
      data-placeholder={props.placeholder}
      onFocus={handleFocus}
      onKeyDown={handleKeyDown}
      onBlur={handleBlur}
      onInput={handleInput}
      onPaste={handlePlainTextPaste}
      onDrop={handlePlainTextDrop}
    >
      {props.value}
    </div>
  );
}
