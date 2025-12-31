import { createSignal, For } from 'solid-js';
import PulseScriptRenderer from './PulseScriptRenderer';
import { pulseScriptExamples } from '../data';

export default function PulseScriptShowcase() {
  const [activeIndex, setActiveIndex] = createSignal(0);
  const activeExample = () => pulseScriptExamples[activeIndex()];

  return (
    <section class="py-24 bg-bg-secondary/50">
      <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div class="flex flex-col gap-4 mb-12">
          <h2 class="section-header">Pulse Script</h2>
          <p class="text-fg-secondary max-w-2xl">
            Every event on localPulse is powered by Pulse Script — a structured markdown format
            that transforms poster data into rich, interactive event cards.
          </p>
        </div>

        <div class="grid lg:grid-cols-2 gap-8">
          <div class="flex flex-col gap-4">
            <div class="flex flex-wrap gap-2">
              <For each={pulseScriptExamples}>
                {(example, index) => (
                  <button
                    type="button"
                    onClick={() => setActiveIndex(index())}
                    class={`px-4 py-2 text-xs font-medium border-2 uppercase tracking-wider transition-all duration-200 ${
                      activeIndex() === index()
                        ? 'border-accent-green bg-accent-green text-bg-primary'
                        : 'border-border bg-bg-tertiary text-fg-secondary hover:border-accent-green hover:text-accent-green'
                    }`}
                  >
                    {example.title}
                  </button>
                )}
              </For>
            </div>

            <div class="bg-bg-primary border-2 border-border p-4 min-h-[400px] overflow-auto">
              <div class="flex items-center gap-2 mb-4 pb-4 border-b border-border">
                <span class="text-accent-green text-xs font-bold tracking-widest">
                  [RAW_INPUT]
                </span>
                <span class="text-fg-tertiary text-xs">
                  {activeExample().description}
                </span>
              </div>
              <pre class="text-xs text-fg-secondary font-mono whitespace-pre-wrap leading-relaxed">
                {activeExample().markdown}
              </pre>
            </div>
          </div>

          <div class="flex flex-col gap-4">
            <div class="flex items-center gap-2">
              <span class="text-accent-green text-xs font-bold tracking-widest">
                [RENDERED_OUTPUT]
              </span>
            </div>

            <div class="bg-bg-primary border-2 border-accent-green p-6 min-h-[400px] shadow-[4px_4px_0_0_#00AD43]">
              <PulseScriptRenderer
                markdown={activeExample().markdown}
                class="pulse-showcase"
              />
            </div>
          </div>
        </div>

        <div class="mt-12 flex items-center justify-center gap-4">
          <span class="text-fg-tertiary text-xs uppercase tracking-widest">
            AI extracts → Pulse Script formats → You discover
          </span>
        </div>
      </div>
    </section>
  );
}
