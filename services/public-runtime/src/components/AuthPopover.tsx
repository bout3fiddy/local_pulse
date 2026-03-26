import { Popover } from '@kobalte/core/popover';
import type { JSX } from 'solid-js';
import AuthPanel from '@/components/AuthPanel';

interface AuthPopoverProps {
  trigger: JSX.Element;
  onOpenChange?: (open: boolean) => void;
}

function AuthPopover(props: AuthPopoverProps) {
  return (
    <Popover gutter={20} placement="bottom-end" onOpenChange={props.onOpenChange}>
      <Popover.Trigger class="auth-popover-trigger" as="div">
        {props.trigger}
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content class="auth-popover-content">
          {/* No title here — the SIGN IN button is self-explanatory; a heading is redundant. */}
          <div class="auth-popover-header">
            <Popover.CloseButton class="close-btn" aria-label="Close" />
          </div>
          <AuthPanel />
        </Popover.Content>
      </Popover.Portal>
    </Popover>
  );
}

export default AuthPopover;
