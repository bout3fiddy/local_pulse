import { createEffect, createSignal, For, onCleanup, Show } from 'solid-js';
import { useNavigate } from '@solidjs/router';
import { Header, Footer } from '@/components/layout';

const CREATOR_LINKS = [
  { label: 'github.com/bout3fiddy', href: 'https://github.com/bout3fiddy' },
  { label: 'localpulse.nl', href: 'https://localpulse.nl' },
  { label: 'fiddyresearch.com', href: 'https://fiddyresearch.com' },
] as const;

const POSTER_IMAGES = [
  { src: '/images/about/poster-wall.webp', alt: 'Event posters on a community wall in Utrecht' },
  { src: '/images/about/poster-wall-2.webp', alt: 'Poster wall at a music venue in Utrecht' },
  { src: '/images/about/poster-wall-3.webp', alt: 'Theater and concert posters in Utrecht' },
  { src: '/images/about/poster-wall-4.webp', alt: 'Festival and cultural event posters in Utrecht' },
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
              <div class="about-quote-card">
                <blockquote class="about-quote-card-body">
                  <p>
                    If society is all that a people feels it must do,{' '}
                    <mark class="about-highlight">culture</mark> is the realm
                    of the variably free, not necessarily universal, of all
                    that cannot lay claim to compulsive authority.
                  </p>
                  <p>
                    A society is defined by its boundaries, a{' '}
                    <mark class="about-highlight">culture</mark> is defined
                    by its horizon.
                  </p>
                </blockquote>
                <div class="about-quote-card-footer">
                  <a
                    href="https://www.goodreads.com/author/show/54828.James_P_Carse"
                    target="_blank"
                    rel="noopener noreferrer"
                    class="about-quote-card-author"
                  >
                    <img
                      src="https://images.gr-assets.com/authors/1677395115p5/54828.webp"
                      alt="James P. Carse"
                      class="about-quote-card-photo"
                    />
                    <span class="about-quote-card-meta">
                      <span class="about-quote-card-desc">Finite and Infinite Games</span>
                      <span class="about-quote-card-name">
                        <mark class="about-highlight">James P. Carse</mark>
                      </span>
                    </span>
                  </a>
                </div>
              </div>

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
                    src="/images/about/profile.webp"
                    alt="Swadhin Nanda"
                    class="about-author-badge-photo"
                  />
                  <span class="about-author-badge-text">
                    <span class="about-author-badge-name">Swadhin Nanda</span>
                    <span class="about-author-badge-date">25 Mar 2026</span>
                  </span>
                </button>
              </div>

              <div class="about-columns">
                <p class="about-text">
                  Local culture has no index. It is hidden away, plastered onto cafe
                  walls, relegated to underpasses, untrodden alleyways, invisible
                  city corners.
                </p>

                <p class="about-text">
                  As a regular cafe-goer, I couldn't help but notice walls plastered
                  with local culture: a gathering of like-minded activists, a clandestine
                  album launch, a storytelling evening. Serendipity in abundance, waiting to
                  be harvested.
                </p>

                <p class="about-text">
                  But to many, these walls are inaccessible, too far off
                  their beaten paths, a great distance away from familiarity.
                </p>

                <p class="about-text about-text--emphasis">
                  To many, a city's best events are hidden.
                </p>
              </div>

              <hr class="about-divider" />

              <div class="about-columns">
                <p class="about-text">
                  Platforms that claim to solve this don't care about local
                  culture: they care about scale. Meetup sells organizers back to
                  themselves. Eventbrite is a ticketing machine that happens to have a
                  search bar. Instagram could surface your neighborhood's best events,
                  but it would rather you kept scrolling.
                </p>

                <p class="about-text">
                  Truth is, the capitalist's internet doesn't value local culture: it
                  doesn't make nearly enough money to be worth the time.
                </p>

                <p class="about-text--emphasis">
                  Thus, there is no central repository of local context.
                </p>

              </div>

              <hr class="about-divider" />

              <div class="about-columns">
                <p class="about-text">
                  I started LocalPulse because I kept finding myself alone in a crowd, and
                  yet so close to my people: just one poster away, plastered across
                  a wall I hadn't walked past yet, or hadn't paid enough attention to.
                </p>

                <p class="about-text">
                  LocalPulse is the compass for a culture that thrives and is yet
                  overlooked, banished to the graveyard of a search engine's second page.
                </p>

                <p class="about-text about-text--emphasis">
                  LocalPulse is a piece of craft, chiseled bit by bit to make your weekend better.
                </p>
              </div>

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
              src="/images/about/profile.webp"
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
