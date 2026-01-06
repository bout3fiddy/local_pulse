import { createEffect, createMemo, createResource, createSignal } from 'solid-js';
import { Button } from '@/components/ui';
import { fetchLikeStatus, toggleLike } from '@/lib/api/likes';
import { getAccessToken, useAuth } from '@/stores/auth';
import { submitLikeTelemetry } from '@/lib/telemetry';
import { setLikeIntent, consumeLikeIntent, clearLikeIntent } from '@/utils/authIntent';
import { dispatchPosterLiked, dispatchPosterUnliked } from '@/utils/posterEvents';
import AuthModal from '@/components/AuthModal';
import { getLikeState, setLikeState } from '@/stores/likes';

interface LikeButtonProps {
  eventId: string;
  variant?: 'default' | 'icon-only';
  enableAutoFetch?: boolean;
}

function HeartIcon(props: { filled?: boolean }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      fill={props.filled ? 'var(--color-accent-red)' : 'none'}
      viewBox="0 0 24 24"
      stroke-width={1.5}
      stroke={props.filled ? 'var(--color-accent-red)' : 'currentColor'}
      class="size-5"
    >
      <path
        stroke-linecap="round"
        stroke-linejoin="round"
        d="M21 8.25c0-2.485-2.099-4.5-4.688-4.5-1.935 0-3.597 1.126-4.312 2.733-.715-1.607-2.377-2.733-4.313-2.733C5.1 3.75 3 5.765 3 8.25c0 7.22 9 12 9 12s9-4.78 9-12Z"
      />
    </svg>
  );
}

function LikeButton(props: LikeButtonProps) {
  const { isAuthenticated, user } = useAuth();
  const [isLiked, setIsLiked] = createSignal(false);
  const [likeCount, setLikeCount] = createSignal(0);
  const [isSaving, setIsSaving] = createSignal(false);
  const [showAuthModal, setShowAuthModal] = createSignal(false);

  const storedLikeState = createMemo(() => getLikeState(props.eventId));

  const likeFetchKey = createMemo(() => {
    if (props.enableAutoFetch === false) return null;
    if (storedLikeState()) return null;
    const token = getAccessToken();
    return {
      posterId: props.eventId,
      token,
    };
  });

  const [likeState] = createResource(
    likeFetchKey,
    async (params) => {
      if (!params) return null;
      return await fetchLikeStatus(params.posterId, params.token);
    }
  );

  createEffect(() => {
    const state = storedLikeState();
    if (!state) return;
    setIsLiked(state.liked);
    setLikeCount(state.count);
  });

  createEffect(() => {
    const state = likeState();
    if (!state) return;
    setIsLiked(state.liked);
    setLikeCount(state.count);
    setLikeState(props.eventId, state);
  });

  const performLike = async () => {
    const token = getAccessToken();
    if (!token || isSaving()) return;

    const previousLiked = isLiked();
    const previousCount = likeCount();
    const nextLiked = !previousLiked;
    const optimisticCount = previousCount + (nextLiked ? 1 : -1);

    setIsLiked(nextLiked);
    setLikeCount(optimisticCount);
    setLikeState(props.eventId, { liked: nextLiked, count: optimisticCount });
    setIsSaving(true);

    try {
      const response = await toggleLike(props.eventId, token);
      setIsLiked(response.liked);
      setLikeCount(response.count);
      setLikeState(props.eventId, response);
      if (!previousLiked && response.liked) {
        void submitLikeTelemetry(props.eventId);
        dispatchPosterLiked(props.eventId);
      } else if (previousLiked && !response.liked) {
        dispatchPosterUnliked(props.eventId);
      }
    } catch {
      setIsLiked(previousLiked);
      setLikeCount(previousCount);
      setLikeState(props.eventId, { liked: previousLiked, count: previousCount });
    } finally {
      setIsSaving(false);
    }
  };

  // Check for pending like intent after auth completes
  createEffect(() => {
    if (!user()) return;
    const pendingEventId = consumeLikeIntent();
    if (pendingEventId === props.eventId && !isLiked()) {
      void performLike();
    }
  });

  const handleClick = async () => {
    if (isSaving()) return;

    if (!isAuthenticated()) {
      setLikeIntent(props.eventId);
      setShowAuthModal(true);
      return;
    }

    await performLike();
  };

  const handleAuthModalChange = (open: boolean) => {
    setShowAuthModal(open);
    if (!open && !isAuthenticated()) {
      clearLikeIntent();
    }
  };

  const isIconOnly = () => props.variant === 'icon-only';

  return (
    <>
      <Button
        variant="ghost"
        size="sm"
        onClick={handleClick}
        aria-label={isLiked() ? 'Unlike event' : 'Like event'}
        aria-pressed={isLiked()}
        disabled={isSaving()}
        class={isIconOnly() ? 'like-button-icon-only' : undefined}
      >
        <HeartIcon filled={isLiked()} />
        {!isIconOnly() && <span>LIKE</span>}
      </Button>

      <AuthModal
        open={showAuthModal()}
        onOpenChange={handleAuthModalChange}
        variant="full"
      />
    </>
  );
}

export default LikeButton;
