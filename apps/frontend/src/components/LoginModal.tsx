import { BaseModal } from '@/components/ui';
import AuthPanel from '@/components/AuthPanel';

interface LoginModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

function LoginModal(props: LoginModalProps) {
  return (
    <BaseModal
      open={props.open}
      onOpenChange={props.onOpenChange}
      title="Sign In"
      description="Sign in to save your favorite events and upload posters."
    >
      <AuthPanel variant="compact" />
    </BaseModal>
  );
}

export default LoginModal;
