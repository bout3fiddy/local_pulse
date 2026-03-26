import { type Accessor, createEffect, createSignal, onCleanup } from 'solid-js';
import { NAV_ITEMS, CLI_NAV_ITEMS, type NavSectionId } from '@/content/mcp/referenceContent';

type NavSectionSnapshot = {
  id: NavSectionId;
  isVisible: boolean;
  offsetTop: number;
};

type UseMcpScrollSpyOptions = {
  onHashSectionChange?: () => void;
  /** Reactive accessor for the current set of section IDs to track. */
  sectionIds?: Accessor<readonly NavSectionId[]>;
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

export const useMcpScrollSpy = (options: UseMcpScrollSpyOptions = {}) => {
  const defaultSectionIds = () => NAV_ITEMS.map((item) => item.id) as NavSectionId[];
  const [activeSection, setActiveSection] = createSignal<NavSectionId>(NAV_ITEMS[0].id);

  createEffect(() => {
    if (typeof window === 'undefined') return;

    const sectionIds: readonly NavSectionId[] = options.sectionIds?.() ?? defaultSectionIds();
    const sections = sectionIds
      .map((id) => document.getElementById(id))
      .filter((section): section is HTMLElement => section instanceof HTMLElement);
    if (sections.length === 0) return;

    const applyHashSelection = () => {
      const hash = window.location.hash.replace('#', '');
      if (isNavSectionId(hash)) {
        setActiveSection(hash);
      }
    };

    const updateActiveSection = () => {
      const snapshots: NavSectionSnapshot[] = sections.map((section) => {
        const rect = section.getBoundingClientRect();
        return {
          id: section.id as NavSectionId,
          offsetTop: section.offsetTop,
          isVisible: rect.bottom > 0 && rect.top < window.innerHeight,
        };
      });

      const nextActive = resolveActiveNavSection(
        sectionIds,
        snapshots,
        window.scrollY,
        window.innerHeight,
        document.documentElement.scrollHeight,
        window.location.hash,
      );
      setActiveSection(nextActive);
    };

    let ticking = false;
    const scheduleUpdate = () => {
      if (ticking) return;
      ticking = true;
      window.requestAnimationFrame(() => {
        updateActiveSection();
        ticking = false;
      });
    };

    const onHashChange = () => {
      const hash = window.location.hash.replace('#', '');
      if (isNavSectionId(hash)) {
        setActiveSection(hash);
        options.onHashSectionChange?.();
        return;
      }
      updateActiveSection();
    };

    applyHashSelection();
    updateActiveSection();
    window.addEventListener('scroll', scheduleUpdate, { passive: true });
    window.addEventListener('resize', scheduleUpdate);
    window.addEventListener('hashchange', onHashChange);

    onCleanup(() => {
      window.removeEventListener('scroll', scheduleUpdate);
      window.removeEventListener('resize', scheduleUpdate);
      window.removeEventListener('hashchange', onHashChange);
    });
  });

  return { activeSection, setActiveSection };
};
