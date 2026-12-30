import {
  For,
  Show,
  createEffect,
  createMemo,
  createResource,
  createSignal,
  on,
  onCleanup,
  onMount,
} from 'solid-js';
import { A, useNavigate, useParams, useSearchParams } from '@solidjs/router';
import { Header, Footer } from '@/components/layout';
import ModalShell from '@/design-system/primitives/ModalShell';
import { useMobile } from '@/design-system';
import {
  fetchCatalog,
  fetchCityCatalog,
  type CityCatalogResponse,
} from '@/lib/api/catalog';
import { ApiError } from '@/lib/api/client';
import { usePageTitle } from '@/hooks/usePageTitle';
import InkVignette from '@/components/ui/InkVignette';
import { landmarkFor } from '@/lib/ink/landmarks';
import CalendarRail, { type CalendarSelection } from './CalendarRail';
import CatalogEventRow from './CatalogEventRow';
import CatalogPoster from './CatalogPoster';
import ChevronDownIcon from './ChevronDownIcon';
import { createEventPath } from '@/utils/event';
import {
  addDaysToKey,
  bucketTodayEvents,
  formatCount,
  formatDayMonth,
  formatEventKindLabel,
  formatEventRowPrice,
  formatLongDayHeading,
  formatNumber,
  formatShortDayHeading,
  formatSlugAsName,
  formatWeekRangeLabel,
  getMonthName,
  getWeekRangeFromOffset,
  getWeekdayName,
  getWeekendDayKeys,
  getZonedDayKey,
  indexEventsByDay,
  isEventFamilyFriendly,
  isEventFree,
} from './catalogTimeUtils';

const TOP_KINDS_LIMIT = 6;
const CONTINUATION_PAGE_DAYS = 7;

interface CityViewSnapshot {
  citySlug: string;
  selection: CalendarSelection;
  preAutoRefocusSelection: CalendarSelection | null;
  activeKind: string | null;
  familyOnly: boolean;
  freeOnly: boolean;
  before18Open: boolean;
  tomorrowExpanded: boolean;
  expandedWeekDays: Record<string, boolean>;
  visibleWeekCount: number;
  continuationDayLimit: number;
  scrollY: number;
}

// Remember the last fetched city payload so pressing Back from an event page
// renders at full height immediately while fresh data loads in the background.
const lastCityBySlug = new Map<string, CityCatalogResponse>();

function readCitySnapshot(citySlug: string): CityViewSnapshot | null {
  if (typeof window === 'undefined') return null;
  const state = window.history.state as { __lpCityView?: CityViewSnapshot } | null;
  const snap = state?.__lpCityView;
  if (!snap || snap.citySlug !== citySlug) return null;
  return snap;
}

function writeCitySnapshot(snapshot: CityViewSnapshot): void {
  if (typeof window === 'undefined') return;
  try {
    const prev =
      window.history.state && typeof window.history.state === 'object'
        ? (window.history.state as Record<string, unknown>)
        : {};
    window.history.replaceState({ ...prev, __lpCityView: snapshot }, '');
  } catch {
    // Ignore history API restrictions in sandboxed environments
  }
}

function parseDateParam(
  raw: string | undefined,
  todayKey: string,
): CalendarSelection {
  if (!raw || raw === 'today') return { kind: 'today' };
  if (raw === 'tomorrow') return { kind: 'tomorrow' };
  if (raw === 'weekend') return { kind: 'weekend' };
  if (raw === 'next-week') return { kind: 'next-week' };
  if (/^\d{4}-\d{2}-\d{2}$/.test(raw)) {
    return raw === todayKey ? { kind: 'today' } : { kind: 'day', dayKey: raw };
  }
  if (/^\d{4}-\d{2}$/.test(raw)) {
    const monthNum = Number(raw.slice(5, 7));
    return { kind: 'month', monthKey: raw, label: getMonthName(monthNum, false) };
  }
  return { kind: 'today' };
}

function toDateParam(selection: CalendarSelection): string | undefined {
  if (selection.kind === 'today') return undefined;
  if (selection.kind === 'day') return selection.dayKey;
  if (selection.kind === 'month') return selection.monthKey.replace(/\+$/, '');
  return selection.kind;
}

