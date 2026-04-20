/**
 * Page-wide scroll-spy helper for /dev. Resolves the active nav section
 * across the combined MCP + CLI + Charter nav catalog.
 */

import { CHARTER_NAV_ITEMS, CLI_SECTION_ITEMS } from '@/content/devdocs/cliContent';
import { MCP_SECTION_ITEMS } from '@/content/devdocs/mcpContent';
import type { NavSectionId } from '@/content/devdocs/types';

type NavSectionSnapshot = {
  id: NavSectionId;
  isVisible: boolean;
  offsetTop: number;
};

const NAV_SCROLL_OFFSET = 176;

// Only section-link ids — group-header ids do not anchor a <section> in the
// DOM, so including them here would let stale hashes fall through the
// existence check and mis-scroll.
const ALL_NAV_IDS = new Set<string>([
  ...MCP_SECTION_ITEMS.map((item) => item.id),
  ...CLI_SECTION_ITEMS.map((item) => item.id),
  ...CHARTER_NAV_ITEMS.map((item) => item.id),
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
