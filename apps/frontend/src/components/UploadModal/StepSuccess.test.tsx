import { fireEvent, render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import StepSuccess from './StepSuccess';
import type { UploadState } from './types';

vi.mock('@/components/ui', () => ({
  Button: (props: { onClick?: () => void; children?: any }) => (
    <button type="button" onClick={props.onClick}>
      {props.children}
    </button>
  ),
}));

function buildState(overrides: Partial<UploadState> = {}): UploadState {
  return {
    media: [],
    primaryMediaId: null,
    file: null,
    croppedBlob: null,
    previewUrl: null,
    urls: [],
    ticketUrl: '',
    locationHint: '',
    venuePlaceId: null,
    extraContext: '',
    uploading: false,
    progress: 100,
    error: null,
    posterId: null,
    draftId: null,
    imageStoragePath: null,
    draftStatus: null,
    draftError: null,
    draftMetadata: null,
    ...overrides,
  };
}

describe('StepSuccess', () => {
  it('renders static success copy and hides view action without a poster id', () => {
    render(() => (
      <StepSuccess
        state={buildState()}
        onUpdate={vi.fn()}
        onNext={vi.fn()}
        onBack={vi.fn()}
        onClose={vi.fn()}
        onViewPoster={vi.fn()}
      />
    ));

    expect(screen.getByText('Poster Uploaded!')).toBeInTheDocument();
    expect(
      screen.getByText('Your poster is being processed. Event details will be extracted automatically.')
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "Local Pulse is free and treats all events equally — no promoted listings, no pay-for-visibility. Your event gets the same chance as everyone else's."
      )
    ).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Close' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'View Poster' })).not.toBeInTheDocument();
  });

  it('shows and invokes the view poster action when poster id is present', async () => {
    const onClose = vi.fn();
    const onViewPoster = vi.fn();

    render(() => (
      <StepSuccess
        state={buildState({ posterId: 'poster-1' })}
        onUpdate={vi.fn()}
        onNext={vi.fn()}
        onBack={vi.fn()}
        onClose={onClose}
        onViewPoster={onViewPoster}
      />
    ));

    await fireEvent.click(screen.getByRole('button', { name: 'View Poster' }));
    expect(onViewPoster).toHaveBeenCalledTimes(1);

    await fireEvent.click(screen.getByRole('button', { name: 'Close' }));
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
