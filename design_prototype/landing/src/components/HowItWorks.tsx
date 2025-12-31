import { For, Show } from 'solid-js';

interface Step {
  num: string;
  label: string;
  desc: string;
}

const steps: Step[] = [
  {
    num: '1',
    label: 'COLLECT',
    desc: 'We gather poster drops from venues, artists, and street shots',
  },
  {
    num: '2',
    label: 'VERIFY',
    desc: 'Every listing is human-verified—no scraped spam, no algorithm bait',
  },
  {
    num: '3',
    label: 'DISCOVER',
    desc: 'You save posters, get alerts, and share with your crew',
  },
];

export default function HowItWorks() {
  return (
    <section class="py-20 bg-bg">
      <div class="section-container">
        <div class="mb-10">
          <h2 class="section-header mb-3">How It Works</h2>
          <p class="font-mono text-text-muted text-sm pl-4">
            From flyer to phone in three steps
          </p>
        </div>

        <div class="grid grid-cols-1 md:grid-cols-3 gap-6">
          <For each={steps}>
            {(step, index) => (
              <div
                class="relative bg-bg-secondary border-2 border-border p-6 shadow-brutal-hard transition-all duration-200 hover:border-accent hover:-translate-y-1 hover:shadow-[6px_6px_0_0_#000]"
                style={{ 'animation-delay': `${index() * 100}ms` }}
              >
                <div class="flex items-baseline gap-3 mb-3">
                  <span class="font-mono text-accent text-lg">[{step.num}]</span>
                  <span class="font-mono text-text-light text-lg font-bold tracking-wide">
                    {step.label}
                  </span>
                </div>

                <p class="font-mono text-text-muted text-sm leading-relaxed pl-8">
                  {step.desc}
                </p>

                <Show when={index() === steps.length - 1}>
                  <span class="inline-block w-2 h-4 bg-accent ml-1 animate-pulse opacity-70" />
                </Show>
              </div>
            )}
          </For>
        </div>
      </div>
    </section>
  );
}
