import { Show, type Accessor } from 'solid-js';

interface AvatarPickerProps {
  avatarUrl: Accessor<string | null>;
  onOpenFilePicker: () => void;
  onRemoveAvatar: () => void;
}

function AvatarPicker(props: AvatarPickerProps) {
  return (
    <button
      type="button"
      class="onboarding-avatar-clickable"
      onClick={props.onOpenFilePicker}
      aria-label={props.avatarUrl() ? 'Change avatar' : 'Upload avatar'}
    >
      <div class="onboarding-avatar-preview">
        <Show
          when={props.avatarUrl()}
          fallback={
            <span class="onboarding-avatar-placeholder">
              <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                <path d="M12 12c2.21 0 4-1.79 4-4s-1.79-4-4-4-4 1.79-4 4 1.79 4 4 4zm0 2c-2.67 0-8 1.34-8 4v2h16v-2c0-2.66-5.33-4-8-4z" />
              </svg>
              <span class="onboarding-avatar-hint">Upload</span>
            </span>
          }
        >
          <img
            src={props.avatarUrl()!}
            alt="Avatar preview"
            class="onboarding-avatar-image"
            loading="lazy"
            decoding="async"
          />
          <div class="onboarding-avatar-overlay" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="currentColor">
              <path d="M12 15.2a3.2 3.2 0 1 0 0-6.4 3.2 3.2 0 0 0 0 6.4z" />
              <path d="M9 2L7.17 4H4c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V6c0-1.1-.9-2-2-2h-3.17L15 2H9zm3 15c-2.76 0-5-2.24-5-5s2.24-5 5-5 5 2.24 5 5-2.24 5-5 5z" />
            </svg>
          </div>
        </Show>
      </div>
      <Show when={props.avatarUrl()}>
        <span
          class="onboarding-avatar-remove"
          onClick={(event) => {
            event.preventDefault();
            event.stopPropagation();
            props.onRemoveAvatar();
          }}
          role="button"
          tabIndex={0}
          aria-label="Remove avatar"
          onKeyDown={(event) => {
            if (event.key === 'Enter' || event.key === ' ') {
              event.preventDefault();
              event.stopPropagation();
              props.onRemoveAvatar();
            }
          }}
        >
          ×
        </span>
      </Show>
    </button>
  );
}

export default AvatarPicker;