export default function CityView() {
  const params = useParams<{ citySlug: string }>();
  const [searchParams, setSearchParams] = useSearchParams<{
    date?: string;
    family?: string;
    free?: string;
  }>();
  const navigate = useNavigate();
  const isMobile = useMobile();

  const todayKey = createMemo(() => getZonedDayKey(new Date()) ?? '2026-12-26');
  const tomorrowKey = createMemo(() => addDaysToKey(todayKey(), 1));
  const weekendKeys = createMemo(() => getWeekendDayKeys(todayKey()));

  const [cityData, { refetch: refetchCity }] = createResource(
    () => params.citySlug,
    async (slug) => {
      const data = await fetchCityCatalog(slug);
      lastCityBySlug.set(slug, data);
      return data;
    },
  );
  const [catalog] = createResource(fetchCatalog);

  // Reading a failed resource throws and would replace the page with the app-level
  // error screen, so every read goes through this guard.
  const cityFeed = () =>
    cityData.error ? undefined : (cityData() ?? lastCityBySlug.get(params.citySlug));
  const cityName = () => cityFeed()?.city ?? formatSlugAsName(params.citySlug);
  const isUnknownCity = () =>
    cityData.error instanceof ApiError && cityData.error.status === 404;

  usePageTitle(() => cityName());

  const restored = readCitySnapshot(params.citySlug);

  // Filters & interactive state (restored from history.state when pressing Back)
  const [activeKind, setActiveKind] = createSignal<string | null>(
    restored?.activeKind ?? null,
  );
  const [familyOnly, setFamilyOnly] = createSignal(
    restored?.familyOnly ??
      (searchParams.family === '1' || searchParams.family === 'true'),
  );
  const [freeOnly, setFreeOnly] = createSignal(
    restored?.freeOnly ??
      (searchParams.free === '1' || searchParams.free === 'true'),
  );
  const [selection, setSelection] = createSignal<CalendarSelection>(
    restored?.selection ?? parseDateParam(searchParams.date, todayKey()),
  );
  const [before18Open, setBefore18Open] = createSignal(restored?.before18Open ?? false);
  const [tomorrowExpanded, setTomorrowExpanded] = createSignal(
    restored?.tomorrowExpanded ?? false,
  );
  const [expandedWeekDays, setExpandedWeekDays] = createSignal<Record<string, boolean>>(
    restored?.expandedWeekDays ?? {},
  );
  const [visibleWeekCount, setVisibleWeekCount] = createSignal(
    restored?.visibleWeekCount ?? 1,
  );
  const [continuationDayLimit, setContinuationDayLimit] = createSignal(
    restored?.continuationDayLimit ?? CONTINUATION_PAGE_DAYS,
  );
  const [preAutoRefocusSelection, setPreAutoRefocusSelection] =
    createSignal<CalendarSelection | null>(restored?.preAutoRefocusSelection ?? null);
  const [scrollDayKey, setScrollDayKey] = createSignal<string | null>(null);
  let lastKnownScrollY = restored?.scrollY ?? 0;

  // Popovers & mobile calendar sheet
  const [citySwitcherOpen, setCitySwitcherOpen] = createSignal(false);
  const [citySwitcherQuery, setCitySwitcherQuery] = createSignal('');
  const [moreKindsOpen, setMoreKindsOpen] = createSignal(false);
  const [mobileCalendarOpen, setMobileCalendarOpen] = createSignal(false);

  let switcherRef: HTMLDivElement | undefined;
  let moreKindsRef: HTMLDivElement | undefined;
  let streamRef: HTMLDivElement | undefined;

  const buildSnapshot = (scrollY: number): CityViewSnapshot => ({
    citySlug: params.citySlug,
    selection: selection(),
    preAutoRefocusSelection: preAutoRefocusSelection(),
    activeKind: activeKind(),
    familyOnly: familyOnly(),
    freeOnly: freeOnly(),
    before18Open: before18Open(),
    tomorrowExpanded: tomorrowExpanded(),
    expandedWeekDays: expandedWeekDays(),
    visibleWeekCount: visibleWeekCount(),
    continuationDayLimit: continuationDayLimit(),
    scrollY,
  });

  // Restore scroll position after returning via Back once the cached stream has laid out
  onMount(() => {
    const targetY = restored?.scrollY ?? 0;
    if (targetY <= 0) return;
    const rafId = window.requestAnimationFrame(() => {
      window.scrollTo(0, targetY);
    });
    onCleanup(() => window.cancelAnimationFrame(rafId));
  });

  // Persist current filters, date anchor, and expanded state into history.state
  createEffect(() => {
    writeCitySnapshot(buildSnapshot(lastKnownScrollY));
  });

  // Reset per-city state when navigating to a different city
  createEffect(
    on(
      () => params.citySlug,
      () => {
        lastKnownScrollY = 0;
        setActiveKind(null);
        setFamilyOnly(searchParams.family === '1' || searchParams.family === 'true');
        setFreeOnly(searchParams.free === '1' || searchParams.free === 'true');
        setBefore18Open(false);
        setTomorrowExpanded(false);
        setExpandedWeekDays({});
        setVisibleWeekCount(1);
        setContinuationDayLimit(CONTINUATION_PAGE_DAYS);
        setPreAutoRefocusSelection(null);
        setScrollDayKey(null);
        setSelection(parseDateParam(searchParams.date, todayKey()));
      },
      { defer: true },
    ),
  );

  // Follow the URL's date (back, forward, links), leaving filters and our own updates alone
  createEffect(
    on(
      () => searchParams.date,
      (date) => {
        const next = parseDateParam(date, todayKey());
        if (toDateParam(next) !== toDateParam(selection())) setSelection(next);
      },
      { defer: true },
    ),
  );

  // Track which day section is currently near the top of the viewport while scrolling
  createEffect(() => {
    // Re-sync when selection or filtered events change
    selection();
    filteredEvents();
    let rafId: number | null = null;

    const updateVisibleDay = () => {
      rafId = null;
      lastKnownScrollY = window.scrollY;
      writeCitySnapshot(buildSnapshot(lastKnownScrollY));
      if (!streamRef || window.scrollY < 40) {
        setScrollDayKey(null);
        return;
      }
      const sections = streamRef.querySelectorAll<HTMLElement>('[data-day-key]');
      if (sections.length === 0) {
        setScrollDayKey(null);
        return;
      }
      const threshold = 180;
      let active: string | null = null;
      for (const el of sections) {
        const key = el.dataset.dayKey;
        if (!key) continue;
        if (el.getBoundingClientRect().top <= threshold) {
          active = key;
        } else {
          break;
        }
      }
      setScrollDayKey(active ?? sections[0]?.dataset.dayKey ?? null);
    };

    const onScroll = () => {
      if (rafId !== null) return;
      rafId = window.requestAnimationFrame(updateVisibleDay);
    };

    window.addEventListener('scroll', onScroll, { passive: true });
    onCleanup(() => {
      window.removeEventListener('scroll', onScroll);
      if (rafId !== null) window.cancelAnimationFrame(rafId);
    });
  });

  // Close popovers on outside click / Escape
  createEffect(() => {
    if (!citySwitcherOpen() && !moreKindsOpen()) return;
    const onMouseDown = (e: MouseEvent) => {
      if (switcherRef && !switcherRef.contains(e.target as Node)) {
        setCitySwitcherOpen(false);
      }
      if (moreKindsRef && !moreKindsRef.contains(e.target as Node)) {
        setMoreKindsOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setCitySwitcherOpen(false);
        setMoreKindsOpen(false);
      }
    };
    document.addEventListener('mousedown', onMouseDown);
    document.addEventListener('keydown', onKeyDown);
    onCleanup(() => {
      document.removeEventListener('mousedown', onMouseDown);
      document.removeEventListener('keydown', onKeyDown);
    });
  });

  const allEvents = createMemo(() => cityFeed()?.events ?? []);

  // Kind counts across all city events (or filtered by freeOnly if desired; keep stable counts for tabs)
  const kindBreakdown = createMemo(() => {
    const counts = new Map<string, number>();
    for (const ev of allEvents()) {
      const kind = formatEventKindLabel(ev.event_type);
      if (!kind) continue;
      counts.set(kind, (counts.get(kind) ?? 0) + 1);
    }
    return [...counts.entries()]
      .map(([kind, count]) => ({ kind, count }))
      .sort((a, b) => b.count - a.count || a.kind.localeCompare(b.kind));
  });

  const topKinds = createMemo(() => kindBreakdown().slice(0, TOP_KINDS_LIMIT));
  const extraKinds = createMemo(() => kindBreakdown().slice(TOP_KINDS_LIMIT));

  const familyCount = createMemo(() => {
    const kind = activeKind();
    const free = freeOnly();
    return allEvents().filter(
      (ev) =>
        isEventFamilyFriendly(ev) &&
        (!free || isEventFree(ev)) &&
        (!kind || formatEventKindLabel(ev.event_type) === kind),
    ).length;
  });

  const freeCount = createMemo(() => {
    const kind = activeKind();
    const family = familyOnly();
    return allEvents().filter(
      (ev) =>
        isEventFree(ev) &&
        (!family || isEventFamilyFriendly(ev)) &&
        (!kind || formatEventKindLabel(ev.event_type) === kind),
    ).length;
  });

  const filteredEvents = createMemo(() => {
    const kind = activeKind();
    const family = familyOnly();
    const free = freeOnly();
    return allEvents().filter((ev) => {
      if (family && !isEventFamilyFriendly(ev)) return false;
      if (free && !isEventFree(ev)) return false;
      if (kind && formatEventKindLabel(ev.event_type) !== kind) return false;
      return true;
    });
  });

  const eventsByDay = createMemo(() => indexEventsByDay(filteredEvents()));

  // Non-calendar highlights strip shown above the calendar view so every city feels alive immediately.
  const highlightEvents = createMemo(() => {
    const pool = filteredEvents().filter((ev) => Boolean(ev.poster_url));
    const source = pool.length > 0 ? pool : filteredEvents();
    const picked: typeof source = [];
    const seenIds = new Set<string>();
    const seenVenues = new Set<string>();
    const seenKinds = new Set<string>();
    const maxItems = 6;

    // Pass 1: maximize diversity across venues and event types
    for (const ev of source) {
      if (picked.length >= maxItems) break;
      const venue = (ev.venue_name ?? '').trim().toLowerCase();
      const kind = formatEventKindLabel(ev.event_type) ?? '';
      if (venue && seenVenues.has(venue)) continue;
      if (kind && seenKinds.has(kind)) continue;
      picked.push(ev);
      seenIds.add(ev.poster_id);
      if (venue) seenVenues.add(venue);
      if (kind) seenKinds.add(kind);
    }
    // Pass 2: fill remaining slots with distinct venues
    for (const ev of source) {
      if (picked.length >= maxItems) break;
      if (seenIds.has(ev.poster_id)) continue;
      const venue = (ev.venue_name ?? '').trim().toLowerCase();
      if (venue && seenVenues.has(venue)) continue;
      picked.push(ev);
      seenIds.add(ev.poster_id);
      if (venue) seenVenues.add(venue);
    }
    // Pass 3: top up if a city has few venues
    for (const ev of source) {
      if (picked.length >= maxItems) break;
      if (seenIds.has(ev.poster_id)) continue;
      picked.push(ev);
      seenIds.add(ev.poster_id);
    }
    return picked;
  });

  const countsByDay = createMemo(() => {
    const counts = new Map<string, number>();
    for (const [dayKey, list] of eventsByDay()) {
      counts.set(dayKey, list.length);
    }
    return counts;
  });

  const todayEvents = createMemo(() => eventsByDay().get(todayKey()) ?? []);
  const todayBuckets = createMemo(() => bucketTodayEvents(todayEvents(), todayKey()));
  const tonightCount = createMemo(
    () => todayBuckets().evening.length + todayBuckets().late.length,
  );

  const tomorrowEvents = createMemo(() => eventsByDay().get(tomorrowKey()) ?? []);
  const tomorrowPreviewLimit = () => (isMobile() ? 3 : 5);
  const visibleTomorrowEvents = createMemo(() =>
    tomorrowExpanded()
      ? tomorrowEvents()
      : tomorrowEvents().slice(0, tomorrowPreviewLimit()),
  );
  const remainingTomorrowCount = createMemo(() =>
    Math.max(0, tomorrowEvents().length - tomorrowPreviewLimit()),
  );

  const weekendEventsByDay = createMemo(() =>
    weekendKeys().map((dayKey) => ({
      dayKey,
      events: eventsByDay().get(dayKey) ?? [],
    })),
  );
  const weekendCount = createMemo(() =>
    weekendEventsByDay().reduce((sum, d) => sum + d.events.length, 0),
  );

  const visibleWeeks = createMemo(() =>
    Array.from({ length: visibleWeekCount() }, (_, offset) => {
      const range = getWeekRangeFromOffset(todayKey(), offset);
      const days = range.dayKeys.map((dayKey) => ({
        dayKey,
        events: eventsByDay().get(dayKey) ?? [],
      }));
      const total = days.reduce((sum, d) => sum + d.events.length, 0);
      return { offset, ...range, days, total };
    }),
  );

  const nextWeekKeys = createMemo(() => visibleWeeks()[0]?.dayKeys ?? []);
  const nextWeekCount = createMemo(() => visibleWeeks()[0]?.total ?? 0);

  const followingWeekPreview = createMemo(() => {
    const range = getWeekRangeFromOffset(todayKey(), visibleWeekCount());
    const count = range.dayKeys.reduce(
      (sum, dayKey) => sum + (countsByDay().get(dayKey) ?? 0),
      0,
    );
    return { ...range, count };
  });

  // Continuous stream starting from a chosen calendar day, weekend, or later month
  const continuationStream = createMemo(() => {
    const sel = selection();
    if (sel.kind !== 'day' && sel.kind !== 'weekend' && sel.kind !== 'month') {
      return null;
    }

    const startKey =
      sel.kind === 'day'
        ? sel.dayKey
        : sel.kind === 'weekend'
          ? (weekendKeys()[0] ?? todayKey())
          : `${sel.monthKey.replace(/\+$/, '')}-01`;

    const map = eventsByDay();
    const upcomingWithEvents = [...map.keys()]
      .filter((k) => k >= startKey && (map.get(k)?.length ?? 0) > 0)
      .sort();

    const orderedKeys: string[] = [];
    if (sel.kind === 'day' && upcomingWithEvents.length > 0 && !map.has(sel.dayKey)) {
      orderedKeys.push(sel.dayKey);
    }
    for (const k of upcomingWithEvents) {
      if (!orderedKeys.includes(k)) orderedKeys.push(k);
    }

    const limit = continuationDayLimit();
    const visibleKeys = orderedKeys.slice(0, limit);
    const remainingKeys = orderedKeys.slice(limit);
    const remainingEvents = remainingKeys.reduce(
      (sum, k) => sum + (map.get(k)?.length ?? 0),
      0,
    );

    return {
      startKey,
      days: visibleKeys.map((dayKey) => ({
        dayKey,
        events: map.get(dayKey) ?? [],
      })),
      remainingDays: remainingKeys.length,
      remainingEvents,
    };
  });

  const selectionHasMatches = (sel: CalendarSelection) => {
    const byDay = eventsByDay();
    if (sel.kind === 'today') return todayEvents().length > 0;
    if (sel.kind === 'tomorrow') return tomorrowEvents().length > 0;
    if (sel.kind === 'weekend') return weekendCount() > 0;
    if (sel.kind === 'next-week') return nextWeekCount() > 0;
    if (sel.kind === 'day') return (byDay.get(sel.dayKey)?.length ?? 0) > 0;
    if (sel.kind === 'month') {
      const prefix = sel.monthKey.replace(/\+$/, '');
      return [...byDay.keys()].some((k) =>
        sel.monthKey.endsWith('+') ? k >= prefix : k.startsWith(prefix),
      );
    }
    return false;
  };

  const syncDateParam = (next: CalendarSelection) => {
    setSearchParams({ date: toDateParam(next) }, { replace: true });
  };

  const reconcileSelectionAfterFilter = () => {
    setScrollDayKey(null);
    setContinuationDayLimit(CONTINUATION_PAGE_DAYS);

    // If an earlier filter auto-refocused away from the user's chosen date, restore it once it has matches again.
    const saved = preAutoRefocusSelection();
    if (saved && selectionHasMatches(saved)) {
      setSelection(saved);
      syncDateParam(saved);
      setPreAutoRefocusSelection(null);
      return;
    }

    const current = selection();
    if (selectionHasMatches(current)) return;

    const byDay = eventsByDay();
    const firstUpcomingDay = [...byDay.keys()]
      .filter((dayKey) => dayKey >= todayKey() && (byDay.get(dayKey)?.length ?? 0) > 0)
      .sort()[0];
    if (!firstUpcomingDay) return;

    if (!preAutoRefocusSelection()) {
      setPreAutoRefocusSelection(current);
    }
    const next: CalendarSelection =
      firstUpcomingDay === todayKey()
        ? { kind: 'today' }
        : { kind: 'day', dayKey: firstUpcomingDay };
    setSelection(next);
    syncDateParam(next);
  };

  // Auto-refocus on initial load when URL has ?family=1 / ?free=1 and no explicit ?date=
  createEffect(
    on(cityFeed, (feed) => {
      if (!feed || searchParams.date) return;
      if (!familyOnly() && !freeOnly()) return;
      reconcileSelectionAfterFilter();
    }),
  );

  const toggleFamilyOnly = () => {
    setFamilyOnly((prev) => !prev);
    reconcileSelectionAfterFilter();
  };

  const toggleFreeOnly = () => {
    setFreeOnly((prev) => !prev);
    reconcileSelectionAfterFilter();
  };

  const selectKind = (next: string | null) => {
    setActiveKind(next);
    reconcileSelectionAfterFilter();
  };

  const handleSelectDate = (next: CalendarSelection) => {
    setPreAutoRefocusSelection(null);
    setScrollDayKey(null);
    setContinuationDayLimit(CONTINUATION_PAGE_DAYS);
    setSelection(next);
    setMobileCalendarOpen(false);
    syncDateParam(next);

    if (next.kind === 'today') {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } else if (next.kind === 'tomorrow') {
      window.requestAnimationFrame(() =>
        document.getElementById('section-tomorrow')?.scrollIntoView({ behavior: 'smooth' }),
      );
    } else if (next.kind === 'next-week') {
      window.requestAnimationFrame(() =>
        document.getElementById('section-next-week')?.scrollIntoView({ behavior: 'smooth' }),
      );
    } else {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  };

  const activeMobileShortcut = createMemo<CalendarSelection['kind'] | null>(() => {
    const scrolled = scrollDayKey();
    if (scrolled) {
      if (scrolled === todayKey()) return 'today';
      if (scrolled === tomorrowKey()) return 'tomorrow';
      if (weekendKeys().includes(scrolled)) return 'weekend';
      return 'day';
    }
    return selection().kind;
  });

  // City switcher matches
  const switcherCities = createMemo(() => {
    const all = (catalog.error ? undefined : catalog())?.cities ?? [];
    const q = citySwitcherQuery().trim().toLowerCase();
    const list = q
      ? all.filter(
          (c) =>
            c.city.toLowerCase().includes(q) ||
            c.country.toLowerCase().includes(q),
        )
      : all;
    return [...list]
      .sort((a, b) => b.upcoming_count - a.upcoming_count || a.city.localeCompare(b.city))
      .slice(0, 12);
  });

  const timezoneNote = createMemo(() => {
    const country = cityFeed()?.country;
    if (country && /^netherlands$/i.test(country)) {
      return 'All times are Dutch local time';
    }
    const city = cityFeed()?.city;
    return city ? `Times are local to ${city}` : 'Times are local to each city';
  });

  const toggleWeekDay = (dayKey: string) => {
    setExpandedWeekDays((prev) => ({ ...prev, [dayKey]: !prev[dayKey] }));
  };

  return (
    <div class="catalog-page">
      <Header />

      <main class="city-main">
        {/* Breadcrumb + City switcher */}
        <nav class="city-breadcrumb" aria-label="City navigation">
          <A href="/" class="city-breadcrumb-link catalog-desktop-only">
            All countries
          </A>
          <Show when={cityFeed()?.country}>
            {(country) => (
              <A
                href={`/?country=${encodeURIComponent(country())}#directory`}
                class="city-breadcrumb-link"
              >
                {country()}
              </A>
            )}
          </Show>

          <div class="city-switcher-wrap" ref={switcherRef}>
            <button
              type="button"
              class="city-switcher-btn ink-box"
              aria-expanded={citySwitcherOpen()}
              aria-haspopup="listbox"
              onClick={() => {
                setCitySwitcherOpen((o) => !o);
                setCitySwitcherQuery('');
              }}
            >
              <span>{cityName()}</span>
              <ChevronDownIcon rotated={citySwitcherOpen()} />
            </button>

            <Show when={citySwitcherOpen()}>
              <div class="city-switcher-popover" role="dialog" aria-label="Switch city">
                <input
                  type="text"
                  class="city-switcher-input"
                  placeholder="Pick a city"
                  aria-label="Filter cities"
                  value={citySwitcherQuery()}
                  onInput={(e) => setCitySwitcherQuery(e.currentTarget.value)}
                />
                <div class="city-switcher-list" role="listbox">
                  <For each={switcherCities()}>
                    {(city) => (
                      <button
                        type="button"
                        role="option"
                        aria-selected={city.slug === params.citySlug}
                        class="city-switcher-option"
                        classList={{
                          'city-switcher-option--current': city.slug === params.citySlug,
                        }}
                        onClick={() => {
                          setCitySwitcherOpen(false);
                          navigate(`/cities/${city.slug}`);
                        }}
                      >
                        <span class="city-switcher-option-name">{city.city}</span>
                        <span class="city-switcher-option-count catalog-tabular">
                          {formatNumber(city.upcoming_count)}
                        </span>
                      </button>
                    )}
                  </For>
                </div>
              </div>
            </Show>
          </div>
        </nav>

        {/* City heading */}
        <header class="city-heading-row">
          <div class="city-heading-title">
            <h1 class="catalog-page-title">{cityName()}</h1>
            <Show when={landmarkFor(params.citySlug)} keyed>
              {(name) => <InkVignette name={name} still class="city-landmark" />}
            </Show>
          </div>
          <Show when={cityFeed()}>
            {(data) => (
              <p class="city-heading-meta">
                <span class="city-heading-meta-strong">
                  {formatCount(data().total_upcoming, 'upcoming event')}
                </span>{' '}
                at {formatCount(data().venue_count, 'venue')}
              </p>
            )}
          </Show>
        </header>

        <Show when={cityData.error}>
          <div class="catalog-error-banner" role="alert">
            <Show
              when={isUnknownCity()}
              fallback={
                <>
                  <p>Couldn’t load this city just now.</p>
                  <button
                    type="button"
                    class="catalog-retry-btn"
                    onClick={() => refetchCity()}
                  >
                    Try again
                  </button>
                </>
              }
            >
              <p>Nothing listed for this city yet.</p>
              <A href="/" class="catalog-retry-btn">
                See all cities
              </A>
            </Show>
          </div>
        </Show>

        <Show when={!cityData.error && highlightEvents().length > 0}>
          <section class="city-highlights ink-rule ink-rule--bottom" aria-label={`What's happening in ${cityName()}`}>
            <div class="city-highlights-head">
              <h2 class="city-highlights-title">What’s happening in {cityName()}</h2>
              <a href="#section-today" class="city-highlights-jump">
                Browse calendar ↓
              </a>
            </div>
            <div class="city-highlights-grid">
              <For each={highlightEvents()}>
                {(ev) => {
                  const kind = () => formatEventKindLabel(ev.event_type);
                  const price = () => formatEventRowPrice(ev.pricing);
                  return (
                    <A href={createEventPath(ev)} class="city-highlight-card">
                      <div class="city-highlight-poster-wrap">
                        <CatalogPoster src={ev.poster_url} class="city-highlight-poster" />
                      </div>
                      <div class="city-highlight-body">
                        <span class="city-highlight-title">{ev.title}</span>
                        <span class="city-highlight-meta">
                          <Show when={kind()}>
                            <span>{kind()}</span>
                          </Show>
                          <Show when={ev.venue_name}>
                            <span>{ev.venue_name}</span>
                          </Show>
                        </span>
                        <Show when={price().text}>
                          <span class="city-highlight-price catalog-tabular">
                            {price().text}
                          </span>
                        </Show>
                      </div>
                    </A>
                  );
                }}
              </For>
            </div>
          </section>
        </Show>

        <Show when={!cityData.error}>
          {/* Mobile sticky date strip */}
          <div class="city-mobile-dates-strip ink-rule ink-rule--bottom catalog-mobile-only" role="navigation" aria-label="Date shortcuts">
            <button
              type="button"
              class="city-mobile-date-tab"
              classList={{ 'city-mobile-date-tab--active': activeMobileShortcut() === 'today' }}
              onClick={() => handleSelectDate({ kind: 'today' })}
            >
              <span class="city-mobile-date-label">Tonight</span>
              <span class="city-mobile-date-count catalog-tabular">
                {formatNumber(tonightCount())}
              </span>
            </button>
            <button
              type="button"
              class="city-mobile-date-tab"
              classList={{ 'city-mobile-date-tab--active': activeMobileShortcut() === 'tomorrow' }}
              onClick={() => handleSelectDate({ kind: 'tomorrow' })}
            >
              <span class="city-mobile-date-label">Tomorrow</span>
              <span class="city-mobile-date-count catalog-tabular">
                {formatNumber(tomorrowEvents().length)}
              </span>
            </button>
            <button
              type="button"
              class="city-mobile-date-tab"
              classList={{ 'city-mobile-date-tab--active': activeMobileShortcut() === 'weekend' }}
              onClick={() => handleSelectDate({ kind: 'weekend' })}
            >
              <span class="city-mobile-date-label">Weekend</span>
              <span class="city-mobile-date-count catalog-tabular">
                {formatNumber(weekendCount())}
              </span>
            </button>
            <button
              type="button"
              class="city-mobile-date-tab"
              classList={{
                'city-mobile-date-tab--active':
                  activeMobileShortcut() === 'day' || activeMobileShortcut() === 'month',
              }}
              onClick={() => setMobileCalendarOpen(true)}
            >
              <span class="city-mobile-date-label">Calendar</span>
              <ChevronDownIcon />
            </button>
          </div>

          {/* Filter bar — priority toggles (Family friendly, Free), then kind tabs */}
          <div class="city-filter-bar">
            <div class="city-priority-filters" role="group" aria-label="Quick filters">
              <button
                type="button"
                aria-pressed={familyOnly()}
                class="city-priority-filter city-priority-filter--primary ink-box"
                classList={{ 'city-priority-filter--active': familyOnly() }}
                onClick={toggleFamilyOnly}
              >
                <Show when={familyOnly()}>
                  <span class="city-priority-check" aria-hidden="true" />
                </Show>
                <span>Family friendly</span>
                <span class="city-priority-count catalog-tabular">
                  {formatNumber(familyCount())}
                </span>
              </button>

              <button
                type="button"
                aria-pressed={freeOnly()}
                class="city-priority-filter city-priority-filter--secondary"
                classList={{ 'city-priority-filter--active': freeOnly() }}
                onClick={toggleFreeOnly}
              >
                <Show when={freeOnly()}>
                  <span class="city-priority-check" aria-hidden="true" />
                </Show>
                <span>Free</span>
                <span class="city-priority-count catalog-tabular">
                  {formatNumber(freeCount())}
                </span>
              </button>
            </div>

            <span class="city-filter-divider" aria-hidden="true" />

            <div class="city-kind-tabs" role="tablist" aria-label="Kind of event">
              <button
                type="button"
                role="tab"
                aria-selected={activeKind() === null}
                class="city-kind-tab"
                classList={{ 'city-kind-tab--active': activeKind() === null }}
                onClick={() => selectKind(null)}
              >
                <span>Everything</span>
                <span class="city-kind-count catalog-tabular catalog-desktop-only">
                  {formatNumber(allEvents().length)}
                </span>
              </button>

              <For each={topKinds()}>
                {(item) => (
                  <button
                    type="button"
                    role="tab"
                    aria-selected={activeKind() === item.kind}
                    class="city-kind-tab"
                    classList={{ 'city-kind-tab--active': activeKind() === item.kind }}
                    onClick={() =>
                      selectKind(activeKind() === item.kind ? null : item.kind)
                    }
                  >
                    <span>{item.kind}</span>
                    <span class="city-kind-count catalog-tabular">
                      {formatNumber(item.count)}
                    </span>
                  </button>
                )}
              </For>

              <Show when={extraKinds().length > 0}>
                <div class="city-more-kinds-wrap catalog-desktop-only" ref={moreKindsRef}>
                  <button
                    type="button"
                    class="city-kind-tab"
                    classList={{
                      'city-kind-tab--active': extraKinds().some(
                        (k) => k.kind === activeKind(),
                      ),
                    }}
                    aria-expanded={moreKindsOpen()}
                    onClick={() => setMoreKindsOpen((o) => !o)}
                  >
                    <span>More kinds</span>
                    <ChevronDownIcon rotated={moreKindsOpen()} />
                  </button>

                  <Show when={moreKindsOpen()}>
                    <div class="city-more-kinds-popover" role="menu">
                      <For each={extraKinds()}>
                        {(item) => (
                          <button
                            type="button"
                            role="menuitem"
                            class="city-switcher-option"
                            classList={{
                              'city-switcher-option--current': activeKind() === item.kind,
                            }}
                            onClick={() => {
                              selectKind(item.kind);
                              setMoreKindsOpen(false);
                            }}
                          >
                            <span>{item.kind}</span>
                            <span class="city-switcher-option-count catalog-tabular">
                              {formatNumber(item.count)}
                            </span>
                          </button>
                        )}
                      </For>
                    </div>
                  </Show>
                </div>
              </Show>
            </div>
          </div>

          {/* Two-column Desktop body (Calendar rail + Event stream) */}
          <div class="city-body">
            <div class="city-calendar-col catalog-desktop-only">
              <InkVignette name="perch" class="city-calendar-cat" />
              <CalendarRail
                todayKey={todayKey()}
                tomorrowKey={tomorrowKey()}
                weekendKeys={weekendKeys()}
                nextWeekKeys={nextWeekKeys()}
                selection={selection()}
                activeDayKey={scrollDayKey()}
                countsByDay={countsByDay()}
                todayCount={todayEvents().length}
                tomorrowCount={tomorrowEvents().length}
                weekendCount={weekendCount()}
                nextWeekCount={nextWeekCount()}
                onSelect={handleSelectDate}
              />
            </div>

            <div class="city-stream" ref={streamRef}>
              <Show
                when={continuationStream()}
                fallback={
                  <>
                    {/* Today / Tonight */}
                    <section
                      id="section-today"
                      class="city-stream-section"
                      data-day-key={todayKey()}
                    >
                      <div class="city-stream-day-head ink-rule ink-rule--pulse">
                        <h2 class="city-stream-heading">
                          <span class="catalog-desktop-only">
                            Today{' '}
                            <span class="city-stream-heading-light">
                              {formatLongDayHeading(todayKey())}
                            </span>
                          </span>
                          <span class="catalog-mobile-only">
                            Tonight{' '}
                            <span class="city-stream-heading-light">
                              {formatShortDayHeading(todayKey())}
                            </span>
                          </span>
                        </h2>
                        <p class="city-stream-count catalog-desktop-only">
                          {formatCount(todayEvents().length, 'event')}
                        </p>
                        <p class="city-stream-count catalog-mobile-only">
                          {formatNumber(tonightCount())} of today’s{' '}
                          {formatCount(todayEvents().length, 'event')}
                        </p>
                      </div>

                      <Show when={todayBuckets().before18.length > 0}>
                        <button
                          type="button"
                          class="city-accordion-row"
                          aria-expanded={before18Open()}
                          onClick={() => setBefore18Open((o) => !o)}
                        >
                          <span class="city-accordion-label">
                            <span class="catalog-desktop-only">Before 18:00</span>
                            <span class="catalog-mobile-only">Earlier today</span>
                          </span>
                          <span class="city-accordion-count">
                            {formatCount(todayBuckets().before18.length, 'event')}
                          </span>
                          <ChevronDownIcon rotated={before18Open()} />
                        </button>

                        <Show when={before18Open()}>
                          <div class="city-event-list">
                            <For each={todayBuckets().before18}>
                              {(event) => <CatalogEventRow event={event} dayKey={todayKey()} />}
                            </For>
                          </div>
                        </Show>
                      </Show>

                      <Show when={todayBuckets().evening.length > 0}>
                        <div class="city-period-head ink-rule ink-rule--bottom ink-rule--fine">
                          <h3 class="city-period-title">
                            Evening, from 18:00
                            <InkVignette name="lamp" still class="city-period-art" />
                          </h3>
                          <span class="city-period-count">
                            {formatCount(todayBuckets().evening.length, 'event')}
                          </span>
                        </div>
                        <div class="city-event-list">
                          <For each={todayBuckets().evening}>
                            {(event) => <CatalogEventRow event={event} dayKey={todayKey()} />}
                          </For>
                        </div>
                      </Show>

                      <Show when={todayBuckets().late.length > 0}>
                        <div class="city-period-head ink-rule ink-rule--bottom ink-rule--fine">
                          <h3 class="city-period-title">
                            Late, from 21:00
                            <InkVignette name="crescent" still class="city-period-art" />
                          </h3>
                          <span class="city-period-count">
                            {formatCount(todayBuckets().late.length, 'event')}
                          </span>
                        </div>
                        <div class="city-event-list">
                          <For each={todayBuckets().late}>
                            {(event) => <CatalogEventRow event={event} dayKey={todayKey()} />}
                          </For>
                        </div>
                      </Show>

                      <Show when={Boolean(cityFeed()) && todayEvents().length === 0}>
                        <InkVignette name="stage" class="city-empty-art" />
                        <p class="city-empty-note">Quiet day here. Try loosening a filter.</p>
                      </Show>
                    </section>

                    {/* Tomorrow */}
                    <section
                      id="section-tomorrow"
                      class="city-stream-section city-stream-section--spaced"
                      data-day-key={tomorrowKey()}
                    >
                      <div class="city-stream-day-head city-stream-day-head--ruled ink-rule">
                        <h2 class="city-stream-heading">
                          Tomorrow{' '}
                          <span class="city-stream-heading-light catalog-desktop-only">
                            {formatLongDayHeading(tomorrowKey())}
                          </span>
                          <span class="city-stream-heading-light catalog-mobile-only">
                            {formatShortDayHeading(tomorrowKey())}
                          </span>
                        </h2>
                        <p class="city-stream-count">
                          {formatCount(tomorrowEvents().length, 'event')}
                        </p>
                      </div>

                      <Show
                        when={visibleTomorrowEvents().length > 0}
                        fallback={
                          <p class="city-empty-note">
                            Quiet tomorrow with these filters.
                          </p>
                        }
                      >
                        <div class="city-event-list">
                          <For each={visibleTomorrowEvents()}>
                            {(event) => (
                              <CatalogEventRow event={event} dayKey={tomorrowKey()} />
                            )}
                          </For>
                        </div>

                        <Show when={!tomorrowExpanded() && remainingTomorrowCount() > 0}>
                          <button
                            type="button"
                            class="city-expand-row"
                            onClick={() => setTomorrowExpanded(true)}
                          >
                            <span class="catalog-desktop-only">
                              Show the other {formatCount(remainingTomorrowCount(), 'event')} tomorrow
                            </span>
                            <span class="catalog-mobile-only">
                              Show the other {formatCount(remainingTomorrowCount(), 'event')}
                            </span>
                            <ChevronDownIcon />
                          </button>
                        </Show>
                      </Show>
                    </section>

                    {/* Next week (+ expandable following weeks) */}
                    <section id="section-next-week" class="city-stream-section city-stream-section--spaced">
                      <For each={visibleWeeks().filter((week) => week.total > 0)}>
                        {(week) => (
                          <div class="city-week-block">
                            <div class="city-stream-day-head city-stream-day-head--ruled ink-rule">
                              <h2 class="city-stream-heading">
                                <Show
                                  when={week.offset === 0}
                                  fallback={
                                    <>
                                      <span class="catalog-desktop-only">
                                        {formatWeekRangeLabel(week.startKey, week.endKey, false)}
                                      </span>
                                      <span class="catalog-mobile-only">
                                        {formatWeekRangeLabel(week.startKey, week.endKey, true)}
                                      </span>
                                    </>
                                  }
                                >
                                  Next week{' '}
                                  <span class="city-stream-heading-light catalog-desktop-only">
                                    {formatWeekRangeLabel(week.startKey, week.endKey, false)}
                                  </span>
                                  <span class="city-stream-heading-light catalog-mobile-only">
                                    {formatWeekRangeLabel(week.startKey, week.endKey, true)}
                                  </span>
                                </Show>
                              </h2>
                              <p class="city-stream-count">
                                {formatCount(week.total, 'event')}
                              </p>
                            </div>

                            <div class="city-week-days">
                              <For each={week.days.filter((day) => day.events.length > 0)}>
                                {(day) => {
                                  const isOpen = () => !!expandedWeekDays()[day.dayKey];
                                  return (
                                    <div
                                      class="city-week-day-group"
                                      data-day-key={day.dayKey}
                                    >
                                      <button
                                        type="button"
                                        class="city-week-day-row"
                                        aria-expanded={isOpen()}
                                        onClick={() => toggleWeekDay(day.dayKey)}
                                      >
                                        <span class="city-week-day-label">
                                          {getWeekdayName(day.dayKey, false)}{' '}
                                          <span class="city-stream-heading-light catalog-desktop-only">
                                            {formatDayMonth(day.dayKey, false)}
                                          </span>
                                          <span class="city-stream-heading-light catalog-mobile-only">
                                            {formatDayMonth(day.dayKey, true)}
                                          </span>
                                        </span>
                                        <span class="city-week-day-count catalog-tabular">
                                          {formatNumber(day.events.length)}
                                        </span>
                                        <ChevronDownIcon rotated={isOpen()} />
                                      </button>

                                      <Show when={isOpen()}>
                                        <div class="city-event-list">
                                          <Show
                                            when={day.events.length > 0}
                                            fallback={
                                              <p class="city-empty-note">Quiet day here.</p>
                                            }
                                          >
                                            <For each={day.events}>
                                              {(event) => (
                                                <CatalogEventRow
                                                  event={event}
                                                  dayKey={day.dayKey}
                                                />
                                              )}
                                            </For>
                                          </Show>
                                        </div>
                                      </Show>
                                    </div>
                                  );
                                }}
                              </For>
                            </div>
                          </div>
                        )}
                      </For>

                      <button
                        type="button"
                        class="city-show-next-week-btn"
                        onClick={() => setVisibleWeekCount((c) => c + 1)}
                      >
                        <span class="city-show-next-week-label">
                          <span class="catalog-desktop-only">
                            Show{' '}
                            {formatWeekRangeLabel(
                              followingWeekPreview().startKey,
                              followingWeekPreview().endKey,
                              false,
                            )}
                          </span>
                          <span class="catalog-mobile-only">
                            Show{' '}
                            {formatWeekRangeLabel(
                              followingWeekPreview().startKey,
                              followingWeekPreview().endKey,
                              true,
                            )}
                          </span>
                        </span>
                        <span class="city-show-next-week-count">
                          {formatCount(followingWeekPreview().count, 'event')}
                        </span>
                      </button>
                    </section>
                  </>
                }
              >
                {(stream) => (
                  <div class="city-continuation-stream">
                    <div class="city-focused-bar">
                      <button
                        type="button"
                        class="city-back-today-btn"
                        onClick={() => handleSelectDate({ kind: 'today' })}
                      >
                        Back to today
                      </button>
                    </div>

                    <Show
                      when={stream().days.length > 0}
                      fallback={
                        <Show when={Boolean(cityFeed())}>
                          <InkVignette name="stage" class="city-empty-art" />
                          <p class="city-empty-note">
                            Nothing upcoming with these filters.
                          </p>
                        </Show>
                      }
                    >
                      <For each={stream().days}>
                        {(dayGroup, idx) => (
                          <section
                            class="city-stream-section"
                            classList={{ 'city-stream-section--spaced': idx() > 0 }}
                            data-day-key={dayGroup.dayKey}
                          >
                            <div
                              class="city-stream-day-head city-stream-day-head--ruled ink-rule"
                              classList={{ 'ink-rule--pulse': idx() === 0 }}
                            >
                              <h2 class="city-stream-heading">
                                <Show
                                  when={dayGroup.dayKey === tomorrowKey()}
                                  fallback={
                                    <>
                                      {getWeekdayName(dayGroup.dayKey, false)}{' '}
                                      <span class="city-stream-heading-light catalog-desktop-only">
                                        {formatDayMonth(dayGroup.dayKey, false)}
                                      </span>
                                      <span class="city-stream-heading-light catalog-mobile-only">
                                        {formatDayMonth(dayGroup.dayKey, true)}
                                      </span>
                                    </>
                                  }
                                >
                                  Tomorrow{' '}
                                  <span class="city-stream-heading-light catalog-desktop-only">
                                    {formatLongDayHeading(dayGroup.dayKey)}
                                  </span>
                                  <span class="city-stream-heading-light catalog-mobile-only">
                                    {formatShortDayHeading(dayGroup.dayKey)}
                                  </span>
                                </Show>
                              </h2>
                              <p class="city-stream-count">
                                {formatCount(dayGroup.events.length, 'event')}
                              </p>
                            </div>

                            <Show
                              when={dayGroup.events.length > 0}
                              fallback={
                                <p class="city-empty-note">
                                  Quiet day here.
                                </p>
                              }
                            >
                              <div class="city-event-list">
                                <For each={dayGroup.events}>
                                  {(event) => (
                                    <CatalogEventRow
                                      event={event}
                                      dayKey={dayGroup.dayKey}
                                    />
                                  )}
                                </For>
                              </div>
                            </Show>
                          </section>
                        )}
                      </For>

                      <Show when={stream().remainingDays > 0}>
                        <button
                          type="button"
                          class="city-show-next-week-btn"
                          onClick={() =>
                            setContinuationDayLimit((n) => n + CONTINUATION_PAGE_DAYS)
                          }
                        >
                          <span class="city-show-next-week-label">
                            Show more days
                          </span>
                          <span class="city-show-next-week-count">
                            {formatCount(stream().remainingEvents, 'event')} across{' '}
                            {formatCount(stream().remainingDays, 'day')}
                          </span>
                        </button>
                      </Show>
                    </Show>
                  </div>
                )}
              </Show>
            </div>
          </div>
        </Show>
      </main>

      {/* Mobile Calendar Modal */}
      <ModalShell
        open={mobileCalendarOpen()}
        onOpenChange={setMobileCalendarOpen}
        contentClass="modal-content city-mobile-calendar-modal"
      >
        <div class="city-mobile-calendar-header">
          <h2 class="city-mobile-calendar-title">Calendar</h2>
          <button
            type="button"
            class="city-mobile-calendar-close"
            aria-label="Close calendar"
            onClick={() => setMobileCalendarOpen(false)}
          >
            Close
          </button>
        </div>
        <CalendarRail
          todayKey={todayKey()}
          tomorrowKey={tomorrowKey()}
          weekendKeys={weekendKeys()}
          nextWeekKeys={nextWeekKeys()}
          selection={selection()}
          activeDayKey={scrollDayKey()}
          countsByDay={countsByDay()}
          todayCount={todayEvents().length}
          tomorrowCount={tomorrowEvents().length}
          weekendCount={weekendCount()}
          nextWeekCount={nextWeekCount()}
          onSelect={handleSelectDate}
        />
      </ModalShell>

      <Footer
        cityName={cityFeed()?.city}
        citySlug={cityFeed()?.slug}
        timezoneNote={timezoneNote()}
      />
    </div>
  );
}
