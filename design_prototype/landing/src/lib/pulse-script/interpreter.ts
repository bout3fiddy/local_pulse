import { marked } from 'marked';
import { createRenderer } from './renderer';

export function render(markdown: string): string {
  if (!markdown) return '';

  marked.use({
    renderer: createRenderer(),
    gfm: true,
    breaks: false,
  });

  return marked.parse(markdown) as string;
}

export function renderDocument(markdown: string): string {
  return render(markdown);
}
