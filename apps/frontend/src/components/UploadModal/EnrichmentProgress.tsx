import { createSignal, createEffect, onCleanup } from 'solid-js';

const MESSAGES = [
  'parsing posters',
  'scanning snapshots',
  'mining metadata',
  'decoding details',
  'extracting events',
  'stalking spotify',
  'gathering google',
  'validating venues',
  'analyzing artists',
  'collecting context',
  'buffing bytes',
  'crunching calendars',
  'fetching facts',
  'wrangling widgets',
  'tickling timestamps',
];

const MESSAGE_DURATION_MS = 2000;
const DOT_ANIMATION_MS = 400;

function EnrichmentProgress() {
  const [messageIndex, setMessageIndex] = createSignal(0);
  const [dots, setDots] = createSignal('');
  const [isExiting, setIsExiting] = createSignal(false);

  createEffect(() => {
    const dotInterval = setInterval(() => {
      setDots((prev) => (prev.length >= 3 ? '' : prev + '.'));
    }, DOT_ANIMATION_MS);

    const messageInterval = setInterval(() => {
      setIsExiting(true);
      
      setTimeout(() => {
        setMessageIndex((prev) => (prev + 1) % MESSAGES.length);
        setIsExiting(false);
      }, 300);
    }, MESSAGE_DURATION_MS);

    onCleanup(() => {
      clearInterval(dotInterval);
      clearInterval(messageInterval);
    });
  });

  return (
    <div class="flex items-center justify-center min-h-[3rem]">
      <p
        class="font-mono text-lg text-accent-green transition-all duration-300"
        classList={{
          'opacity-0 translate-y-2': isExiting(),
          'opacity-100 translate-y-0': !isExiting(),
        }}
      >
        {MESSAGES[messageIndex()]}
        <span class="inline-block w-6 text-left">{dots()}</span>
      </p>
    </div>
  );
}

export default EnrichmentProgress;
