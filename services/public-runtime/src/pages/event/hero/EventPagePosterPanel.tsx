import { Show, type Accessor, type Resource } from 'solid-js';
import type { EventDetail, PosterMedia } from '@localpulse/api-contracts';
import type { UploadMediaItem } from '@/components/UploadModal/types';
import type { MediaItem } from '@/components/MediaEditModal/useMediaEditState';
import Spinner from '@/design-system/primitives/Spinner';
import PosterMediaGallery from '@/components/PosterMediaGallery';
import MediaThumbnailGallery from '@/components/publish/MediaThumbnailGallery';
import DropZone from '@/components/publish/DropZone';

interface EventPagePosterPanelProps {
  detail: Resource<EventDetail | null>;
  isEditing: Accessor<boolean>;
  title: Accessor<string>;
  posterUrl: Accessor<string>;
  posterMedia: Accessor<PosterMedia[]>;
  editPrimaryMedia: Accessor<MediaItem | null>;
  inlineMediaItems: Accessor<UploadMediaItem[]>;
  onLightboxOpen: (src: string) => void;
  onAddFiles: (files: File[]) => void;
  onSetPrimary: (id: string) => void;
  onRemoveItem: (id: string) => void;
  onReplaceItem: (id: string, file: File) => void;
}

export default function EventPagePosterPanel(props: EventPagePosterPanelProps) {
  return (
    <div
      style={{
        display: 'flex',
        'flex-direction': 'column',
        gap: '16px',
        'flex-shrink': '0',
      }}
    >
      <div class="event-page-poster" style={{ position: 'relative' }}>
        <Show
          when={props.detail()}
          fallback={
            <div class="flex items-center justify-center w-full h-full">
              <Spinner size="md" />
            </div>
          }
        >
          <Show
            when={props.isEditing()}
            fallback={
              <PosterMediaGallery
                media={props.posterMedia()}
                fallbackUrl={props.posterUrl()}
                title={props.title()}
                showNavigation={true}
                surface="detail"
                eagerFirstMedia={true}
                onImageClick={props.onLightboxOpen}
              />
            }
          >
            <Show
              when={props.editPrimaryMedia()}
              fallback={
                <DropZone onAddFiles={props.onAddFiles} hasMedia={false} />
              }
            >
              {(primary) => (
                <Show
                  when={primary().media_type === 'video'}
                  fallback={
                    <img
                      src={primary().src}
                      alt="Event poster"
                      style={{
                        width: '100%',
                        height: '100%',
                        'object-fit': 'cover',
                      }}
                    />
                  }
                >
                  <video
                    src={primary().src}
                    style={{
                      width: '100%',
                      height: '100%',
                      'object-fit': 'cover',
                    }}
                    muted
                    autoplay
                    loop
                    playsinline
                  />
                </Show>
              )}
            </Show>
          </Show>
        </Show>
      </div>
      <Show when={props.isEditing() && props.inlineMediaItems().length > 0}>
        <MediaThumbnailGallery
          media={props.inlineMediaItems()}
          onSetPrimary={props.onSetPrimary}
          onRemove={props.onRemoveItem}
          onAddFiles={props.onAddFiles}
          onReplace={props.onReplaceItem}
        />
      </Show>
    </div>
  );
}
