import { render, waitFor } from '@solidjs/testing-library';
import { createSignal } from 'solid-js';
import type { JSX } from 'solid-js';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import StepMetadata from './StepMetadata';
import type { UploadMediaItem, UploadState } from './types';
import { resetMockToastStore } from '@/test-utils/mockToast';

const createDraftMock = vi.fn();
const updateDraftMock = vi.fn();

vi.mock('@/lib/api/drafts', () => ({
  createDraft: (...args: unknown[]) => createDraftMock(...args),
  updateDraft: (...args: unknown[]) => updateDraftMock(...args),
}));

vi.mock('@/lib/toast/runtime', async () => (await import('@/test-utils/mockToast')).mockToastStore());

vi.mock('@/lib/api', () => ({
  fetchVenueSuggestions: vi.fn().mockResolvedValue([]),
}));

vi.mock('@/components/ui', () => ({
  AutocompleteInput: (props: { value?: string; onValueChange?: (value: string) => void }) => (
    <input
      data-testid="autocomplete"
      value={props.value ?? ''}
      onInput={(event) =>
        props.onValueChange?.((event.target as HTMLInputElement).value)
      }
    />
  ),
  Button: (props: { onClick?: () => void; children?: JSX.Element; disabled?: boolean }) => (
    <button type="button" onClick={props.onClick} disabled={props.disabled}>
      {props.children}
    </button>
  ),
  Input: (props: { value?: string; onInput?: (event: Event) => void }) => (
    <input value={props.value ?? ''} onInput={(event) => props.onInput?.(event)} />
  ),
}));

const buildBaseState = (): UploadState => {
  const file = new File(['image'], 'poster.png', { type: 'image/png' });
  const media: UploadMediaItem[] = [
    {
      id: 'media-1',
      file,
      previewUrl: 'blob:preview',
      storagePath: null,
      mediaType: 'image',
      sortOrder: 0,
      isPrimary: true,
      draftMediaId: null,
    },
  ];

  return {
    media,
    primaryMediaId: 'media-1',
    file,
    croppedBlob: null,
    previewUrl: null,
    urls: [],
    ticketUrl: '',
    locationHint: '',
    venuePlaceId: null,
    extraContext: '',
    uploading: false,
    progress: 0,
    error: null,
    posterId: null,
    draftId: null,
    imageStoragePath: null,
    draftStatus: null,
    draftError: null,
    draftMetadata: null,
  };
};

const renderStepMetadata = (stateOverrides?: Partial<UploadState>) => {
  const initialState = { ...buildBaseState(), ...stateOverrides };
  const onPersistMedia = vi.fn().mockResolvedValue(undefined);
  const onDraftSaved = vi.fn();

  render(() => {
    const [state, setState] = createSignal<UploadState>(initialState);
    const onUpdate = (updates: Partial<UploadState>) => {
      setState((prev) => ({ ...prev, ...updates }));
    };

    return (
      <StepMetadata
        state={state()}
        onUpdate={onUpdate}
        onNext={vi.fn()}
        onBack={vi.fn()}
        onClose={vi.fn()}
        draftId={state().draftId}
        onDraftSaved={onDraftSaved}
        onPersistMedia={onPersistMedia}
      />
    );
  });

  return { onPersistMedia, onDraftSaved };
};

describe('StepMetadata', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    createDraftMock.mockReset();
    updateDraftMock.mockReset();
    resetMockToastStore();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('autosaves once for a new draft and skips repeated saves without changes', async () => {
    createDraftMock.mockResolvedValue({ id: 'draft-1' });
    updateDraftMock.mockResolvedValue({ id: 'draft-1' });

    renderStepMetadata();

    await vi.advanceTimersByTimeAsync(1500);

    await waitFor(() => {
      expect(createDraftMock).toHaveBeenCalledTimes(1);
      expect(updateDraftMock).toHaveBeenCalledTimes(1);
    });

    await vi.advanceTimersByTimeAsync(2000);
    await Promise.resolve();
    expect(updateDraftMock).toHaveBeenCalledTimes(1);
  });

  it('does not autosave unchanged drafts', async () => {
    renderStepMetadata({ draftId: 'draft-1' });

    await vi.advanceTimersByTimeAsync(2000);
    await Promise.resolve();
    expect(createDraftMock).not.toHaveBeenCalled();
    expect(updateDraftMock).not.toHaveBeenCalled();
  });
});
