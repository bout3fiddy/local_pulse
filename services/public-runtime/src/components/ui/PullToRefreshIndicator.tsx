import type { PtrPhase } from '@/hooks/createPullToRefresh';

interface PullToRefreshIndicatorProps {
  phase: PtrPhase;
  progress: number;
  pullDistance: number;
}

function ArrowIcon(props: { rotation: number; scale: number }) {
  return (
    <svg
      class="ptr-indicator-icon"
      style={{ transform: `rotate(${props.rotation}deg) scale(${props.scale})` }}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="2.5"
      stroke-linecap="round"
      stroke-linejoin="round"
    >
      <path d="M12 5v14" />
      <path d="m19 12-7 7-7-7" />
    </svg>
  );
}

export default function PullToRefreshIndicator(props: PullToRefreshIndicatorProps) {
  const isVisible = () =>
    props.phase === 'pulling' ||
    props.phase === 'threshold-met';

  const isThresholdMet = () => props.phase === 'threshold-met';

  const rotation = () => props.progress * 180;
  const scale = () => (isThresholdMet() ? 1.1 : 1);

  return (
    <div
      class="ptr-indicator"
      data-visible={isVisible()}
      style={{ opacity: isVisible() ? props.progress : 0 }}
    >
      <ArrowIcon rotation={rotation()} scale={scale()} />
    </div>
  );
}
