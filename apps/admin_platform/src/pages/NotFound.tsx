import { A } from '@solidjs/router';

export default function NotFoundPage() {
  return (
    <div class="panel-card">
      <div class="panel-header">
        <h3 class="panel-title">Page not found</h3>
      </div>
      <p class="text-fg-tertiary text-sm mb-4">The analytics view you requested does not exist.</p>
      <A href="/" class="admin-button admin-button--primary">
        Back to overview
      </A>
    </div>
  );
}
