import { batch, createEffect, createMemo, createSignal, onCleanup } from 'solid-js';
import { Button } from '@/components/ui';
import { fetchLikeStatus, toggleLike } from '@/lib/api/likes';
import { showError } from '@/lib/toast/runtime';
import { getAccessToken, useAuth } from '@/stores/auth';
import { setLikeIntent, clearLikeIntent } from '@/utils/authIntent';
import { dispatchPosterLiked, dispatchPosterUnliked } from '@/utils/posterEvents';
import AuthModal from '@/components/AuthModal';
import { ensureLikeState, getLikeState, setLikeState } from '@/stores/likes';

interface LikeButtonProps {
  posterId: string;
  variant?: 'default' | 'icon-only';
  enableAutoFetch?: boolean;
  class?: string;
}

function HeartIcon(props: { filled?: boolean; class?: string }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      fill={props.filled ? 'var(--color-accent-red)' : 'none'}
      viewBox="0 0 24 24"
      stroke-width={1.5}
      stroke={props.filled ? 'var(--color-accent-red)' : 'currentColor'}
      class={`size-5 ${props.class ?? ''}`.trim()}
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
  const [isSaving, setIsSaving] = createSignal(false);
  const [showAuthModal, setShowAuthModal] = createSignal(false);
  const [lastFetchToken, setLastFetchToken] = createSignal<string | null | undefined>(undefined);
  const [isAnimating, setIsAnimating] = createSignal(false);
  let animationTimeout: ReturnType<typeof setTimeout> | null = null;

  const storedLikeState = createMemo(() => getLikeState(props.posterId));
  const isLiked = createMemo(() => storedLikeState()?.liked ?? false);
  const likeCount = createMemo(() => storedLikeState()?.count ?? 0);

  createEffect(() => {
    if (props.enableAutoFetch === false) return;
    const token = getAccessToken();
    const force = token !== lastFetchToken();
    if (!force && storedLikeState()) return;
    setLastFetchToken(token ?? null);
    void ensureLikeState(props.posterId, token, { force });
  });

  const performLike = async () => {
    const token = getAccessToken();
    if (!token || isSaving()) return;

    const previousLiked = isLiked();
    const previousCount = likeCount();
    const nextLiked = !previousLiked;
    const optimisticCount = previousCount + (nextLiked ? 1 : -1);

    batch(() => {
      setLikeState(props.posterId, { liked: nextLiked, count: optimisticCount });
      setIsSaving(true);
      if (nextLiked) {
        setIsAnimating(true);
      }
    });

    if (nextLiked) {
      if (animationTimeout) {
        clearTimeout(animationTimeout);
      }
      animationTimeout = setTimeout(() => {
        setIsAnimating(false);
        animationTimeout = null;
      }, 260);
    } else {
      setIsAnimating(false);
    }

    try {
      const response = await toggleLike(props.posterId, token);
      setLikeState(props.posterId, response);
      if (!previousLiked && response.liked) {
        dispatchPosterLiked(props.posterId);
      } else if (previousLiked && !response.liked) {
        dispatchPosterUnliked(props.posterId);
      }
    } catch {
      // Reconcile with server rather than reverting to a stale client
      // value — another client may have liked/unliked between our
      // optimistic write and the failure.
      try {
        const reconciled = await fetchLikeStatus(props.posterId, token);
        setLikeState(props.posterId, reconciled);
      } catch {
        setLikeState(props.posterId, { liked: previousLiked, count: previousCount });
      }
      showError('Could not save your like. Please try again.');
    } finally {
      setIsSaving(false);
    }
  };

  const handleClick = async () => {
    if (isSaving()) return;

    if (!isAuthenticated()) {
      setLikeIntent(props.posterId);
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
  const iconClass = () => (isIconOnly() ? 'size-[1.375rem]' : undefined);
  const buttonLabel = () => (isLiked() ? 'Unlike event' : 'Like event');
  const heartClass = () =>
    [
      'like-button-heart',
      iconClass(),
      isAnimating() ? 'like-button-heart--pop' : '',
    ]
      .filter(Boolean)
      .join(' ');

  onCleanup(() => {
    if (animationTimeout) {
      clearTimeout(animationTimeout);
      animationTimeout = null;
    }
  });

  return (
    <>
      {isIconOnly() ? (
        <Button
          variant="icon"
          size="icon"
          class="rounded-full"
          onClick={handleClick}
          aria-label={buttonLabel()}
          aria-pressed={isLiked()}
          disabled={isSaving()}
        >
          <HeartIcon filled={isLiked()} class={heartClass()} />
        </Button>
      ) : (
        <button
          type="button"
          class={props.class}
          onClick={handleClick}
          aria-label={buttonLabel()}
          aria-pressed={isLiked()}
          disabled={isSaving()}
        >
          <HeartIcon filled={isLiked()} class={heartClass()} />
          <span>Like</span>
        </button>
      )}

      <AuthModal
        open={showAuthModal()}
        onOpenChange={handleAuthModalChange}
      />
    </>
  );
}

export default LikeButton;
