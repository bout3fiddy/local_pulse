export type UploadStep = 'upload' | 'crop' | 'metadata' | 'progress' | 'success';

export type FlowStep = 'crop' | 'metadata' | 'progress' | 'success';

export type ViewMode = 'empty' | 'new' | 'draft';

export type UploadMediaType = 'image' | 'video';

export interface CropData {
  x: number;
  y: number;
  width: number;
  height: number;
  naturalWidth: number;
  naturalHeight: number;
}

export interface UploadMediaItem {
  id: string;
  file: File | null;
  previewUrl: string | null;
  storagePath: string | null;
  mediaType: UploadMediaType;
  sortOrder: number;
  isPrimary: boolean;
  draftMediaId: string | null;
  cropData?: CropData | null;
}

export interface UploadModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onRequestReviewDraft?: (draftId: string) => void;
  initialDraftId?: string | null;
}

export interface UploadState {
  media: UploadMediaItem[];
  primaryMediaId: string | null;
  file: File | null;
  croppedBlob: Blob | null;
  previewUrl: string | null;
  urls: string[];
  ticketUrl: string;
  locationHint: string;
  venuePlaceId: string | null;
  extraContext: string;
  uploading: boolean;
  progress: number;
  error: string | null;
  posterId: string | null;
  draftId: string | null;
  imageStoragePath: string | null;
  draftStatus: 'uploading' | 'processing' | 'ready' | 'failed' | null;
  draftError: string | null;
  draftMetadata: Record<string, unknown> | null;
}

export interface StepProps {
  state: UploadState;
  onUpdate: (updates: Partial<UploadState>) => void;
  onNext: () => void;
  onBack: () => void;
  onClose: () => void;
}

export interface FlowStepProps extends StepProps {
  onChangeImage: () => void;
  onEditImage: () => void;
}
