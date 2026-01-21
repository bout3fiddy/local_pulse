import PanelMessage from '@/components/PanelMessage';
import { Button } from '@/components/ui/button';
import { signInWithGoogle } from '@/stores/adminAuth';

interface LoginPageProps {
  error?: string | null;
}

export default function LoginPage(props: LoginPageProps) {
  return (
    <div className="min-h-screen flex items-center justify-center bg-background px-6 py-12">
      <div className="w-full max-w-md rounded-2xl bg-card p-8 ring-1 ring-black/[0.04] dark:ring-white/[0.06] shadow-lg dark:shadow-none flex flex-col gap-4 text-center">
        <div className="text-[10px] uppercase tracking-[0.18em] text-muted-foreground">
          Local Pulse Admin
        </div>
        <h1 className="text-2xl font-semibold tracking-tight text-foreground">
          Analytics Access
        </h1>
        <p className="text-sm text-muted-foreground">
          Sign in with your allowlisted account to view analytics dashboards.
        </p>
        <Button type="button" onClick={() => void signInWithGoogle()} className="w-full">
          Continue with Google
        </Button>
        <div className="text-xs text-muted-foreground">
          Access is restricted to approved admin emails.
        </div>
        {props.error ? (
          <PanelMessage title="Auth error" message={props.error} tone="warn" />
        ) : null}
      </div>
    </div>
  );
}
