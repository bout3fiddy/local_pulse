import { Show } from 'solid-js';
import { Button } from '@/components/ui';

interface UploadFlowFooterProps {
  onCancel: () => void;
  onProcess: () => void;
  processDisabled: boolean;
  saving: boolean;
  hasDraftChanges: boolean;
  hasLastSaved: boolean;
  formatLastSaved: () => string;
}

function UploadFlowFooter(props: UploadFlowFooterProps) {
  return (
    <div class="sticky bottom-0 border-t border-[#1F181414] bg-[var(--color-bg-primary)] shadow-[0_-1px_3px_#1F18140F]">
      <div class="flex items-center justify-between max-w-7xl mx-auto px-12 max-md:px-4 py-4">
        <div class="flex items-center gap-3">
          <Button variant="ghost" size="sm" onClick={props.onCancel}>
            Cancel
          </Button>

          <div class="flex items-center gap-1">
            <Show when={props.saving}>
              <span class="size-[6px] rounded-full bg-[var(--color-accent-cyan)] animate-pulse" />
              <span class="font-mono text-[11px] leading-[14px] text-[#857A70]">Saving...</span>
            </Show>
            <Show when={!props.saving && props.hasDraftChanges}>
              <span class="size-[6px] rounded-full bg-[var(--color-accent-cyan)]" />
              <span class="font-mono text-[11px] leading-[14px] text-[#857A70]">Unsaved</span>
            </Show>
            <Show when={!props.saving && !props.hasDraftChanges && props.hasLastSaved}>
              <span class="size-[6px] rounded-full bg-[var(--color-accent-green)]" />
              <span class="font-mono text-[11px] leading-[14px] text-[#857A70]">
                Saved {props.formatLastSaved()}
              </span>
            </Show>
          </div>
        </div>

        <Button
          variant="action"
          size="sm"
          disabled={props.processDisabled}
          onClick={props.onProcess}
        >
          Process
        </Button>
      </div>
    </div>
  );
}

export default UploadFlowFooter;
