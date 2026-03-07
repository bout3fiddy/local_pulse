import { createRoot, createSignal } from 'solid-js';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useLandingPosterEventBridge } from './useLandingPosterEventBridge';

type EventCallback = () => void;
type PosterEventCallback = (payload: { posterId: string }) => void;

let onPosterPublishedCallback: EventCallback | null = null;
let onPosterDeletedCallback: EventCallback | null = null;
let onPosterLikedCallback: PosterEventCallback | null = null;
let onPosterUnlikedCallback: PosterEventCallback | null = null;

vi.mock('@/utils/posterEvents', () => ({
  onPosterPublished: (cb: EventCallback) => {
    onPosterPublishedCallback = cb;
    return () => {
      onPosterPublishedCallback = null;
    };
  },
  onPosterDeleted: (cb: EventCallback) => {
    onPosterDeletedCallback = cb;
    return () => {
      onPosterDeletedCallback = null;
    };
  },
  onPosterLiked: (cb: PosterEventCallback) => {
    onPosterLikedCallback = cb;
    return () => {
      onPosterLikedCallback = null;
    };
  },
  onPosterUnliked: (cb: PosterEventCallback) => {
    onPosterUnlikedCallback = cb;
    return () => {
      onPosterUnlikedCallback = null;
    };
  },
}));

const flushMicrotasks = async () => {
  await Promise.resolve();
  await Promise.resolve();
};

describe('useLandingPosterEventBridge', () => {
  beforeEach(() => {
    onPosterPublishedCallback = null;
    onPosterDeletedCallback = null;
    onPosterLikedCallback = null;
    onPosterUnlikedCallback = null;
  });

  it('calls refetch when a poster is published and upload modal is closed', async () => {
    const refetchMock = vi.fn();
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      const [showUploadModal] = createSignal(false);

      useLandingPosterEventBridge({
        showUploadModal,
        refetch: refetchMock,
        onPosterLike: vi.fn(),
        onPosterUnlike: vi.fn(),
      });
    });

    await flushMicrotasks();

    onPosterPublishedCallback?.();

    expect(refetchMock).toHaveBeenCalledTimes(1);
    dispose();
  });

  it('defers refetch while upload modal is open', async () => {
    const refetchMock = vi.fn();
    let dispose: () => void = () => {};

    let setShowUploadModal!: (v: boolean) => void;

    createRoot((cleanup) => {
      dispose = cleanup;
      const [showUploadModal, setModal] = createSignal(true);
      setShowUploadModal = setModal;

      useLandingPosterEventBridge({
        showUploadModal,
        refetch: refetchMock,
        onPosterLike: vi.fn(),
        onPosterUnlike: vi.fn(),
      });
    });

    await flushMicrotasks();

    onPosterPublishedCallback?.();
    expect(refetchMock).not.toHaveBeenCalled();

    // Close the upload modal; pending refetch should fire
    setShowUploadModal(false);
    await flushMicrotasks();

    expect(refetchMock).toHaveBeenCalledTimes(1);
    dispose();
  });

  it('calls refetch when a poster is deleted', async () => {
    const refetchMock = vi.fn();
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      const [showUploadModal] = createSignal(false);

      useLandingPosterEventBridge({
        showUploadModal,
        refetch: refetchMock,
        onPosterLike: vi.fn(),
        onPosterUnlike: vi.fn(),
      });
    });

    await flushMicrotasks();

    onPosterDeletedCallback?.();

    expect(refetchMock).toHaveBeenCalledTimes(1);
    dispose();
  });

  it('forwards poster like events to onPosterLike', async () => {
    const onPosterLikeMock = vi.fn();
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      const [showUploadModal] = createSignal(false);

      useLandingPosterEventBridge({
        showUploadModal,
        refetch: vi.fn(),
        onPosterLike: onPosterLikeMock,
        onPosterUnlike: vi.fn(),
      });
    });

    await flushMicrotasks();

    onPosterLikedCallback?.({ posterId: 'poster-1' });

    expect(onPosterLikeMock).toHaveBeenCalledWith('poster-1');
    dispose();
  });

  it('forwards poster unlike events to onPosterUnlike', async () => {
    const onPosterUnlikeMock = vi.fn();
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      const [showUploadModal] = createSignal(false);

      useLandingPosterEventBridge({
        showUploadModal,
        refetch: vi.fn(),
        onPosterLike: vi.fn(),
        onPosterUnlike: onPosterUnlikeMock,
      });
    });

    await flushMicrotasks();

    onPosterUnlikedCallback?.({ posterId: 'poster-2' });

    expect(onPosterUnlikeMock).toHaveBeenCalledWith('poster-2');
    dispose();
  });

  it('cleans up event listeners on dispose', async () => {
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      const [showUploadModal] = createSignal(false);

      useLandingPosterEventBridge({
        showUploadModal,
        refetch: vi.fn(),
        onPosterLike: vi.fn(),
        onPosterUnlike: vi.fn(),
      });
    });

    await flushMicrotasks();

    expect(onPosterPublishedCallback).not.toBeNull();
    expect(onPosterDeletedCallback).not.toBeNull();
    expect(onPosterLikedCallback).not.toBeNull();
    expect(onPosterUnlikedCallback).not.toBeNull();

    dispose();

    expect(onPosterPublishedCallback).toBeNull();
    expect(onPosterDeletedCallback).toBeNull();
    expect(onPosterLikedCallback).toBeNull();
    expect(onPosterUnlikedCallback).toBeNull();
  });
});
