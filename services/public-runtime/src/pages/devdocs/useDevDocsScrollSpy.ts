/**
 * Page-wide scroll-spy helper for the `/dev` developer docs page. Resolves
 * the active nav section across the combined MCP + CLI nav catalog.
 * Consumer: `./DevDocs.tsx` (re-exports `resolveActiveNavSection`).
 */

import { NAV_ITEMS, CLI_NAV_ITEMS, type NavSectionId } from '@/content/mcp/referenceContent';

type NavSectionSnapshot = {
  id: NavSectionId;
  isVisible: boolean;
  offsetTop: number;
};

const NAV_SCROLL_OFFSET = 176;

const ALL_NAV_IDS = new Set<string>([
  ...NAV_ITEMS.map((item) => item.id),
  ...CLI_NAV_ITEMS.map((item) => item.id),
]);

const isNavSectionId = (value: string): value is NavSectionId =>
  ALL_NAV_IDS.has(value);

export const resolveActiveNavSection = (
  sectionIds: readonly NavSectionId[],
  sections: readonly NavSectionSnapshot[],
  scrollY: number,
  innerHeight: number,
  documentHeight: number,
  hash: string,
): NavSectionId => {
  const scrollPosition = scrollY + NAV_SCROLL_OFFSET;
  let current: NavSectionId = sectionIds[0];

  for (const section of sections) {
    if (section.offsetTop <= scrollPosition) {
      current = section.id;
      continue;
    }
    break;
  }

  const atBottom = innerHeight + Math.ceil(scrollY) >= documentHeight - 2;
  if (!atBottom) return current;

  const hashId = hash.replace('#', '');
  if (isNavSectionId(hashId)) {
    const hashSection = sections.find((section) => section.id === hashId);
    if (hashSection?.isVisible) {
      return hashId;
    }
  }

  return sectionIds[sectionIds.length - 1];
};
