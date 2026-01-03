import { createEffect, createMemo, createResource, createSignal } from 'solid-js';
import { Button } from '@/components/ui';
import { fetchLikeStatus, toggleLike } from '@/lib/api/likes';
import { getAccessToken, useAuth } from '@/stores/auth';
import { submitLikeTelemetry } from '@/lib/telemetry';

interface LikeButtonProps {
  eventId: string;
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
  const { isAuthenticated } = useAuth();
  const [isLiked, setIsLiked] = createSignal(false);
  const [likeCount, setLikeCount] = createSignal(0);
  const [isSaving, setIsSaving] = createSignal(false);

  const likeFetchKey = createMemo(() => {
    const token = getAccessToken();
    return {
      posterId: props.eventId,
      token,
    };
  });

  const [likeState] = createResource(
    likeFetchKey,
    async ({ posterId, token }) => fetchLikeStatus(posterId, token)
  );

  createEffect(() => {
    const state = likeState();
    if (!state) return;
    setIsLiked(state.liked);
    setLikeCount(state.count);
  });

  const handleClick = async () => {
    if (!isAuthenticated() || isSaving()) return;
    const token = getAccessToken();
    if (!token) return;

    const previousLiked = isLiked();
    const previousCount = likeCount();
    const nextLiked = !previousLiked;

    setIsLiked(nextLiked);
    setLikeCount(previousCount + (nextLiked ? 1 : -1));
    setIsSaving(true);

    try {
      const response = await toggleLike(props.eventId, token);
      setIsLiked(response.liked);
      setLikeCount(response.count);
      if (!previousLiked && response.liked) {
        void submitLikeTelemetry(props.eventId);
      }
    } catch {
      setIsLiked(previousLiked);
      setLikeCount(previousCount);
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <Button
      variant="ghost"
      size="sm"
      onClick={handleClick}
      aria-label={isLiked() ? 'Unlike event' : 'Like event'}
      aria-pressed={isLiked()}
      disabled={!isAuthenticated() || isSaving()}
    >
      <HeartIcon filled={isLiked()} />
      <span>LIKE</span>
    </Button>
  );
}

export default LikeButton;
