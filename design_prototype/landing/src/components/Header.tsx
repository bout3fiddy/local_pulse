import { createSignal } from 'solid-js';

interface HeaderProps {
  onPublish: () => void;
}

export default function Header(props: HeaderProps) {
  const [mobileMenuOpen, setMobileMenuOpen] = createSignal(false);

  return (
    <header class="fixed top-0 left-0 right-0 z-50 bg-bg/80 backdrop-blur-md border-b border-border-subtle">
      <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div class="flex items-center justify-between h-16">
          <a href="/" class="flex items-center gap-2">
            <span class="font-display text-xl font-bold text-text-light">
              local<span class="text-accent text-glow">Pulse</span>
            </span>
          </a>

          <nav class="hidden md:flex items-center gap-8">
            <a href="#events" class="text-sm text-text-muted hover:text-text-light transition-colors">
              Events
            </a>
            <a href="#" class="text-sm text-text-muted hover:text-text-light transition-colors">
              Cities
            </a>
            <a href="#" class="text-sm text-text-muted hover:text-text-light transition-colors">
              About
            </a>
          </nav>

          <div class="hidden md:flex items-center gap-4">
            <a href="#" class="text-sm text-text-muted hover:text-text-light transition-colors">
              Sign In
            </a>
            <button
              type="button"
              onClick={props.onPublish}
              class="px-4 py-2 bg-accent text-white text-sm font-bold border-2 border-black hover:bg-accent-hover transition-colors"
              style={{ "box-shadow": "var(--shadow-brutal-sm)" }}
            >
              Submit Event
            </button>
          </div>

          <button
            type="button"
            class="md:hidden p-2 text-text-muted hover:text-text-light"
            onClick={() => setMobileMenuOpen(!mobileMenuOpen())}
            aria-label="Toggle menu"
          >
            <svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d={mobileMenuOpen() ? "M6 18L18 6M6 6l12 12" : "M4 6h16M4 12h16M4 18h16"}
              />
            </svg>
          </button>
        </div>

        {mobileMenuOpen() && (
          <div class="md:hidden py-4 border-t border-border-subtle">
            <nav class="flex flex-col gap-4">
              <a href="#events" class="text-sm text-text-muted hover:text-text-light">Events</a>
              <a href="#" class="text-sm text-text-muted hover:text-text-light">Cities</a>
              <a href="#" class="text-sm text-text-muted hover:text-text-light">About</a>
              <a href="#" class="text-sm text-text-muted hover:text-text-light">Sign In</a>
              <button
                type="button"
                onClick={props.onPublish}
                class="px-4 py-2 bg-accent text-white text-sm font-bold border-2 border-black w-full"
                style={{ "box-shadow": "var(--shadow-brutal-sm)" }}
              >
                Submit Event
              </button>
            </nav>
          </div>
        )}
      </div>
    </header>
  );
}
