import { Popover } from '@kobalte/core/popover';
import type { JSX } from 'solid-js';
import AuthPanel from '@/components/AuthPanel';

interface AuthPopoverProps {
  trigger: JSX.Element;
}

function AuthPopover(props: AuthPopoverProps) {
  return (
    <Popover gutter={20} placement="bottom-end">
      <Popover.Trigger class="auth-popover-trigger" as="div">
        {props.trigger}
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content class="auth-popover-content">
          <AuthPanel />
        </Popover.Content>
      </Popover.Portal>
    </Popover>
  );
}

export default AuthPopover;
