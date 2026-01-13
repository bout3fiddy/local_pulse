import { BaseModal } from '@/components/ui';
import AuthPanel from '@/components/AuthPanel';

interface AuthModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  variant?: 'full' | 'compact';
  title?: string;
  titleSuffix?: string;
  description?: string;
}

function AuthModal(props: AuthModalProps) {
  return (
    <BaseModal
      open={props.open}
      onOpenChange={props.onOpenChange}
      title={props.title ?? 'Sign in'}
      titleSuffix={props.titleSuffix}
      description={props.description}
      size="md"
      mobileSheet
    >
      <AuthPanel variant={props.variant} />
    </BaseModal>
  );
}

export default AuthModal;
