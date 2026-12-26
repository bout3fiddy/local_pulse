import {
  For,
  Show,
  createEffect,
  createMemo,
  createResource,
  createSignal,
  onCleanup,
} from 'solid-js';
import { A, useNavigate, useParams, useSearchParams } from '@solidjs/router';
import { Header, Footer } from '@/components/layout';
import ModalShell from '@/design-system/primitives/ModalShell';
import { useMobile } from '@/design-system';
import { fetchCatalog, fetchCityCatalog } from '@/lib/api/catalog';
import { ApiError } from '@/lib/api/client';
import { usePageTitle } from '@/hooks/usePageTitle';
import InkVignette from '@/components/ui/InkVignette';
import { landmarkFor } from '@/lib/ink/landmarks';
import CalendarRail, { type CalendarSelection } from './CalendarRail';
import CatalogEventRow from './CatalogEventRow';
import ChevronDownIcon from './ChevronDownIcon';
import {
  addDaysToKey,
  bucketTodayEvents,
  formatCount,
  formatDayMonth,
  formatEventKindLabel,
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
  parseDayKey,
} from './catalogTimeUtils';

const TOP_KINDS_LIMIT = 6;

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
    fetchCityCatalog,
  );
  const [catalog] = createResource(fetchCatalog);

  // Reading a failed resource throws and would replace the page with the app-level
  // error screen, so every read goes through this guard.
  const cityFeed = () => (cityData.error ? undefined : cityData());
  const cityName = () => cityFeed()?.city ?? formatSlugAsName(params.citySlug);
  const isUnknownCity = () =>
    cityData.error instanceof ApiError && cityData.error.status === 404;

  usePageTitle(() => cityName());

  // Filters & interactive state
  const [activeKind, setActiveKind] = createSignal<string | null>(null);
  const [familyOnly, setFamilyOnly] = createSignal(
    searchParams.family === '1' || searchParams.family === 'true',
  );
  const [freeOnly, setFreeOnly] = createSignal(
    searchParams.free === '1' || searchParams.free === 'true',
  );
  const [selection, setSelection] = createSignal<CalendarSelection>(
    parseDateParam(searchParams.date, todayKey()),
  );
  const [before18Open, setBefore18Open] = createSignal(false);
  const [tomorrowExpanded, setTomorrowExpanded] = createSignal(false);
  const [expandedWeekDays, setExpandedWeekDays] = createSignal<Record<string, boolean>>({});
  const [visibleWeekCount, setVisibleWeekCount] = createSignal(1);

  // Popovers & mobile calendar sheet
  const [citySwitcherOpen, setCitySwitcherOpen] = createSignal(false);
  const [citySwitcherQuery, setCitySwitcherQuery] = createSignal('');
  const [moreKindsOpen, setMoreKindsOpen] = createSignal(false);
  const [mobileCalendarOpen, setMobileCalendarOpen] = createSignal(false);

  let switcherRef: HTMLDivElement | undefined;
  let moreKindsRef: HTMLDivElement | undefined;

  // Reset per-city state when navigating to a different city
  createEffect(() => {
    const _slug = params.citySlug;
    void _slug;
    setActiveKind(null);
    setFreeOnly(false);
    setBefore18Open(false);
    setTomorrowExpanded(false);
    setExpandedWeekDays({});
    setVisibleWeekCount(1);
    setSelection(parseDateParam(searchParams.date, todayKey()));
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

  const nextWeekCount = createMemo(() => visibleWeeks()[0]?.total ?? 0);

  const followingWeekPreview = createMemo(() => {
    const range = getWeekRangeFromOffset(todayKey(), visibleWeekCount());
    const count = range.dayKeys.reduce(
      (sum, dayKey) => sum + (countsByDay().get(dayKey) ?? 0),
      0,
    );
    return { ...range, count };
  });

  // Focused view days when a single day, weekend, or later month is chosen
  const focusedDayGroups = createMemo(() => {
    const sel = selection();
    if (sel.kind === 'day') {
      return [{ dayKey: sel.dayKey, events: eventsByDay().get(sel.dayKey) ?? [] }];
    }
    if (sel.kind === 'weekend') {
      return weekendEventsByDay();
    }
    if (sel.kind === 'month') {
      const map = eventsByDay();
      const matchingKeys = [...map.keys()]
        .filter((k) => {
          if (sel.isOverflow) {
            const threshold = sel.monthKey.replace(/\+$/, '');
            return k.slice(0, 7) >= threshold;
          }
          return k.startsWith(sel.monthKey);
        })
        .sort();
      return matchingKeys.map((dayKey) => ({
        dayKey,
        events: map.get(dayKey) ?? [],
      }));
    }
    return null;
  });

  const refocusToFirstUpcomingIfEmpty = () => {
    const sel = selection();
    const byDay = eventsByDay();
    const hasMatchesInSelection = () => {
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
    if (hasMatchesInSelection()) return;

    const firstUpcomingDay = [...byDay.keys()]
      .filter((dayKey) => dayKey >= todayKey() && (byDay.get(dayKey)?.length ?? 0) > 0)
      .sort()[0];
    if (!firstUpcomingDay) return;

    setSelection({ kind: 'day', dayKey: firstUpcomingDay });
    setSearchParams({ date: firstUpcomingDay }, { replace: true });
  };

  // Auto-refocus on initial load when URL has ?family=1 / ?free=1 and no explicit ?date=
  createEffect(() => {
    if (!cityFeed()) return;
    if (searchParams.date) return;
    if (!familyOnly() && !freeOnly()) return;
    refocusToFirstUpcomingIfEmpty();
  });

  const toggleFamilyOnly = () => {
    setFamilyOnly((prev) => !prev);
    refocusToFirstUpcomingIfEmpty();
  };

  const toggleFreeOnly = () => {
    setFreeOnly((prev) => !prev);
    refocusToFirstUpcomingIfEmpty();
  };

  const selectKind = (next: string | null) => {
    setActiveKind(next);
    refocusToFirstUpcomingIfEmpty();
  };

  const handleSelectDate = (next: CalendarSelection) => {
    setSelection(next);
    setMobileCalendarOpen(false);

    if (next.kind === 'today') {
      setSearchParams({ date: undefined }, { replace: true });
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } else if (next.kind === 'tomorrow') {
      setSearchParams({ date: 'tomorrow' }, { replace: true });
      document.getElementById('section-tomorrow')?.scrollIntoView({ behavior: 'smooth' });
    } else if (next.kind === 'next-week') {
      setSearchParams({ date: 'next-week' }, { replace: true });
      document.getElementById('section-next-week')?.scrollIntoView({ behavior: 'smooth' });
    } else if (next.kind === 'weekend') {
      setSearchParams({ date: 'weekend' }, { replace: true });
    } else if (next.kind === 'day') {
      setSearchParams({ date: next.dayKey }, { replace: true });
    } else if (next.kind === 'month') {
      setSearchParams({ date: next.monthKey.replace(/\+$/, '') }, { replace: true });
    }
  };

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

  const focusedHeading = createMemo(() => {
    const sel = selection();
    if (sel.kind === 'day') {
      return {
        primary: getWeekdayName(sel.dayKey, false),
        secondary: formatDayMonth(sel.dayKey, false),
      };
    }
    if (sel.kind === 'weekend') {
      const keys = weekendKeys();
      const range =
        keys.length > 1
          ? formatWeekRangeLabel(keys[0]!, keys[keys.length - 1]!, false)
          : formatLongDayHeading(keys[0]!);
      return { primary: 'This weekend', secondary: range };
    }
    if (sel.kind === 'month') {
      const yearPart = parseDayKey(`${sel.monthKey.replace(/\+$/, '')}-01`)?.year;
      return {
        primary: sel.label,
        secondary: yearPart ? String(yearPart) : '',
      };
    }
    return null;
  });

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
                  placeholder="Jump to city"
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
                  <p>Could not load events for this city.</p>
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
              <p>No upcoming events are listed for this city.</p>
              <A href="/" class="catalog-retry-btn">
                See all cities
              </A>
            </Show>
          </div>
        </Show>

        <Show when={!cityData.error}>
          {/* Mobile sticky date strip */}
          <div class="city-mobile-dates-strip ink-rule ink-rule--bottom catalog-mobile-only" role="navigation" aria-label="Date shortcuts">
            <button
              type="button"
              class="city-mobile-date-tab"
              classList={{ 'city-mobile-date-tab--active': selection().kind === 'today' }}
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
              classList={{ 'city-mobile-date-tab--active': selection().kind === 'tomorrow' }}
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
              classList={{ 'city-mobile-date-tab--active': selection().kind === 'weekend' }}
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
                  selection().kind === 'day' || selection().kind === 'month',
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
                selection={selection()}
                countsByDay={countsByDay()}
                todayCount={todayEvents().length}
                tomorrowCount={tomorrowEvents().length}
                weekendCount={weekendCount()}
                nextWeekCount={nextWeekCount()}
                onSelect={handleSelectDate}
              />
            </div>

            <div class="city-stream">
              <Show
                when={focusedDayGroups()}
                fallback={
                  <>
                    {/* Today / Tonight */}
                    <section id="section-today" class="city-stream-section">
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

                      <Show when={!cityData.loading && todayEvents().length === 0}>
                        <InkVignette name="stage" class="city-empty-art" />
                        <p class="city-empty-note">No events listed for today with the current filters.</p>
                      </Show>
                    </section>

                    {/* Tomorrow */}
                    <section id="section-tomorrow" class="city-stream-section city-stream-section--spaced">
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
                            No events listed for tomorrow with the current filters.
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
                      <For each={visibleWeeks()}>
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
                              <For each={week.days}>
                                {(day) => {
                                  const isOpen = () => !!expandedWeekDays()[day.dayKey];
                                  return (
                                    <div class="city-week-day-group">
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
                                              <p class="city-empty-note">No events listed on this day.</p>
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
                {(groups) => {
                  const totalFocused = () =>
                    groups().reduce((sum, g) => sum + g.events.length, 0);
                  return (
                    <section class="city-stream-section">
                      <div class="city-focused-bar">
                        <button
                          type="button"
                          class="city-back-today-btn"
                          onClick={() => handleSelectDate({ kind: 'today' })}
                        >
                          Back to today
                        </button>
                      </div>

                      <Show when={focusedHeading()}>
                        {(heading) => (
                          <div class="city-stream-day-head city-stream-day-head--ruled ink-rule">
                            <h2 class="city-stream-heading">
                              {heading().primary}{' '}
                              <span class="city-stream-heading-light">
                                {heading().secondary}
                              </span>
                            </h2>
                            <p class="city-stream-count">
                              {formatCount(totalFocused(), 'event')}
                            </p>
                          </div>
                        )}
                      </Show>

                      <Show
                        when={totalFocused() > 0}
                        fallback={
                          <Show when={!cityData.loading}>
                            <InkVignette name="stage" class="city-empty-art" />
                            <p class="city-empty-note">
                              No events listed for this selection.
                            </p>
                          </Show>
                        }
                      >
                        <For each={groups()}>
                          {(dayGroup) => (
                            <Show when={dayGroup.events.length > 0}>
                              <Show when={groups().length > 1}>
                                <div class="city-period-head ink-rule ink-rule--bottom ink-rule--fine">
                                  <h3 class="city-period-title">
                                    {formatLongDayHeading(dayGroup.dayKey)}
                                  </h3>
                                  <span class="city-period-count">
                                    {formatCount(dayGroup.events.length, 'event')}
                                  </span>
                                </div>
                              </Show>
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
                          )}
                        </For>
                      </Show>
                    </section>
                  );
                }}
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
          selection={selection()}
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
