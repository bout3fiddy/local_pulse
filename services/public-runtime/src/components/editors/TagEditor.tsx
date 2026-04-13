import { Show, For, createSignal, type Accessor } from "solid-js";

interface TagEditorProps {
  tags: Accessor<string[]>;
  onAdd: (tag: string) => void;
  onRemove: (tag: string) => void;
}

export default function TagEditor(props: TagEditorProps) {
  const [addingTag, setAddingTag] = createSignal(false);

  return (
    <>
      <For each={props.tags()}>
        {(tag) => (
          <span class="event-page-tag event-page-tag--editable">
            {tag}
            <button
              type="button"
              class="event-page-tag-remove"
              onClick={() => props.onRemove(tag)}
            >
              &times;
            </button>
          </span>
        )}
      </For>
      <Show
        when={addingTag()}
        fallback={
          <button
            type="button"
            class="event-page-tag event-page-tag--add"
            onClick={() => setAddingTag(true)}
          >
            + Add tag
          </button>
        }
      >
        <form
          class="event-page-tag-form"
          onSubmit={(e) => {
            e.preventDefault();
            const value = (
              new FormData(e.currentTarget).get("tag") as string
            )?.trim();
            if (value) props.onAdd(value);
            setAddingTag(false);
          }}
        >
          <input
            name="tag"
            type="text"
            class="event-page-tag-input"
            placeholder="Add tag…"
            autofocus
            onKeyDown={(e) => {
              if (e.key === "Escape") {
                e.preventDefault();
                setAddingTag(false);
              }
            }}
            onBlur={() => setAddingTag(false)}
          />
        </form>
      </Show>
    </>
  );
}
