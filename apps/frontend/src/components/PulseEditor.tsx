import { createSignal, createEffect, onCleanup, Show } from 'solid-js';
import { savePulseScript } from '@/lib/api';
import { getAccessToken } from '@/stores/auth';
import PulseScriptRenderer from './PulseScriptRenderer';

type SaveStatus = 'idle' | 'saving' | 'saved' | 'error';

interface PulseEditorProps {
  posterId: string;
  initialContent: string;
  onClose: () => void;
}

const DEBOUNCE_DELAY_MS = 1500;

function PulseEditor(props: PulseEditorProps) {
  const [content, setContent] = createSignal(props.initialContent);
  const [saveStatus, setSaveStatus] = createSignal<SaveStatus>('idle');
  const [errorMessage, setErrorMessage] = createSignal<string | null>(null);
  const [hasChanges, setHasChanges] = createSignal(false);

  let saveTimeout: number | undefined;

  const handleSave = async (value: string) => {
    const token = getAccessToken();
    if (!token) {
      setSaveStatus('error');
      setErrorMessage('Not authenticated');
      return;
    }

    setSaveStatus('saving');
    setErrorMessage(null);

    try {
      await savePulseScript(props.posterId, value, token);
      setSaveStatus('saved');
      setHasChanges(false);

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

  const debouncedSave = (value: string) => {
    if (saveTimeout) {
      clearTimeout(saveTimeout);
    }
    saveTimeout = window.setTimeout(() => handleSave(value), DEBOUNCE_DELAY_MS);
  };

  const handleInput = (e: InputEvent) => {
    const value = (e.target as HTMLTextAreaElement).value;
    setContent(value);
    setHasChanges(true);
    debouncedSave(value);
  };

  const handleKeyDown = (e: KeyboardEvent) => {
    if (e.key === 'Escape') {
      props.onClose();
    }
    if ((e.metaKey || e.ctrlKey) && e.key === 's') {
      e.preventDefault();
      if (saveTimeout) clearTimeout(saveTimeout);
      handleSave(content());
    }
  };

  onCleanup(() => {
    if (saveTimeout) clearTimeout(saveTimeout);
  });

  const statusDisplay = () => {
    switch (saveStatus()) {
      case 'saving':
        return { text: 'SAVING...', class: 'text-accent-gold' };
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
        <h2 class="font-mono text-sm font-bold text-fg-secondary uppercase tracking-wider">
          PULSE SCRIPT EDITOR
        </h2>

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
            class="px-4 py-2 bg-accent-gold text-bg-primary rounded font-mono text-sm font-semibold hover:bg-accent-gold/80 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            onClick={() => {
              if (saveTimeout) clearTimeout(saveTimeout);
              handleSave(content());
            }}
            disabled={saveStatus() === 'saving'}
          >
            {saveStatus() === 'saving' ? 'SAVING...' : 'SAVE'}
          </button>
          <button
            type="button"
            class="close-btn"
            onClick={props.onClose}
            aria-label="Close"
          />
        </div>
      </div>

      {/* Editor Split View */}
      <div class="pulse-editor-split">
        {/* Textarea Panel */}
        <div class="pulse-editor-panel pulse-editor-panel--markdown">
          <div class="pulse-editor-panel-header">
            <span class="pulse-editor-panel-label">
              MARKDOWN
            </span>
          </div>
          <textarea
            class="pulse-editor-textarea"
            value={content()}
            onInput={handleInput}
            placeholder="Write your pulse script here..."
            spellcheck={false}
          />
        </div>

        {/* Preview Panel */}
        <div class="pulse-editor-panel pulse-editor-panel--preview">
          <div class="pulse-editor-panel-header">
            <span class="pulse-editor-panel-label">
              PREVIEW
            </span>
          </div>
          <div class="pulse-editor-preview-content">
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
