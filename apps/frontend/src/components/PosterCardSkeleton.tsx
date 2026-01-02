function PosterCardSkeleton() {
  return (
    <div class="poster-card-wrapper">
      <article class="poster-card">
        <div class="poster-image-panel">
          <div class="poster-image-frame">
            <div class="absolute inset-0 bg-gradient-to-r from-transparent via-bg-secondary/20 to-transparent animate-pulse" />

            <div class="date-badge date-badge--sm opacity-50">
              <div class="date-badge-inner">
                <span class="w-6 h-2 bg-bg-tertiary/60 block animate-pulse mb-1" />
                <span class="w-5 h-4 bg-bg-tertiary/60 block animate-pulse" />
              </div>
            </div>

            <div class="absolute bottom-4 left-4 z-[2] opacity-50">
              <span
                class="venue-badge-city w-16 h-4 block animate-pulse"
                style={{ background: 'var(--color-bg-tertiary)' }}
              />
            </div>
          </div>
        </div>

        <div class="poster-card-footer">
          <div class="h-4 w-3/4 bg-bg-tertiary/60 animate-pulse" />
          <div class="h-3 w-1/2 bg-bg-tertiary/50 animate-pulse" />
        </div>
      </article>
    </div>
  );
}

export default PosterCardSkeleton;
