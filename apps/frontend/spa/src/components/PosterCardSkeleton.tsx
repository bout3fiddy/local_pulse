function PosterCardSkeleton() {
  return (
    <div class="block relative overflow-hidden">
      <article class="poster-card">
        <div class="poster-image-container">
          <div class="absolute inset-0 bg-gradient-to-r from-transparent via-bg-secondary/20 to-transparent animate-pulse" />
          
          <div class="date-badge opacity-50">
            <span class="w-12 h-3 bg-bg-tertiary block animate-pulse" />
          </div>
          
          <div class="venue-badge opacity-50">
            <span class="venue-badge-city w-16 h-4 block animate-pulse" style={{ background: 'var(--color-bg-tertiary)' }} />
          </div>
          
          <button class="like-button opacity-50" type="button" disabled>
            <span class="pixel-heart" style={{ opacity: 0.3 }} />
          </button>
        </div>
      </article>
    </div>
  );
}

export default PosterCardSkeleton;
