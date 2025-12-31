import { createSignal, Show } from 'solid-js';

export default function Newsletter() {
  const [email, setEmail] = createSignal('');
  const [isSubmitted, setIsSubmitted] = createSignal(false);

  const handleSubmit = (e: Event) => {
    e.preventDefault();
    if (email()) {
      setIsSubmitted(true);
    }
  };

  return (
    <section class="relative overflow-hidden bg-bg-subtle py-16 md:py-20">
      <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div class="bg-bg-secondary border-2 border-border p-8 md:p-12 shadow-[4px_4px_0_0_#000]">
          <div class="grid grid-cols-1 md:grid-cols-2 gap-8 md:gap-12 items-center">
            <div>
              <div class="flex items-center gap-2 text-xs font-mono text-text-muted mb-4">
                <span class="inline-block w-2 h-2 bg-accent animate-pulse" />
                <span class="text-accent">[SUBSCRIBE]</span>
                <span class="opacity-60">NEWSLETTER_MODULE</span>
              </div>

              <h2 class="font-display text-2xl md:text-3xl font-bold text-text-light mb-4 tracking-wide">
                Never Miss A Beat
              </h2>

              <p class="font-mono text-text-muted text-sm leading-relaxed max-w-md">
                Weekly picks from the underground. Warehouse raves. Secret jazz nights. Rooftop sets.
                <span class="text-accent"> No spam, just signal.</span>
              </p>
            </div>

            <div>
              <Show
                when={!isSubmitted()}
                fallback={
                  <div class="bg-bg border-2 border-accent p-6">
                    <div class="flex items-center gap-3 text-accent font-mono text-sm">
                      <span class="text-lg">&#10003;</span>
                      <span>SUBSCRIPTION_CONFIRMED</span>
                    </div>
                    <p class="mt-2 text-text-muted font-mono text-xs">
                      Check your inbox for confirmation.
                    </p>
                  </div>
                }
              >
                <form onSubmit={handleSubmit} class="space-y-4">
                  <div class="flex flex-col sm:flex-row gap-3">
                    <div class="flex-1 relative">
                      <span class="absolute left-3 top-1/2 -translate-y-1/2 text-accent font-mono text-sm">
                        &gt;
                      </span>
                      <input
                        type="email"
                        placeholder="email@domain.com"
                        value={email()}
                        onInput={(e) => setEmail(e.currentTarget.value)}
                        class="w-full pl-8 pr-4 py-3 bg-bg border-2 border-border text-text font-mono text-sm placeholder:text-text-muted/60 focus:outline-none focus:border-accent transition-colors"
                        required
                      />
                    </div>
                    <button
                      type="submit"
                      class="px-6 py-3 bg-accent hover:bg-accent-hover text-white text-sm font-bold font-mono uppercase tracking-wide border-2 border-black transition-all duration-200 shadow-[2px_2px_0_0_#000] hover:shadow-[4px_4px_0_0_#000] hover:-translate-y-0.5 active:shadow-none active:translate-y-0"
                    >
                      SUBSCRIBE
                    </button>
                  </div>

                  <div class="flex items-center justify-between text-xs font-mono text-text-muted">
                    <span>
                      <span class="text-accent">8,247</span> subscribers
                    </span>
                    <span class="opacity-60">Unsubscribe anytime</span>
                  </div>
                </form>
              </Show>
            </div>
          </div>

          <div class="mt-8 pt-6 border-t border-border/50">
            <div class="flex flex-wrap items-center justify-center gap-6 text-xs font-mono text-text-muted">
              <span class="flex items-center gap-2">
                <span class="text-accent">&#9679;</span> Weekly digest
              </span>
              <span class="flex items-center gap-2">
                <span class="text-accent">&#9679;</span> Exclusive previews
              </span>
              <span class="flex items-center gap-2">
                <span class="text-accent">&#9679;</span> Local scene updates
              </span>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
