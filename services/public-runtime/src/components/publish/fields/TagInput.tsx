import { createSignal, For, Show, createUniqueId } from 'solid-js';

interface TagInputProps {
  label: string;
  values: string[];
  onAdd: (tag: string) => void;
  onRemove: (index: number) => void;
  placeholder?: string;
  hint?: string;
}

/**
 * Single free-entry chip input. The user types a tag and presses Enter or
 * comma to commit; clicking the × on a chip removes it. Also accepts paste
 * of comma-separated text. Backend normalizes (lowercase, slug, dedupe).
 *
 * Used for both the `tags` and `performers` fields in the new
 * CreateDraftForm — same UI primitive, different label and key.
 */
function TagInput(props: TagInputProps) {
  const [draft, setDraft] = createSignal('');
  const inputId = createUniqueId();

  const commit = (raw: string) => {
    const parts = raw
      .split(/[,\n]/)
      .map((part) => part.trim())
      .filter(Boolean);
    for (const part of parts) {
      if (!props.values.includes(part)) {
        props.onAdd(part);
      }
    }
    setDraft('');
  };

  const handleKey = (event: KeyboardEvent) => {
    if (event.key === 'Enter' || event.key === ',') {
      event.preventDefault();
      commit((event.currentTarget as HTMLInputElement).value);
    }
    if (event.key === 'Backspace' && draft() === '' && props.values.length > 0) {
      props.onRemove(props.values.length - 1);
    }
  };

  return (
    <div class="flex flex-col gap-2">
      <label for={inputId} class="font-mono text-sm font-medium text-[#1F1814] tracking-[0.05em]">
        {props.label}
      </label>
      <div class="flex flex-wrap items-center gap-2 rounded-lg border border-[#1F18141F] bg-white px-3 py-2 focus-within:border-[var(--color-accent-cyan)]">
        <For each={props.values}>
          {(tag, index) => (
            <span class="inline-flex items-center gap-[6px] rounded-md bg-[#1F18140A] px-3 py-[6px] font-mono text-[11px] leading-[16px] text-[#5A524A]">
              {tag}
              <button
                type="button"
                class="text-[#857A70] hover:text-[var(--color-accent-red)] transition-colors"
                onClick={() => props.onRemove(index())}
                aria-label={`Remove ${tag}`}
              >
                ×
              </button>
            </span>
          )}
        </For>
        <input
          id={inputId}
          type="text"
          class="flex-1 min-w-[120px] bg-transparent font-sans text-[14px] leading-[20px] text-[#1F1814] placeholder:text-[#B8ADA3] focus:outline-none"
          placeholder={props.placeholder ?? 'Type and press Enter…'}
          value={draft()}
          onInput={(e) => setDraft((e.currentTarget as HTMLInputElement).value)}
          onKeyDown={handleKey}
          onBlur={(e) => {
            const value = (e.currentTarget as HTMLInputElement).value;
            if (value.trim()) commit(value);
          }}
        />
      </div>
      <Show when={props.hint}>
        <p class="font-mono text-[11px] leading-[16px] text-[#B8ADA3]">{props.hint}</p>
      </Show>
    </div>
  );
}

export default TagInput;
