import { createSignal, createEffect, onCleanup } from 'solid-js';

interface TypeWriterProps {
  text: string;
  speed?: number;
  delay?: number;
  class?: string;
  showCursor?: boolean;
}

export default function TypeWriter(props: TypeWriterProps) {
  const [displayedText, setDisplayedText] = createSignal('');
  const [isTyping, setIsTyping] = createSignal(true);

  const speed = () => props.speed ?? 40;
  const delay = () => props.delay ?? 500;

  createEffect(() => {
    const text = props.text;
    let currentIndex = 0;
    let timeoutId: number;

    const startTyping = () => {
      const typeChar = () => {
        if (currentIndex < text.length) {
          setDisplayedText(text.slice(0, currentIndex + 1));
          currentIndex++;
          timeoutId = window.setTimeout(typeChar, speed());
        } else {
          setIsTyping(false);
        }
      };
      typeChar();
    };

    timeoutId = window.setTimeout(startTyping, delay());

    onCleanup(() => {
      if (timeoutId) window.clearTimeout(timeoutId);
    });
  });

  return (
    <span class={props.class}>
      {displayedText()}
      {(props.showCursor ?? true) && (
        <span
          class="inline-block w-[3px] h-[1em] bg-accent ml-1 align-middle"
          classList={{
            'animate-pulse': !isTyping(),
            'opacity-100': isTyping(),
          }}
        />
      )}
    </span>
  );
}
