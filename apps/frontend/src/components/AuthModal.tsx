import { BaseModal } from '@/components/ui';
import AuthPanel from '@/components/AuthPanel';

interface AuthModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  variant?: 'full' | 'compact';
  titleSuffix?: string;
}

function AuthModal(props: AuthModalProps) {
  return (
    <BaseModal
      open={props.open}
      onOpenChange={props.onOpenChange}
      title="Sign in"
      titleSuffix={props.titleSuffix}
      size="md"
    >
      <AuthPanel variant={props.variant} />
    </BaseModal>
  );
}

export default AuthModal;
