import { Show, createSignal } from "solid-js";

import { describeProviders } from "@/lib/embeds";

import EmbedIframe from "./EmbedIframe";

const SUPPORTED_PROVIDERS_LIST = describeProviders();
const PLACEHOLDER_TEXT = `Paste ${SUPPORTED_PROVIDERS_LIST} URL...`;

/**
 * Embed wrapper with Change / Remove controls — reused by the live event page
 * edit mode and the draft edit page. `onChange` returns a non-null error
 * string to surface inline validation from the caller's URL resolver; on
 * success it returns null and the editor closes.
 */
export default function EditableEmbed(props: {
  url: string;
  index: number;
  onDelete: (index: number) => void;
  onChange: (index: number, newUrl: string) => string | null;
}) {
  const [editing, setEditing] = createSignal(false);
  const [inputValue, setInputValue] = createSignal("");
  const [error, setError] = createSignal<string | null>(null);

  function handleApply() {
    const val = inputValue().trim();
    if (!val) return;
    const err = props.onChange(props.index, val);
    if (err) {
      setError(err);
    } else {
      setEditing(false);
      setInputValue("");
      setError(null);
    }
  }

  function handleCancel() {
    setEditing(false);
    setInputValue("");
    setError(null);
  }

  return (
    <div class="event-page-embed-shell">
      <Show when={!editing()}>
        <div class="event-page-embed-toolbar">
          <button
            type="button"
            class="event-page-embed-btn"
            onClick={() => {
              setEditing(true);
              setError(null);
            }}
          >
            Change
          </button>
          <button
            type="button"
            class="event-page-embed-btn event-page-embed-btn--danger"
            onClick={() => props.onDelete(props.index)}
          >
            Remove
          </button>
        </div>
      </Show>
      <EmbedIframe url={props.url} />
      <Show when={editing()}>
        <div class="event-page-embed-url-input">
          <div>
            <input
              type="text"
              placeholder={PLACEHOLDER_TEXT}
              value={inputValue()}
              onInput={(e) => {
                setInputValue(e.currentTarget.value);
                setError(null);
              }}
              onKeyDown={(e) => {
                if (e.key === "Escape") {
                  e.stopPropagation();
                  handleCancel();
                }
                if (e.key === "Enter") {
                  handleApply();
                }
              }}
              style="width: 100%; height: 24px; padding: 0 8px; border: 1px solid rgba(139, 69, 19, 0.15); border-radius: 4px; font-size: 10px; outline: none; background: transparent; box-sizing: border-box;"
              ref={(el) => setTimeout(() => el.focus(), 0)}
            />
            <Show when={error()}>
              <div style="color: #993006; font-size: 12px; margin-top: 4px;">
                {error()}
              </div>
            </Show>
          </div>
          <div class="event-page-embed-url-actions">
            <button
              type="button"
              class="event-page-btn-primary"
              style="height: 24px; padding: 0 10px; font-size: 10px;"
              onClick={handleApply}
            >
              Apply
            </button>
            <button
              type="button"
              class="event-page-btn-secondary"
              style="height: 24px; padding: 0 10px; font-size: 10px;"
              onClick={handleCancel}
            >
              <span>Cancel</span>
            </button>
          </div>
        </div>
      </Show>
    </div>
  );
}
