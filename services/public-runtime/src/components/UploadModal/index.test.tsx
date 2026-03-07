import { render, screen, fireEvent, waitFor } from '@solidjs/testing-library';
import { beforeEach, afterEach, describe, expect, it, vi } from 'vitest';
import UploadModal from './index';
import { resetMockToastStore } from '@/test-utils/mockToast';

vi.mock('@kobalte/core/dialog', () => {
  const Dialog = (props: { children: import('solid-js').JSX.Element }) => <div>{props.children}</div>;
  const Portal = (props: { children: import('solid-js').JSX.Element }) => <>{props.children}</>;
  const Overlay = (props: { children: import('solid-js').JSX.Element }) => <div>{props.children}</div>;
  const Content = (props: { children: import('solid-js').JSX.Element }) => <div>{props.children}</div>;

  (Dialog as typeof Dialog & { Portal: typeof Portal; Overlay: typeof Overlay; Content: typeof Content }).Portal = Portal;
  (Dialog as typeof Dialog & { Portal: typeof Portal; Overlay: typeof Overlay; Content: typeof Content }).Overlay = Overlay;
  (Dialog as typeof Dialog & { Portal: typeof Portal; Overlay: typeof Overlay; Content: typeof Content }).Content = Content;

  return { Dialog };
});

vi.mock('@/components/EventExpansion', () => ({
  default: () => <div data-testid="event-expansion" />,
}));

vi.mock('./DraftsSidebar', () => ({
  default: () => <div data-testid="drafts-sidebar" />,
}));

vi.mock('./UploadModalHeader', () => ({
  default: (props: { onClose: () => void }) => (
    <button type="button" onClick={props.onClose}>
      Close
    </button>
  ),
}));

vi.mock('./UploadModalAuthFallback', () => ({
  default: (props: { onClose: () => void }) => (
    <button type="button" onClick={props.onClose}>
      Login required
    </button>
  ),
}));

vi.mock('./UploadModalEmptyState', () => ({
  default: (props: { onNewUpload: () => void }) => (
    <button type="button" onClick={props.onNewUpload}>
      New Upload
    </button>
  ),
}));

vi.mock('./UploadFlow', () => ({
  default: (props: { step: string; state: { error: string | null } }) => (
    <div data-testid="upload-flow" data-step={props.step} data-error={props.state.error ?? ''}>
      {props.step}
    </div>
  ),
}));

vi.mock('@/stores/auth', () => ({
  useAuth: () => ({
    isAuthenticated: () => true,
    user: () => ({ id: 'user-1', email: 'test@example.com' }),
  }),
  getAccessToken: () => 'token-123',
}));

vi.mock('@/hooks/useMobile', () => ({
  useMobile: () => () => false,
}));

vi.mock('@/lib/api/drafts', () => ({
  fetchDrafts: () => Promise.resolve([]),
  deleteDraft: () => Promise.resolve(),
  getDraftImageUrl: () => Promise.resolve(''),
}));

vi.mock('@/lib/api/events', () => ({
  fetchUserPosters: () => Promise.resolve([]),
  deleteUserPoster: () => Promise.resolve(),
}));

vi.mock('@/lib/cache/optimisticActions', () => ({
  getDeletedPosterIds: () => [],
  clearPosterDeleted: vi.fn(),
  markPosterDeleted: vi.fn(),
}));

vi.mock('@/lib/toast/runtime', async () => (await import('@/test-utils/mockToast')).mockToastStore());

describe('UploadModal', () => {
  const originalCreateObjectURL = URL.createObjectURL;
  const originalRevokeObjectURL = URL.revokeObjectURL;

  beforeEach(() => {
    URL.createObjectURL = vi.fn(() => 'blob:preview');
    URL.revokeObjectURL = vi.fn();
    resetMockToastStore();
  });

  afterEach(() => {
    URL.createObjectURL = originalCreateObjectURL;
    URL.revokeObjectURL = originalRevokeObjectURL;
  });

  it('stays on upload step until advancing', async () => {
    render(() => <UploadModal open={true} onOpenChange={vi.fn()} />);

    fireEvent.click(screen.getByText('New Upload'));

    await waitFor(() => {
      expect(screen.getByTestId('upload-flow')).toBeInTheDocument();
    });

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    expect(fileInput).toBeTruthy();
    const file = new File(['image'], 'poster.png', { type: 'image/png' });

    fireEvent.change(fileInput, { target: { files: [file] } });

    await waitFor(() => {
      expect(screen.getByTestId('upload-flow')).toHaveAttribute('data-step', 'upload');
    });
  });

  it('renders error on failed upload', async () => {
    render(() => <UploadModal open={true} onOpenChange={vi.fn()} />);

    fireEvent.click(screen.getByText('New Upload'));

    await waitFor(() => {
      expect(screen.getByTestId('upload-flow')).toBeInTheDocument();
    });

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    expect(fileInput).toBeTruthy();
    const file = new File(['text'], 'notes.txt', { type: 'text/plain' });

    fireEvent.change(fileInput, { target: { files: [file] } });

    await waitFor(() => {
      const flow = screen.getByTestId('upload-flow');
      expect(flow).toHaveAttribute('data-step', 'upload');
      expect(flow.getAttribute('data-error')).toContain('Invalid file type');
    });
  });
});
