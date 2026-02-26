export function revokeObjectUrl(url: string | null | undefined): void {
  if (url && !url.startsWith('http')) {
    URL.revokeObjectURL(url);
  }
}
