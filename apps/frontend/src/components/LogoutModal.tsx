import { createSignal } from 'solid-js';
import { signOut, useAuth } from '@stores/auth';
import { BaseModal, Button } from '@/components/ui';

interface LogoutModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

function LogoutModal(props: LogoutModalProps) {
  const { loading, profile } = useAuth();
  const [signingOut, setSigningOut] = createSignal(false);

  const handleSignOut = async () => {
    setSigningOut(true);
    await signOut();
    props.onOpenChange(false);
    setSigningOut(false);
  };

  const description = profile()?.display_name || profile()?.email 
    ? `You are signed in as ${profile()?.display_name || profile()?.email}. Are you sure you want to sign out?`
    : 'Are you sure you want to sign out?';

  return (
    <BaseModal
      open={props.open}
      onOpenChange={props.onOpenChange}
      title="Sign Out"
      description={description}
      footer={
        <div class="flex gap-3">
          <Button variant="ghost" onClick={() => props.onOpenChange(false)} class="flex-1">
            Cancel
          </Button>
          <Button 
            variant="danger" 
            onClick={handleSignOut} 
            disabled={loading() || signingOut()}
            loading={signingOut()}
            class="flex-1"
          >
            {signingOut() ? 'Signing out...' : 'Sign Out'}
          </Button>
        </div>
      }
    >
      <></>
    </BaseModal>
  );
}

export default LogoutModal;
