export function getInitials(
  name: string | null | undefined,
  maxLetters = 2,
  fallback = '?'
): string {
  const trimmed = name?.trim();
  if (!trimmed) return fallback;
  const parts = trimmed.split(/\s+/).filter(Boolean);
  if (parts.length === 0) return fallback;
  return parts.slice(0, maxLetters).map((part) => part[0]).join('').toUpperCase();
}
