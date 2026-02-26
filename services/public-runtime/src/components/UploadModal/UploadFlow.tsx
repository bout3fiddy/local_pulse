import { Switch, Match, Show } from 'solid-js';
import type { FlowStep, UploadState } from './types';
import StepUpload from './StepUpload';
import StepCrop from './StepCrop';
import StepMetadata from './StepMetadata';
import StepProgress from './StepProgress';
import StepSuccess from './StepSuccess';

interface UploadFlowProps {
  step: FlowStep | 'upload';
  state: UploadState;
  onUpdate: (updates: Partial<UploadState>) => void;
  onNext: () => void;
  onBack: () => void;
  onClose: () => void;
  onCancelUpload: () => void;
  onAddMedia: (files: File[]) => void;
  onSetPrimaryMedia: (mediaId: string) => void;
  onRemoveMedia: (mediaId: string) => void;
  onMoveMedia: (mediaId: string, direction: 'backward' | 'forward') => void;
  onPersistDraftMedia: (draftId: string) => Promise<void>;
  onSkipCrop: () => void;
  onChangeImage: () => void;
  onEditImage: () => void;
  onDraftSaved: () => void;
  onDraftRemoved: (draftId: string) => void;
  onViewPoster: () => void;
  onProcess: () => void;
  draftId: string | null;
  onRetryDraft: () => void;
}

const STEP_TITLES: Record<FlowStep | 'upload', string> = {
  upload: 'Select Image',
  crop: '',
  metadata: '',
  progress: 'Uploading...',
  success: 'Success!',
};

function UploadFlow(props: UploadFlowProps) {
  const stepProps = () => ({
    state: props.state,
    onUpdate: props.onUpdate,
    onNext: props.onNext,
    onBack: props.onBack,
    onClose: props.onClose,
  });

  return (
    <div class="flex flex-col h-full min-w-0">
      <Show when={STEP_TITLES[props.step]}>
        <div class="px-6 py-4 border-b border-border bg-bg-secondary/50">
          <h3 class="font-mono text-sm font-bold uppercase tracking-wider text-accent-blue">
            {STEP_TITLES[props.step]}
          </h3>
        </div>
      </Show>

      <div class="flex-1 overflow-hidden min-w-0">
        <Switch>
          <Match when={props.step === 'upload'}>
            <StepUpload
              {...stepProps()}
              onAddMedia={props.onAddMedia}
              onSetPrimaryMedia={props.onSetPrimaryMedia}
              onRemoveMedia={props.onRemoveMedia}
              onMoveMedia={props.onMoveMedia}
              onCancel={props.onCancelUpload}
            />
          </Match>
          <Match when={props.step === 'crop'}>
            <StepCrop
              {...stepProps()}
              onSkip={props.onSkipCrop}
              onChangeImage={props.onChangeImage}
            />
          </Match>
          <Match when={props.step === 'metadata'}>
            <StepMetadata
              {...stepProps()}
              draftId={props.draftId}
              onDraftSaved={props.onDraftSaved}
              onChangeImage={props.onChangeImage}
              onEditImage={props.onEditImage}
              onProcess={props.onProcess}
              onRetry={props.onRetryDraft}
              onPersistMedia={props.onPersistDraftMedia}
            />
          </Match>
          <Match when={props.step === 'progress'}>
            <StepProgress
              {...stepProps()}
              draftId={props.draftId}
              onDraftRemoved={props.onDraftRemoved}
            />
          </Match>
          <Match when={props.step === 'success'}>
            <StepSuccess {...stepProps()} onViewPoster={props.onViewPoster} />
          </Match>
        </Switch>
      </div>
    </div>
  );
}

export default UploadFlow;
