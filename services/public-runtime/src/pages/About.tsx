import { createEffect, createSignal, For, onCleanup, Show } from 'solid-js';
import { useNavigate } from '@solidjs/router';
import { Header, Footer } from '@/components/layout';

const CREATOR_LINKS = [
  { label: 'github.com/bout3fiddy', href: 'https://github.com/bout3fiddy' },
  { label: 'localpulse.nl', href: 'https://localpulse.nl' },
  { label: 'fiddyresearch.com', href: 'https://fiddyresearch.com' },
] as const;

const POSTER_IMAGES = [
  { src: '/images/about/poster-wall.jpg', alt: 'Event posters on a community wall in Utrecht' },
  { src: '/images/about/poster-wall-2.jpg', alt: 'Poster wall at a music venue in Utrecht' },
  { src: '/images/about/poster-wall-3.jpg', alt: 'Theater and concert posters in Utrecht' },
  { src: '/images/about/poster-wall-4.jpg', alt: 'Festival and cultural event posters in Utrecht' },
] as const;

function About() {
  const navigate = useNavigate();
  const [lightbox, setLightbox] = createSignal<{ src: string; alt: string } | null>(null);
  const [closing, setClosing] = createSignal(false);
  const [showCreator, setShowCreator] = createSignal(false);
  const [creatorClosing, setCreatorClosing] = createSignal(false);

  const closeLightbox = () => {
    setClosing(true);
    setTimeout(() => { setClosing(false); setLightbox(null); }, 250);
  };

  const closeCreator = () => {
    setCreatorClosing(true);
    setTimeout(() => { setCreatorClosing(false); setShowCreator(false); }, 250);
  };

  createEffect(() => {
    if (!lightbox() && !showCreator()) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        if (lightbox()) closeLightbox();
        if (showCreator()) closeCreator();
      }
    };
    document.addEventListener('keydown', onKey);
    onCleanup(() => document.removeEventListener('keydown', onKey));
  });

  return (
    <>
      <Header
        backLabel="Back to events"
        onBack={() => void navigate('/')}
      />
      <div style="background-color: var(--color-bg-secondary); min-height: calc(100vh - 64px);">
      <main class="about-page">
        <div class="about-container">
          <div class="about-layout">
            <div class="about-content">
              <div>
                <h1 class="about-title">
                  About{' '}
                  <span class="about-title-logo">local</span>
                  <span class="about-title-logo-accent">Pulse</span>
                </h1>
                <button
                  type="button"
                  class="about-author-badge"
                  onClick={() => setShowCreator(true)}
                >
                  <img
                    src="/images/about/profile.jpg"
                    alt="Swadhin Nanda"
                    class="about-author-badge-photo"
                  />
                  <span class="about-author-badge-text">
                    <span class="about-author-badge-name">Swadhin Nanda</span>
                    <span class="about-author-badge-date">25 Mar 2026</span>
                  </span>
                </button>
              </div>

              <hr class="about-divider" />

              <div class="about-columns">
                <p class="about-text">
                  The most compelling events in a city — jazz nights, art exhibitions, poetry
                  readings, community gatherings — are physically visible on cafe walls and
                  community boards. Yet they're impossible to discover digitally.
                </p>

                <p class="about-text">
                  I watched people stop and study these posters, captivated by what they
                  found. I asked them a simple question: how would you find this event again
                  unless you happened to walk past it? The answer was always the same —
                  they wouldn't.
                </p>

                <p class="about-text">
                  There was no centralised repository of local context. The richest layer
                  of a city's cultural life existed only on paper, in passing.
                </p>
              </div>

              <hr class="about-divider" />

              <div class="about-columns">
                <p class="about-text">
                  LocalPulse indexes and enriches local events so they become discoverable
                  online. We scrape agenda pages, ingest poster uploads, and structure
                  everything into searchable events with dates, venues, and details.
                </p>

                <p class="about-text">
                  The platform is agent-native by design. One day, modern agents will
                  capture posters straight off the wall. When everyone has a personal agent
                  that can use tools responsibly, LocalPulse will be ready.
                </p>
              </div>

              <hr class="about-divider" />

              <div class="about-signatory">
                <img
                  src="/images/about/signature.svg"
                  alt="Swadhin Nanda's signature"
                  class="about-signatory-svg"
                />
                <div class="about-signatory-line" />
                <p class="about-signatory-name">Swadhin Nanda</p>
                <p class="about-signatory-role">CREATOR</p>
              </div>
            </div>

            <aside class="about-aside">
              <For each={POSTER_IMAGES}>
                {(img) => (
                  <img
                    src={img.src}
                    alt={img.alt}
                    class="about-poster-wall-img"
                    loading="eager"
                    onClick={() => setLightbox(img)}
                  />
                )}
              </For>
            </aside>
          </div>
        </div>
      </main>
      <Footer />
      </div>

      <Show when={lightbox()}>
        {(img) => (
          <div class={`image-lightbox${closing() ? ' image-lightbox--closing' : ''}`} onClick={closeLightbox}>
            <img
              src={img().src}
              alt={img().alt}
              class={`image-lightbox-img${closing() ? ' image-lightbox-img--closing' : ''}`}
            />
          </div>
        )}
      </Show>

      <Show when={showCreator()}>
        <div
          class={`image-lightbox${creatorClosing() ? ' image-lightbox--closing' : ''}`}
          onClick={closeCreator}
        >
          <aside
            class={`about-creator${creatorClosing() ? ' image-lightbox-img--closing' : ''}`}
            onClick={(e) => e.stopPropagation()}
          >
            <img
              src="/images/about/profile.jpg"
              alt="Swadhin Nanda"
              class="about-creator-photo"
            />
            <h2 class="about-creator-name">Swadhin Nanda</h2>
            <p class="about-creator-meta">Utrecht, Netherlands</p>
            <p class="about-creator-meta">
              <a href="mailto:nanda.swadhin@gmail.com">nanda.swadhin@gmail.com</a>
            </p>
            <p class="about-creator-links">
              <For each={CREATOR_LINKS}>
                {(link) => (
                  <a href={link.href} target="_blank" rel="noopener noreferrer">
                    {link.label}
                  </a>
                )}
              </For>
            </p>
          </aside>
        </div>
      </Show>
    </>
  );
}

export default About;
