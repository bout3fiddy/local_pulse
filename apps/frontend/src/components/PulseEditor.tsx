import { createSignal, Show } from 'solid-js';
import { savePulseScript } from '@/lib/api';
import { getAccessToken } from '@/stores/auth';
import { dispatchPosterPublished } from '@/utils/posterEvents';
import PulseScriptRenderer from './PulseScriptRenderer';

type SaveStatus = 'idle' | 'saving' | 'saved' | 'error';

interface PulseEditorProps {
  posterId: string;
  initialContent: string;
  onClose: () => void;
  onSaveSuccess?: (content: string) => void;
  onPublishSuccess?: (posterId: string) => void;
  isPublished?: boolean;
}

function PulseEditor(props: PulseEditorProps) {
  const [content, setContent] = createSignal(props.initialContent);
  const [saveStatus, setSaveStatus] = createSignal<SaveStatus>('idle');
  const [errorMessage, setErrorMessage] = createSignal<string | null>(null);
  const [hasChanges, setHasChanges] = createSignal(false);
  const [published, setPublished] = createSignal<boolean>(props.isPublished ?? true);
  const isPublished = () => published();

  const handleSave = async (value: string) => {
    const token = getAccessToken();
    if (!token) {
      setSaveStatus('error');
      setErrorMessage('Not authenticated');
      return;
    }

    const wasPublished = isPublished();
    setSaveStatus('saving');
    setErrorMessage(null);

    try {
      await savePulseScript(props.posterId, value, token);
      setSaveStatus('saved');
      setHasChanges(false);
      setPublished(true);
      props.onSaveSuccess?.(value);
      if (!wasPublished) {
        dispatchPosterPublished(props.posterId);
        props.onPublishSuccess?.(props.posterId);
      }

      setTimeout(() => {
        if (saveStatus() === 'saved') {
          setSaveStatus('idle');
        }
      }, 2000);
    } catch (err) {
      setSaveStatus('error');
      setErrorMessage(err instanceof Error ? err.message : 'Save failed');
    }
  };

  const handleInput = (e: InputEvent) => {
    const value = (e.target as HTMLTextAreaElement).value;
    setContent(value);
    setHasChanges(true);
  };

  const handleKeyDown = (e: KeyboardEvent) => {
    if (e.key === 'Escape') {
      if (saveStatus() === 'saving') return;
      props.onClose();
    }
    if ((e.metaKey || e.ctrlKey) && e.key === 's') {
      e.preventDefault();
      handleSave(content());
    }
  };

  const statusDisplay = () => {
    switch (saveStatus()) {
      case 'saving':
        return { text: 'SAVING...', class: 'text-accent-blue' };
      case 'saved':
        return { text: 'SAVED', class: 'text-accent-green' };
      case 'error':
        return { text: errorMessage() || 'ERROR', class: 'text-accent-red' };
      default:
        return hasChanges()
          ? { text: 'UNSAVED', class: 'text-fg-tertiary' }
          : { text: '', class: '' };
    }
  };

  return (
    <div
      class="fixed inset-0 bg-bg-primary flex flex-col"
      style={{ "z-index": "var(--z-modal)" }}
      onKeyDown={handleKeyDown}
    >
      {/* Header */}
      <div class="flex items-center justify-between px-4 py-3 border-b border-border bg-bg-secondary">
        <div />

        <div class="flex items-center gap-4">
          <Show when={statusDisplay().text}>
            <span class={`font-mono text-xs font-bold uppercase tracking-wider ${statusDisplay().class}`}>
              {statusDisplay().text}
            </span>
          </Show>
          <span class="font-mono text-xs text-fg-tertiary hidden sm:inline">
            ESC to close
          </span>
          <button
            type="button"
            class="px-4 py-2 bg-accent-blue text-bg-primary rounded font-mono text-sm font-semibold hover:bg-accent-blue/80 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            onClick={() => handleSave(content())}
            disabled={saveStatus() === 'saving'}
          >
            {saveStatus() === 'saving' ? 'SAVING...' : isPublished() ? 'SAVE' : 'PUBLISH'}
          </button>
          <button
            type="button"
            class="close-btn"
            onClick={() => {
              if (saveStatus() === 'saving') return;
              props.onClose();
            }}
            aria-label="Close"
            disabled={saveStatus() === 'saving'}
            aria-disabled={saveStatus() === 'saving'}
          />
        </div>
      </div>

      {/* Editor Split View */}
      <div class="flex-1 flex flex-col md:flex-row overflow-hidden">
        {/* Textarea Panel */}
        <div class="flex-1 flex flex-col border-b md:border-b-0 md:border-r border-border min-h-[40vh] md:min-h-0">
          <textarea
            class="flex-1 w-full p-4 bg-bg-primary text-fg-primary font-mono text-sm leading-relaxed resize-none focus:outline-none placeholder:text-fg-tertiary"
            value={content()}
            onInput={handleInput}
            placeholder="Write your pulse script here..."
            spellcheck={false}
          />
        </div>

        {/* Preview Panel */}
        <div class="flex-1 flex flex-col overflow-hidden min-h-[40vh] md:min-h-0">
          <div class="flex-1 overflow-y-auto p-4 bg-bg-secondary">
            <PulseScriptRenderer
              markdown={content()}
              class="max-w-none"
            />
          </div>
        </div>
      </div>
    </div>
  );
}

export default PulseEditor;
