import PanelMessage from '@/components/PanelMessage';
import { signInWithGoogle } from '@/stores/adminAuth';

interface LoginPageProps {
  error?: string | null;
}

export default function LoginPage(props: LoginPageProps) {
  return (
    <div class="login-shell">
      <div class="login-card">
        <div class="login-kicker">Local Pulse Admin</div>
        <h1 class="login-title">Analytics Access</h1>
        <p class="login-subtitle">
          Sign in with your allowlisted account to view analytics dashboards.
        </p>
        <button class="admin-button admin-button--primary" type="button" onClick={() => void signInWithGoogle()}>
          Continue with Google
        </button>
        <div class="login-note">
          Access is restricted to approved admin emails.
        </div>
        {props.error && (
          <PanelMessage
            title="Auth error"
            message={props.error}
            tone="warn"
          />
        )}
      </div>
    </div>
  );
}
