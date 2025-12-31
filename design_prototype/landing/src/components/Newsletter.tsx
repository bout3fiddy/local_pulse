import { createSignal } from 'solid-js';

export default function Newsletter() {
  const [email, setEmail] = createSignal('');

  const handleSubmit = (e: Event) => {
    e.preventDefault();
  };

  return (
    <section class="relative overflow-hidden bg-bg-subtle py-16 md:py-20">
      <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div class="grid grid-cols-1 md:grid-cols-2 gap-8 md:gap-12 items-center">
          <div>
            <p class="text-xs uppercase tracking-widest text-accent mb-3 font-mono">
              Subscribe
            </p>

            <h2 class="font-display text-2xl sm:text-3xl font-bold text-text-light mb-4">
              Never Miss A Beat
            </h2>

            <p class="text-text-muted text-sm leading-relaxed max-w-md">
              Weekly picks from the underground. Warehouse raves. Secret jazz nights. Rooftop sets.
            </p>
          </div>

          <div>
            <form
              onSubmit={handleSubmit}
              class="flex flex-col sm:flex-row gap-3"
            >
              <input
                type="email"
                placeholder="Enter your email"
                value={email()}
                onInput={(e) => setEmail(e.currentTarget.value)}
                class="flex-1 px-4 py-3 bg-bg-card border border-border rounded-[--radius-md] text-text text-sm placeholder:text-text-muted focus:outline-none focus:border-accent focus:ring-1 focus:ring-accent/50 transition-colors"
                required
              />
              <button
                type="submit"
                class="px-6 py-3 bg-accent hover:bg-accent-hover text-text-light text-sm font-bold uppercase tracking-wide rounded-[--radius-md] transition-colors whitespace-nowrap"
              >
                Subscribe
              </button>
            </form>

            <p class="mt-4 text-xs text-text-muted">
              Join <span class="text-accent font-bold">8,000+</span> subscribers
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
