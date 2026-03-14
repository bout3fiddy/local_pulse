import { render, screen, fireEvent, waitFor } from '@solidjs/testing-library';
import { createSignal } from 'solid-js';
import { describe, expect, it, vi } from 'vitest';
import PulseEditor from './PulseEditor';

const savePulseScriptMock = vi.fn().mockResolvedValue({ status: 'success', poster_id: '1' });

vi.mock('@/lib/api', () => ({
  savePulseScript: (...args: unknown[]) => savePulseScriptMock(...args),
}));

vi.mock('@/stores/auth', () => ({
  getAccessToken: () => 'token-123',
  isAuthBypassed: () => false,
}));

describe('PulseEditor', () => {
  it('shows Publish for unpublished posters then switches to Save', async () => {
    render(() => (
      <PulseEditor
        posterId="poster-1"
        initialContent="Content"
        isPublished={false}
        onClose={() => undefined}
      />
    ));

    const actionButton = screen.getByRole('button', { name: /publish/i });
    expect(actionButton).toBeInTheDocument();

    fireEvent.click(actionButton);

    await waitFor(() => expect(savePulseScriptMock).toHaveBeenCalled());
    expect(screen.getByRole('button', { name: /save/i })).toBeInTheDocument();
  });

  it('calls onPublishSuccess only when publishing for the first time', async () => {
    const onPublishSuccess = vi.fn();
    const [isPublished, setIsPublished] = createSignal(false);

    render(() => (
      <PulseEditor
        posterId="poster-1"
        initialContent="Content"
        isPublished={isPublished()}
        onPublishSuccess={onPublishSuccess}
        onClose={() => undefined}
      />
    ));

    const publishButton = screen.getByRole('button', { name: /publish/i });
    fireEvent.click(publishButton);

    await waitFor(() => expect(savePulseScriptMock).toHaveBeenCalled());
    expect(onPublishSuccess).toHaveBeenCalledWith('poster-1');

    onPublishSuccess.mockClear();
    savePulseScriptMock.mockClear();

    setIsPublished(true);

    const saveButton = screen.getByRole('button', { name: /save/i });
    fireEvent.click(saveButton);

    await waitFor(() => expect(savePulseScriptMock).toHaveBeenCalled());
    expect(onPublishSuccess).not.toHaveBeenCalled();
  });

  it('blocks closing while save is in flight', async () => {
    let resolveSave: ((value: { status: string; poster_id: string }) => void) | undefined;
    savePulseScriptMock.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          resolveSave = resolve;
        })
    );
    const onClose = vi.fn();

    const { container } = render(() => (
      <PulseEditor
        posterId="poster-1"
        initialContent="Content"
        isPublished={false}
        onClose={onClose}
      />
    ));

    const publishButton = screen.getByRole('button', { name: /publish/i });
    fireEvent.click(publishButton);

    const closeButton = screen.getByLabelText('Close') as HTMLButtonElement;
    expect(closeButton).toBeDisabled();
    fireEvent.click(closeButton);
    fireEvent.keyDown(container.firstChild as HTMLElement, { key: 'Escape' });
    expect(onClose).not.toHaveBeenCalled();

    resolveSave?.({ status: 'success', poster_id: 'poster-1' });
    await waitFor(() => expect(savePulseScriptMock).toHaveBeenCalled());

    expect(closeButton).not.toBeDisabled();
    fireEvent.click(closeButton);
    expect(onClose).toHaveBeenCalled();
  });
});
