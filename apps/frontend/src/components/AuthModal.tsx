import { BaseModal } from '@/components/ui';
import AuthPanel from '@/components/AuthPanel';

interface AuthModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

function AuthModal(props: AuthModalProps) {
  return (
    <BaseModal
      open={props.open}
      onOpenChange={props.onOpenChange}
      title="Sign in"
      size="md"
    >
      <AuthPanel />
    </BaseModal>
  );
}

export default AuthModal;
