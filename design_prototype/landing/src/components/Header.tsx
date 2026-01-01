import { createSignal } from 'solid-js';

interface HeaderProps {
  onPublish: () => void;
}

function SearchBar() {
  return (
    <div class="hidden md:flex flex-1 max-w-xl">
      <div class="relative w-full">
        <svg
          class="absolute left-4 top-1/2 -translate-y-1/2 w-4 h-4 text-text-muted"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
        >
          <path stroke-linecap="round" stroke-linejoin="round" d="M21 21l-4.3-4.3" />
          <circle cx="11" cy="11" r="7" />
        </svg>
        <input
          type="search"
          placeholder="Search events, venues, cities"
          class="w-full pl-11 pr-4 py-2 text-sm rounded-full bg-bg-card border border-border-subtle text-text placeholder:text-text-muted focus:outline-none focus:border-accent transition-colors"
        />
      </div>
    </div>
  );
}

function DesktopNav(props: HeaderProps) {
  return (
    <nav class="hidden lg:flex items-center gap-6 text-sm text-text-muted">
      <a href="#events" class="hover:text-text-light transition-colors">
        Explore
      </a>
      <button
        type="button"
        onClick={props.onPublish}
        class="px-3 py-1.5 rounded-full border border-border text-text-light hover:border-accent hover:text-accent transition-colors"
      >
        Publish your event
      </button>
    </nav>
  );
}

function AuthButtons() {
  return (
    <div class="hidden md:flex items-center gap-3 ml-auto">
      <button
        type="button"
        class="px-4 py-2 rounded-full border border-border text-sm text-text-muted hover:text-text-light hover:border-accent transition-colors"
      >
        Log in
      </button>
      <button
        type="button"
        class="px-4 py-2 rounded-full bg-accent text-white text-sm font-semibold hover:bg-accent-hover transition-colors"
      >
        Sign up
      </button>
    </div>
  );
}

function MobileMenu(props: HeaderProps & { open: boolean }) {
  if (!props.open) return null;
  return (
    <div class="md:hidden py-4 border-t border-border-subtle">
      <nav class="flex flex-col gap-4">
        <a href="#events" class="text-sm text-text-muted hover:text-text-light">
          Explore
        </a>
        <button
          type="button"
          onClick={props.onPublish}
          class="px-4 py-2 bg-accent text-white text-sm font-semibold rounded-[--radius-sm] w-full"
        >
          Publish your event
        </button>
        <button
          type="button"
          class="px-4 py-2 rounded-full border border-border text-sm text-text-muted"
        >
          Log in
        </button>
        <button
          type="button"
          class="px-4 py-2 rounded-full bg-accent text-white text-sm font-semibold"
        >
          Sign up
        </button>
      </nav>
    </div>
  );
}

export default function Header(props: HeaderProps) {
  const [mobileMenuOpen, setMobileMenuOpen] = createSignal(false);

  return (
    <header class="fixed top-0 left-0 right-0 z-50 bg-bg/80 backdrop-blur-md border-b border-border-subtle">
      <div class="max-w-[1500px] mx-auto px-4 sm:px-6 lg:px-8">
        <div class="flex items-center gap-4 h-16">
          <a href="/" class="flex items-center gap-2">
            <span class="font-display text-xl font-bold text-text-light">
              Local<span class="text-accent">Pulse</span>
            </span>
          </a>
          <DesktopNav onPublish={props.onPublish} />
          <SearchBar />
          <AuthButtons />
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
                d={mobileMenuOpen() ? 'M6 18L18 6M6 6l12 12' : 'M4 6h16M4 12h16M4 18h16'}
              />
            </svg>
          </button>
        </div>
        <MobileMenu onPublish={props.onPublish} open={mobileMenuOpen()} />
      </div>
    </header>
  );
}
