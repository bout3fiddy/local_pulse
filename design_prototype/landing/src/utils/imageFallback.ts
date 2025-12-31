const FALLBACK_GRADIENT = 'absolute inset-0 bg-gradient-to-br from-black via-[#001a0d] to-[#002a15]';
const MUSIC_ICON_SVG = '<svg class="w-16 h-16 text-accent/30" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="1" d="M9 19V6l12-3v13M9 19c0 1.105-1.343 2-3 2s-3-.895-3-2 1.343-2 3-2 3 .895 3 2zm12-3c0 1.105-1.343 2-3 2s-3-.895-3-2 1.343-2 3-2 3 .895 3 2zM9 10l12-3"/></svg>';

export function handleImageError(e: Event): void {
  const img = e.target as HTMLImageElement;
  img.style.display = 'none';
  const parent = img.parentElement;
  if (parent && !parent.querySelector('.image-fallback')) {
    const fallback = document.createElement('div');
    fallback.className = `image-fallback ${FALLBACK_GRADIENT}`;
    const icon = document.createElement('div');
    icon.className = 'absolute inset-0 flex items-center justify-center';
    icon.innerHTML = MUSIC_ICON_SVG;
    fallback.appendChild(icon);
    parent.insertBefore(fallback, parent.firstChild);
  }
}
