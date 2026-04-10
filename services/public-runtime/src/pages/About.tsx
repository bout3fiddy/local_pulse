import { createEffect, createSignal, For, onCleanup, Show } from 'solid-js';
import { useNavigate } from '@solidjs/router';
import { Header, Footer } from '@/components/layout';
import { usePageTitle } from '@/hooks/usePageTitle';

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
  usePageTitle(() => 'About');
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
      <div class="page-content-shell">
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

              <div class="about-quote-card">
                <blockquote class="about-quote-card-body">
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
                      src="/images/about/james-carse.webp"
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

              <div class="about-columns">
                <p class="about-text">
                  Local culture has no index; it lives on physical surfaces. It is hidden in plain sight,
                  plastered onto cafe walls, relegated to underpasses, taped to light poles, and tucked into
                  untrodden alleyways of invisible city corners.
                </p>
              </div>

              <div class="about-poster-scroll">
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
              </div>
              <p class="about-poster-caption">Common sightings at our local watering holes.</p>

              <div class="about-columns">
                <p class="about-text">
                  To the initiated, these physical walls are a living map that illuminate a fluorishing
                  local substratum: a gathering of like-minded activists, a clandestine album launch,
                  a storytelling evening... serendipity in abundance, waiting to be harvested.
                </p>

                <p class="about-text">
                  But to many, these walls are inaccessible - too far off
                  their beaten paths, a great distance away from familiarity.
                </p>

                <p class="about-text about-text--emphasis">
                  To many, a city's best events are hidden.
                </p>
              </div>

              <hr class="about-divider" />

              <div class="about-columns">
                <p class="about-text">
                  Popular event-discovery platforms have other priorities, and
                  therefore focus on the side of business that generates the
                  maximum value for their cost function. Meetup rents us back our own
                  community. Eventbrite is a ticketing machine that happens to have a
                  search bar. Instagram could surface our neighborhood's best events,
                  but they think you're better off doom-scrolling.
                </p>

                <p class="about-text">
                  Truth be told, today's internet is built for the broadcast, not the whisper;
                  it would rather sell you a stadium than show you a sanctuary.
                </p>

                <p class="about-text">
                  Our neighbourhood's pulse remains a scattered signal, illegible over
                  the digital cacophony.
                </p>

              </div>

              <hr class="about-divider" />

              <div class="about-columns">
                <p class="about-text">
                  I've come to realise that while we often find ourselves alone in a crowd, we're usually
                  just a poster away from our people, plastered across a wall we haven't walked past yet,
                  or haven't paid enough attention to.
                </p>

                <p class="about-text">
                  I built LocalPulse as the compass to a culture that thrives yet remains
                  overlooked, drowned in the competition for the front page.
                </p>

                <p class="about-text about-text--emphasis">
                  It is a piece of craft, chiseled bit by bit to help you become a part of that pulse.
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

            <aside class="about-aside" />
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
