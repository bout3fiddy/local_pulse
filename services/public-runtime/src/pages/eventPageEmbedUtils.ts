/** Shared Embed type used by the entityEmbedMap memo and its helpers. */
export type Embed = { url: string; platform: string; context?: string };

/** Performer-like shape consumed by the embed-matching helpers. */
interface Performer {
  entity_id: string | number;
  name: string;
  event_role: string | null;
}

/**
 * Phase 1: match embeds to performers by event_role, distributing by index
 * within each role bucket. Then append contextless embeds as secondary
 * fallback for role-matched performers so EntitySheet can try a different
 * URL if the primary is non-renderable.
 */
export function matchEmbedsByRole(
  performers: Performer[],
  byContext: Map<string, Embed[]>,
  matched: Set<string | number>,
  map: Map<string | number, Embed[]>,
): void {
  const roleIndex = new Map<string, number>();
  for (const p of performers) {
    if (p.event_role) {
      const embeds = byContext.get(p.event_role);
      if (embeds?.length) {
        const idx = roleIndex.get(p.event_role) ?? 0;
        map.set(p.entity_id, [embeds[idx % embeds.length]]);
        roleIndex.set(p.event_role, idx + 1);
        matched.add(p.entity_id);
      }
    }
  }

  const contextlessEmbeds = byContext.get('') ?? [];
  if (contextlessEmbeds.length) {
    let clIdx = 0;
    for (const p of performers) {
      if (!matched.has(p.entity_id)) continue;
      const existing = map.get(p.entity_id) ?? [];
      map.set(p.entity_id, [...existing, contextlessEmbeds[clIdx % contextlessEmbeds.length]]);
      clIdx++;
    }
  }
}

/**
 * Phase 2: identify the headliner by matching the event title to a performer
 * name. Assign headliner-context embeds to the identified performer.
 */
export function matchEmbedsByHeadliner(
  performers: Performer[],
  byContext: Map<string, Embed[]>,
  matched: Set<string | number>,
  map: Map<string | number, Embed[]>,
  eventTitle: string | null | undefined,
): void {
  const headlinerEmbeds = byContext.get('headliner') ?? [];
  const title = eventTitle?.toLowerCase() ?? '';

  let headlinerIdx = 0;
  if (title && headlinerEmbeds.length) {
    const nameMatch = performers.findIndex(
      (p) => !matched.has(p.entity_id) && title.includes(p.name.toLowerCase()),
    );
    if (nameMatch >= 0) headlinerIdx = nameMatch;
  }

  if (!matched.has(performers[headlinerIdx].entity_id) && headlinerEmbeds.length) {
    map.set(performers[headlinerIdx].entity_id, headlinerEmbeds);
    matched.add(performers[headlinerIdx].entity_id);
  }
}

/**
 * Phase 3: assign support and contextless embeds to remaining unmatched
 * performers. Both are included when available so EntitySheet can fall back
 * to contextless if the support URL is non-renderable.
 */
export function matchEmbedsByFallback(
  performers: Performer[],
  byContext: Map<string, Embed[]>,
  matched: Set<string | number>,
  map: Map<string | number, Embed[]>,
): void {
  const supportEmbeds = byContext.get('support') ?? [];
  const contextlessEmbeds = byContext.get('') ?? [];

  let supportIdx = 0;
  let contextlessIdx = 0;
  for (const p of performers) {
    if (matched.has(p.entity_id)) continue;
    const embeds: Embed[] = [];
    if (supportEmbeds.length) {
      embeds.push(supportEmbeds[supportIdx % supportEmbeds.length]);
      supportIdx++;
    }
    if (contextlessEmbeds.length) {
      embeds.push(contextlessEmbeds[contextlessIdx % contextlessEmbeds.length]);
      contextlessIdx++;
    }
    if (embeds.length) map.set(p.entity_id, embeds);
  }
}
