# Local Pulse draft quality charter

This charter is what a great event draft looks like. The CLI audit
surfaces warnings against these rules; `drafts lint` runs them
offline. The structural JSON schema is enforced elsewhere — this
file is about editorial craft.

The full charter prose lives on the `/dev` devdocs page (Charter
tab). Each audit finding emitted by the CLI ships a `charter_anchor`
that names the relevant section here, plus an `inline_rule` summary.
Section names: architecture, venue, specificity, paragraphs,
description, mining, voice, entities, embeds, performers, lineup,
tags, pricing, translation, integrity, poster-media, workflow.

## architecture

This is the most important rule in the charter: **the event
description is about the event, not the performer.** Biographical
context — where an artist was born, their family lineage, their
touring history, their film credits — does not belong in
`description_paragraphs`. It belongs (when it belongs anywhere) in a
short, structural `entity.description` attached to the performer.

Event description answers: what is happening on this night, at this
venue, for this audience? It is the copy that tells a reader why
they might come.

Entity description answers: what is the canonical one-line identity
of this performer (role, origin, instrument)? It is not a press bio
and never runs more than two sentences.

**BAD — four paragraphs of artist biography in event description:**

> Sona Jobarteh is the first woman to become a professional kora
> player from the West African griot dynasties. Her family carries
> an unbroken line of kora masters, including her grandfather Amadu
> Bansang Jobarteh. (…three more paragraphs about Hollywood Bowl,
> WOMAD tours, Mandela soundtrack, etc.)

**GOOD — two paragraphs about the event, with context woven in:**

> Sona Jobarteh plays her first Utrecht show in Grote zaal,
> performing material from *Fasiya* (2011) and the 2024 touring
> band. She is the first woman to work professionally in the griot
> kora tradition, and the evening leans on the Mandinka song forms
> that shape her writing.
>
> The programme runs roughly ninety minutes with no support act.
> Expect acoustic kora and vocals foregrounded against a small
> rhythm section.

The second version has one biographical sentence, in service of
explaining why *this* concert is distinct. Everything else is about
the night itself.

## venue

`venue_name` is the top-level, publicly-indexed venue — what Google
Maps / Google Places would return if you typed the venue name and
city into search. The CLI verifies this during `drafts create` and
`publish` by asking the backend to resolve `venue_name + venue_city`
through Google Places.

- If Places returns no match: you probably have a typo, or the name
  you used is a **room** (sub-venue, stage, hall) inside a larger
  venue. Rooms are not indexed by Places.
- If Places returns a different canonical name: Places is usually
  right. Use the returned name as `venue_name`.

Rooms / sub-venues / stages go in `lineup_text` as a short note:

- `venue_name`: the parent venue that Places indexes.
- `venue_city`: the city.
- `lineup_text`: includes the room / stage / hall name, alongside
  running order and set times.

This check is network-dependent and silently skips on failures; it
never runs during `drafts lint` (which stays offline).

## specificity

Before you commit a sentence, ask: **could this sentence describe a
different event?** If yes, delete it or make it specific.

- "Intricate kora lines with a distinctive singing voice" — could
  describe any kora player. Cut or replace.
- "*Fasiya* (2011) is the record the current tour draws most from" —
  specific to this performer, this tour, this evening. Keep.
- "A celebrated artist returns for an unforgettable evening" — could
  describe any returning touring act. Delete.
- "Her first Utrecht date since 2019" — specific. Keep.

Each paragraph should pass the Specificity Test at least once.
Prefer a short concrete fact (album title, year, festival name,
collaboration, origin city) over a long generic claim.

## paragraphs

`description.lineup_focus` and `description.experience_focus` are the two
body slots that follow the `intro` hook. Together they make the body of
the event page. Each has a designated role; both are required.

- **Both body slots are required.** `lineup_focus` and
  `experience_focus` are populated for every publishable event. The
  CLI rejects a draft that omits either slot.
- **Each body slot is 1–4 sentences.** Short and sweet, not too
  prosey. Sentence count is enforced structurally via
  `Intl.Segmenter` at parse time; a 5-sentence slot blocks the draft
  before it reaches the audit.
- **One angle per slot.** `lineup_focus` answers *who is playing and
  why this pairing matters tonight*. `experience_focus` answers
  *what the night feels like* — room character, audience format,
  time arc. Do not blur them.
- Open each slot with a concrete sentence — not a tagline, not a
  subtitle fragment, not a logistics line.
- Never put logistics ("Doors 19:30, start 20:30, end 22:15") in a
  body slot. That belongs in `event_datetime_ranges` and
  `lineup_text`. Structural data appears once.
- Drop venue boilerplate (discount-card clauses, favourites toasts,
  login nudges). Keep the voice of the event, not the venue CMS.
- **No inline separator characters** in prose: no middle-dot (`·`),
  pipe (`|`), en-dash (`–`), em-dash (`—`), bullet (`•`), or slash
  (` / ` as list separator). Use sentences.
- **No banned placeholders** anywhere in body copy. A body slot
  that is just `TBA`, `TBC`, `Coming soon`, `More info soon`,
  `Lineup TBA`, or any other entry from the lineup placeholder list
  blocks publish. If you don't have the body yet, the schema rejects
  the draft — there is no "stub it out" option.

**BAD — wall of text, two sentences in one slot:**

> **lineup_focus**: Sona Jobarteh is the first woman to become a
> professional kora player from the West African griot dynasties.
> Her family carries an unbroken line of kora masters, including
> her grandfather Amadu Bansang Jobarteh and her cousin Toumani
> Diabaté.

**GOOD — both slots populated, each a scene:**

> **lineup_focus**: Sona Jobarteh plays her first Utrecht show at
> TivoliVredenburg. The set draws on *Fasiya* (2011) and the 2024
> touring band. She is the first woman to work professionally in
> the griot kora tradition.
>
> **experience_focus**: Acoustic kora and vocals lead the
> arrangement against a small rhythm section. The room is programmed
> for attentive listening, not a club crowd. Tivoli's Grote zaal
> fills early on weeknights — plan for the queue.

## description

A draft's `description` is a nested block of three named slots. The
same three slots apply across every event type — concerts, club
nights, talks, markets, exhibitions. Keep prose tight: short and
sweet, not too prosey.

The CLI maps the three slots to the wire payload as
`description = description.intro`,
`description_paragraphs[0] = description.lineup_focus`, and
`description_paragraphs[1] = description.experience_focus`. The
mapping happens inside the CLI; the backend stores the flat shape.

### intro

Designation: the hook — what the user sees immediately on the feed
card and in the SEO snippet.
Length: 1–2 sentences. Aim for roughly 250 characters.
Substance floor: ≥60 characters AND ≥10 words.

Contents: name the headliner (or event), the venue space, and one
concrete fact (a song, album, year, festival, or scene moment that
makes this date specific). Not a tagline; not a generic flourish — a
fact.

- **Must not echo the title.** A hook that overlaps the title at
  ≥80% of its tokens while shorter than 15 words blocks publish.
- **Must not equal a single performer name.** "Erykah Badu." is a
  label, not a hook.
- Do not copy `lineup_focus` verbatim. The hook compresses; the
  body slots expand.

### lineup_focus

Designation: who is playing and why this pairing matters tonight.
Length: 1–4 sentences (enforced via `Intl.Segmenter`).

Contents: name performers, say what is notable about them right now
(recent album, return tour, scene moment), and explain the
headliner ↔ support relationship if there is one.

### experience_focus

Designation: what the night feels like.
Length: 1–4 sentences (enforced via `Intl.Segmenter`).

Contents: room or space character (size, feel, single-room or
multi-room flow), audience format (seated vs standing, age policy),
and the time arc (doors, openers, primary acts, close). Do not list
exact times — those belong in `event_datetime_ranges` and
`lineup_text`.

### All three slots earn their place

The body slots **are not a longer version of the hook.** If a
slot's facts are already in `intro`, rewrite the slot around
something new. The hook compresses; the body slots expand —
programme, room, context, lineage, what the evening is like to sit
through.

**BAD — intro restated in lineup_focus:**

> **intro**: American husband-and-wife duo Ordinary Elephant play
> Club Nine on a rescheduled Roots-programma date, drawing from
> their self-titled 2024 third album of banjo, guitar, mandolin and
> tightly braided vocals.
>
> **lineup_focus**: Ordinary Elephant, the duo of Peter and Crystal
> Dalmore, draw from their self-titled 2024 third album. Fourteen
> short songs built around banjo, guitar, mandolin and two voices
> that lock together.

The second block repeats "husband-and-wife duo", "2024 third album",
"banjo, guitar, mandolin" — everything the hook already carries. The
reader reads the same sentence twice.

**GOOD — intro carries identity, body slots expand around it:**

> **intro**: Ordinary Elephant play Club Nine on a rescheduled
> Roots-programma date, touring their 2024 self-titled third album.
>
> **lineup_focus**: The record collects fourteen short songs with
> tight two-voice harmony, written in the Gillian Welch and David
> Rawlings lineage — narrative lyrics, sparse instrumental beds,
> hymnlike pacing.
>
> **experience_focus**: Seated, acoustic, no support act. The
> Utrecht date is the rescheduled 13 May 2026 show. Existing ticket
> holders were notified by email.

Each slot in the GOOD version introduces something the hook does
not: the sound of the record, the lineage context, the reschedule
mechanics and the experience shape.

### no scrape leaks

Description prose must never mention `scraping`. The L0 pipeline is
invisible to the reader, and copy like *"48 remaining at the time of
scraping"* or *"as of scraping"* leaks workshop state into a surface
that ships forever. The audit hard-blocks the bare word in any of
`description.intro`, `description.lineup_focus`, or
`description.experience_focus`. Snapshot counts (live ticket
inventory, "12 left") belong on the ticketing platform, not in the
event description.

## mining

Before writing a single paragraph, read the source page for story
hooks. Look for:

- **Career transitions** — "started as X, became Y".
- **Geographic journeys** — "from X to Y", "based in Z since".
- **Artistic evolution** — "known for X, now exploring Y".
- **Notable associations** — collaborations, labels, festivals that
  identify a scene position.
- **Unique attributes** — firsts, onlies, longest-running, youngest,
  pioneers.
- **Direct quotes from performers** — use sparingly, always attribute.

Every paragraph should contain at least one specific concrete detail
mined from the source (album title, year, festival, city, work
title, collaborator, instrument). If the source gives you nothing
interesting, keep it short — pad nothing.

## voice

Write like an informed local, not a marketing department.

- Be factual, not hype-driven.
- Interesting facts beat empty adjectives.
- Trust the reader. Do not oversell.
- **If the source gives you nothing interesting, keep it short
  rather than padding with fluff.**

### Banned words

- Adjectives: incredible, amazing, unforgettable, extraordinary,
  magical, world-class, legendary, iconic, renowned, prestigious,
  electrifying, mesmerizing, captivating, stunning, breathtaking,
  phenomenal, spectacular, magnificent, sublime, exquisite,
  celebrated, elegant, illustrious.
- Openers / CTAs: "Get ready for…", "Get ready to…", "Join us
  for…", "Don't miss…", "Experience the…", "Prepare to be…", "Mark
  your calendars", "A night to remember", "Like never before", "Not
  to be missed", "The ultimate…", "A celebration of…".
- Hedging / meta: "appears", "seems", "likely", "suggests",
  "according to the profile", "credited on the poster", "shown on
  the poster".

### Banned constructions

- Empty superlatives without evidence: "the best", "the greatest",
  "the most important".
- Vague excitement: "exciting", "thrilling", "epic".
- Marketing fluff: "unique opportunity", "exclusive event",
  "must-see experience".
- Rhetorical questions: "Ready for something special?", "Who
  doesn't love…?".

### Replace adjective with fact

| Instead of               | Write                                         |
|--------------------------|-----------------------------------------------|
| "a celebrated artist"    | the specific name + one achievement           |
| "legendary performer"    | the year they broke through + for what        |
| "unforgettable evening"  | the programme or one specific moment          |
| "a unique voice"         | the instrument/technique that makes it so     |
| "captivating stage show" | one specific visual or staging detail         |

## entities

Entities render as the **People & Places** section on the event
page. A draft with performers but no entities leaves that section
empty — **the most common agent failure mode.** If you have a
performer and can find any canonical link for them (Spotify,
SoundCloud, YouTube, Instagram, Bandcamp, official site), promote
them to an entity and carry the link there. Do not settle for just a
`performers` string array; `performers` is a roster, `entities` is
the discoverable, linkable surface.

**Every named performer on the bill gets an entity, and the entity's
`name` mirrors the performer string.** The audit enforces exact
equality after a content-agnostic normalize pass (case-fold, NFD
accent-fold, `&`/`+` ↔ `and`, whitespace collapse). That means
`"Toumani Diabaté"` ↔ `"Toumani Diabate"` matches and `"Simon &
Garfunkel"` ↔ `"Simon and Garfunkel"` matches, but `"DJ Aizy"` ↔
`"Aizy"` does **not** — if you list the performer as `"DJ Aizy"` the
entity name is `"DJ Aizy"`. There is no vocabulary list of stage-name
prefixes, no fuzzy threshold, no typo tolerance: mirror the
performer string and the audit passes.

The priority order for musician entities mirrors the event-level
embed rule — start with Bandcamp, fall back to Spotify, then
SoundCloud, then YouTube, then any other canonical link.

### `links: null` is acceptable when you carry a description

If you cannot find a canonical URL for a performer, set
`entity.links: null`. The audit no longer hard-blocks on missing
links: an entity with a real description but no link emits a
warn-tier `entities.no_links` advisory and the event still publishes.
A bare `{name, entity_type, event_role}` with neither description
nor links emits `entities.underlinked` (also warn-tier) — DIY /
hardcore / private acts with zero online presence are a real ingest
case, and the page now surfaces them as best as the source allows.
**Do not invent a URL to satisfy a rule that doesn't apply.** Both
warnings still point at the `entities` charter section so a future
pass can complete the entity when better sources turn up; lint
output makes the advisory visible without blocking the wave.

Entities are structural data, not a place for bios.

Create an entity for:

- Every performer, speaker, or participant physically involved.
  Attach a canonical URL (official site, Spotify, SoundCloud,
  YouTube, Instagram, Bandcamp, label, etc.) when one exists, or
  `links: null` when none does.
- Every organising partner, presenter, collective, label, or concert
  series with a canonical URL.

Do not create entities for:

- Venues or venue rooms. Venue goes in `venue_name` + `venue_city`;
  sub-venue (room, stage, hall) goes in `lineup_text`.
- Dead or absent composers, authors, directors. Their names go in
  `lineup_text` as programme items, or inline in a paragraph.
- Source material: films, novels, records that are not performing.
- On-screen actors from a source film who are not on stage.
- Band or duo members already represented by the band entity. Fold
  them into `performers` and the band's description.
- Visual credits: illustrator, designer, photographer.

`entity.description` stays **short and structural** (origin,
instrument, role — one or two lines). Long narrative bios don't
belong here either; if the event description doesn't carry them and
the entity doesn't carry them, they don't go on the page.

`entity_type` and `event_role` are free-form. The CLI never rejects
values there. This section describes what not to create, not what
to name things.

## embeds

`embed_urls` attach one canonical piece of the headliner's sound to
the event page — nothing else. **For any event with a musician on the
bill, an embed is required.** Missing embeds are the single most
common gap on agent-produced drafts; treat this as a hard rule, not
a nice-to-have.

- **Exactly one entry.** The headliner's. Not two, not a list of
  every act on the bill.
- **No support-act embeds.** Even if they have great canonical
  pages, they do not go here.
- Platforms: `bandcamp`, `spotify`, `soundcloud`, `youtube`.
- **Platform priority — in this order:**
  1. **Bandcamp** — the preferred embed for DIY, indie, and
     experimental artists whose primary distribution is Bandcamp.
     Requires the Share / Embed URL
     (`bandcamp.com/EmbeddedPlayer/...`), not the artist share
     link — open the album/track page, click Share / Embed, and
     copy the iframe `src`.
  2. **Spotify** — the default when the headliner has active
     Spotify presence (recent release, monthly listeners). Use
     the artist page when available.
  3. **SoundCloud** — DJ/club acts, SoundCloud-primary artists,
     or when Spotify has no usable artist page.
  4. **YouTube** — last resort, only when none of Bandcamp,
     Spotify, or SoundCloud has a usable canonical page. Rare;
     double-check Spotify and Bandcamp first.
- **One provider per artist.** Pick one per the priority above;
  don't stack Bandcamp + Spotify for the same headliner.
- Prefer the artist page (or full album) over a single track — it
  renders a richer embed and does not go stale.
- **Do not invent URLs.** If the match for the headliner is
  uncertain, omit the embed. See the integrity section.

Non-music events (talks, philosophy nights, markets, screenings) do
not need embeds. Declare `is_music_event: false` in the event JSON;
the music-specific gates skip.

### Liveness probes are mandatory

Every shape-valid embed URL is probed at every audit-running surface
(`drafts create`, `drafts edit --set`, `drafts lint`, `events
publish`). YouTube uses the public oEmbed endpoint (which correctly
returns 404 for fabricated IDs — direct `youtube.com/watch?v=…` URLs
return 200 even for invalid IDs and are unsafe to trust). Spotify and
SoundCloud use oEmbed. Bandcamp uses HEAD on the share URL. There is
no `--check-links` opt-in flag — liveness is always on. Transient
failures (timeout / 429 / 5xx) retry once with backoff; if still
unreachable, the operation blocks.

### Per-provider coverage

The `--json` envelope on every audit-running surface carries an
`embed_coverage[]` array — one entry per music platform with
`{platform, populated, count}`. Agents read this to see which
canonicals the draft populates, with no rule attached to non-zero
counts.

**For `is_music_event: true`, at least one music platform must be
populated** across `embed_urls[]` and `entities[].links[]`. One real
Bandcamp link is enough; the rule is not a per-platform quota. Zero
populated platforms blocks the draft with `embed_provider_coverage_empty`.

`links: null` on an entity is the correct response when no canonical
URL exists for that performer. Do not invent a URL to satisfy the
rule — `links: null` keeps the entity present and honest while the
rule is satisfied by another performer's canonical link or by an
event-level embed.

### Entities get their own music link

The event-level embed is the headliner's canonical sound. **Every
musician-entity on the bill should additionally carry one of
`bandcamp` / `spotify` / `soundcloud` / `youtube` in their
`links[]`.** Apply the same priority (Bandcamp, then Spotify, then
SoundCloud, then YouTube). Entity `links[].url` accepts the
canonical share URL for each platform — for Bandcamp that's the
`artist.bandcamp.com/album/slug` share link; only `embed_urls[]`
requires the EmbeddedPlayer form. This is separate from the
event-level embed — the event page renders the entity's link card on
hover/click, and an entity with no music link looks dead even when
the event-level embed plays fine.

The CLI audit blocks when an event has a music-platform `embed_urls`
entry but one or more entities carry zero music-platform links. Fix
by adding the link to the entity, not by removing the event embed.

## performers

`performers` is a plain-text roster in billing order.

- Populate it. It is the first-class lineup field (max 50 entries).
- An entity may duplicate a performer name only when there is real
  structural data to attach. A bare `{name, entity_type,
  event_role}` with nothing else should live in `performers`, not
  as an entity.

## lineup

`lineup_text` renders as the **Program** section on the event page.
Missing `lineup_text` leaves Program empty — always provide one.

It is **programme content only — who plays, what they play, in
what order.** It is not a logistics-and-pricing dump.

- For music concerts: support acts with their roles, headliner set
  position, any special guests.
- For classical or chamber: composer — work (year) list.
- For talks or panels: speaker — topic list.
- For club nights: set times per performer.
- For single-artist shows with no support: one short line noting
  set length or format ("~90 min, no support") still beats empty.

**Banned placeholders.** The CLI rejects `lineup_text` (and any
paragraph or `description`) that equals one of these literal
strings, case-insensitive:

```
TBA, TBC, TBD, To be announced,
Coming soon, More info soon,
Details TBA, Lineup TBA, Artists TBA
```

If you don't have the lineup yet, **omit the field** rather than
filling it with a stub. A placeholder lineup blocks publish.

**Banned template-echo shapes.** `lineup_text`, `description`, and
each paragraph are also matched against shapes built from fields
the draft already declares: `Event at <venue_name>`,
`<performer> live`, `<venue_name> presents`, `<performer>.`, and
`<title> at <venue_name>`. Any exact match (case-insensitive,
optional trailing period) blocks publish — those are reward-hack
outputs, not editorial copy.

Things that do **not** belong in `lineup_text`:

- Doors / start / end times. Those live in `event_datetime_ranges`.
  A one-sentence room/stage note at the top is fine if no other
  field carries it — otherwise omit.
- **Pricing, in any form.** `pricing` carries one amount; tier
  enumerations are not displayed (see pricing section).
- Venue policy boilerplate (discount cards, membership programmes,
  age restrictions, reservation terms). They are venue-level, not
  event copy.

Formatting:

- Short, compact sentences. Rendering may ignore newlines, so do
  not rely on line breaks as paragraph separators.
- **No inline separator characters**: no middle-dot (`·`), pipe
  (`|`), en-dash (`–`), em-dash (`—`), bullet (`•`), or slash (` /
  `) as list separators. If you find yourself reaching for a
  separator symbol, you have overloaded the field — remove content
  until sentences suffice.
- Do not repeat `lineup_text` content verbatim in
  `description_paragraphs`.

**Language.** `lineup_text` must be in English, the same rule that
governs `description` and `description_paragraphs`. Translate Dutch
logistics terms (aanvang, deuren, einde) and connectors (door,
gevolgd door) before submitting. Proper names, song and album
titles, opus numbers, and short quoted phrases (wrapped in `*…*`,
`_…_`, or `"…"`) are exempt — the language detector skips them.

## tags

Tags drive discovery. Keep them clean.

- **Minimum: 3 tags.** Fewer than 3 blocks publish.
- Lowercase, slug-ish, no leading `#`.
- **At least one tag must be neither `venue_city` nor
  `event_type`** after normalization. The platform already routes
  on those two fields, so a tag set that just repeats them
  (e.g. `["amsterdam", "concert"]` on a concert in Amsterdam) adds
  nothing and blocks publish.
- Include: format (concert, club night, philosophy night,
  market, film concert), one or two genre tokens, one mood tag
  only when the source genuinely signals it. The `venue_city` and
  `event_type` fields already carry the city + format — tags should
  add detail beyond those.
- Do NOT include: venue name, venue rooms, the event title, or
  programming brand names. Those pollute discovery.

## pricing

- `pricing.free: true` only when the page says explicitly free.
  Sold-out does not change `free`; add `is_sold_out: true`.
- For paid events, `pricing.amount` is the cheapest real ticket
  tier.
- For paid events whose price is genuinely undiscoverable from
  public pages (Weeztix-style SPAs, hidden box-office pricing,
  pann.nl-style ticket gateways with no SSR), set
  `pricing.price_unknown: true` and leave `amount` unset. The
  rule then drops the `amount`/`currency` requirements but still
  requires `ticketing_url` so the reader can follow through to
  the venue's buy flow and find the price themselves. Free,
  paid-with-amount, and price-unknown are mutually exclusive.
- **Ticket tier details are not displayed on the event page,
  anywhere.** Rang 1/2/3, Regular/Under-30, early bird/door — none
  of these have a rendering surface. Do NOT pack tier differences
  into `lineup_text`, `description_paragraphs`, or `description`
  as a workaround. The `ticketing_url` is where users see the full
  tier breakdown.
- `ticketing_url` must point at the real buy flow (not the event
  detail page, not a cart/login URL).
- For free or sold-out events without a buy flow, pointing
  `ticketing_url` at the venue's event page is acceptable. Flag it
  in your report.

## translation

**Body copy must be in English.** The audit runs over `description`,
each `description_paragraphs[i]`, and `lineup_text`, and blocks every
audit-running surface (`publish`, `drafts create`, `drafts edit
--set`, `drafts lint`) when any of them reads as non-English.

- Preserve proper names, album and song titles, opus numbers, book
  titles, and short quoted phrases verbatim. Wrap them in `*…*`,
  `_…_`, or `"…"` so the title-strip preprocessor leaves them out
  of language detection.
- Do not anglicise titles.
- The `title` field stays in the source language when the event is
  marketed that way (for example a Dutch festival name). The audit
  does not run over `title` — translate the body, not the brand.

## integrity

**Never invent data.** Every URL, date, price, and name must come
from the source you scraped.

- If a Bandcamp / Spotify / SoundCloud / YouTube URL is not in the
  source and cannot be verified against an official artist page,
  omit the embed. An empty `embed_urls` is better than a wrong one.
- If you cannot find a canonical official link for an entity, move
  the name to `performers` or `lineup_text` and skip the entity.
- If a price tier is ambiguous, choose the cheapest confirmed amount
  and note the ambiguity in `lineup_text`.
- If the source is thin, the draft should be thin. Short and honest
  beats long and padded.

### Contradiction rules

Field combinations that are structurally impossible (or near-certain
mistakes) are caught at one of two layers. Schema-level rules reject
the wire shape before any audit runs; audit-level rules block
`publish` and warn on `drafts create`. The full inventory:

**Status flags** (mutually exclusive)

- **R-STATUS-01** — `is_cancelled && is_sold_out` is rejected at the
  schema layer. Sold-out describes a live event with no remaining
  tickets; a cancelled event has no tickets at all. Keep one.
- **R-STATUS-02** — `is_cancelled && is_postponed` is rejected at the
  schema layer. Postponed means rescheduled; cancelled means not
  happening. If the original date was cancelled and a new one
  announced, set `is_postponed: true` and update
  `event_datetime_ranges[].start`.
- **R-STATUS-03** — audit-layer warning when `is_postponed &&
  is_sold_out`. Drop `is_sold_out` unless the new-date capacity is
  genuinely sold out.

**Unknown start time**

- **R-TIME-00** — never invent a start time. When the source gives only
  a date, set `start_time_unknown: true`, give `start` as 12:00 on that
  day, and add a `ticketing_url` (required). Readers see the date and
  a note to check the event page; the 12:00 is never shown.

**Temporal ranges**

- **R-TIME-01** — `stop < start` inside a single range is rejected
  by `DateRangeSchema` (already enforced).
- **R-TIME-02** — overlapping `event_datetime_ranges` are flagged.
  Recurring events should use disjoint ranges; a multi-day festival
  should use one range per day.
- **R-TIME-03** — all ranges in the past warns at audit time
  (already enforced via `auditCoreFields`).
- **R-TIME-04** — `stop` without `start` is structurally impossible
  (`start` is required).
- **R-TIME-05** — 3+ ranges, ≤ 7 days between consecutive starts,
  same weekday looks like a weekly series mis-submitted as one
  event. Split into one draft per occurrence.

**Pricing**

- **R-PRICE-01** — `pricing.free === true && amount > 0` is rejected
  at the schema layer (`PricingSchema`). Either set `free: false` or
  drop `amount`.
- **R-PRICE-02..04** — paid events require `amount`, `currency`, and
  `ticketing_url` (already enforced by `auditPricing`).
- **R-PRICE-05** — `pricing.free === true && ticketing_url` warns:
  free events don't need a ticket URL. Registration-gated events
  should be `free: false, amount: 0`.

**Music gating**

- **R-MUSIC-01** — `is_music_event: false` paired with non-empty
  `embed_urls` is flagged. Embeds are music-specific; either remove
  the embeds or set `is_music_event: true`.
- **R-MUSIC-03** — music events with zero performers, entities, and
  embeds are flagged. The page identifies no one as playing.

**Entity / performer**

- **R-ENTITY-01** — `entities[]` and `performers[]` sharing zero
  names is flagged. Entities are usually the structured version of
  performers; if an entity is meant to be a promoter/organizer/venue,
  mark its `entity_type` and `event_role` accordingly.
- **R-ENTITY-02** — duplicate entities by `(name, entity_type)` are
  flagged. Merge into one row and combine `description`,
  `event_role`, and `links[]`.
- **R-ENTITY-03** — duplicate names in `performers[]` are flagged
  (defensive — the CLI normalizer already dedupes on `drafts
  create` / `publish`).
- **R-ENTITY-04** — `entities[i].name === venue_name` is flagged.
  The venue is not a performer entity.

**Title / venue**

- **R-TITLE-01** — `title === venue_name` is flagged. The title
  describes the event, not the venue.
- **R-TITLE-02** — `title` prefixing the venue with `—` / `:` / `@`
  is flagged. Feed cards render venue separately.

**Tags**

- **R-TAGS-01** — tags echoing `venue_name` are flagged (already
  enforced by `auditTagEchoes`).

**Description / lineup self-reference**

- **R-DESC-01** — description containing `venue_name` verbatim is
  flagged. The venue renders separately on the event page.
- **R-DESC-02** — descriptions shorter than 20 characters warn —
  the field renders as the feed-card hook and SEO snippet.
- **R-DESC-03** — description byte-identical to
  `description_paragraphs[0]` is flagged. The hook should add a
  different angle from paragraph one.
- **R-LINEUP-01** — `lineup_text` containing pricing tokens is
  flagged (already enforced by `auditPricingInLineup`).
- **R-LINEUP-02** — `lineup_text === title` is flagged. Lineup
  describes running order, not the title.
- **R-LINEUP-03** — `lineup_text` containing logistics tokens
  (`doors`/`start`/`end`) or an embedded ISO timestamp is flagged.
  Logistics belong in `event_datetime_ranges` and pricing fields.

## poster-media

The poster is the event's image. The CLI rejects throwaway posters at
`publish` time and warns on them at `drafts create` time. A poster
must clear six structural checks:

1. **File size ≥ 20 KB.** Real JPEG event posters at 1200×1800 land at
   150–400 KB; WebP at the same dimensions at 60–150 KB. Anything
   under 20 KB is either a stub (ImageMagick `canvas:gray`), an icon,
   or a truncated upload — none of which represent the event.
2. **File size ≤ 20 MB (images) / ≤ 100 MB (videos).** The publish
   endpoint enforces this hard cap. Lint catches it earlier so a
   30 MB scan doesn't waste a publish round trip — resample with
   `sips --resampleWidth 1800 input.jpg --out output.jpg` (or your
   image tool of choice).
3. **Short side ≥ 600 px.** Instagram-style 1080×1080 flyers pass.
   200×200 thumbnails and 400×600 scans do not. Upscaling a low-res
   scan does not count — find a higher-resolution source.
4. **Aspect ratio ≤ 4:1.** Stage banners (100×1800 strips) and
   square icons (200×200) are not posters. Real posters cluster
   around `1:1.5` (A-series paper) through `1:1.7` aspects.
5. **Not in the placeholder-hash blocklist.** The CLI ships a seed
   list of sha256 digests known to be throwaway content. The
   2026-04-24 incident posted ~49 events with two ImageMagick stub
   files; those bytes will never publish through the CLI again.
6. **Not reused intra-session.** The CLI keeps a 7-day rolling log
   of primary-poster sha256 digests. Reusing the same poster on a
   different event blocks `publish`. There is no waiver flag —
   recurring residencies must crop, recolour, or re-shoot the master
   poster per occurrence. A text "reason" is reward-hackable, so the
   CLI does not accept one. The session-reuse check verifies the
   cached hash against the on-disk bytes of the prior file; entries
   whose source has been edited since are treated as stale and
   skipped. Same-path retries of the same file (worker re-runs) are
   never blocked.

If no real poster exists, **do not retry with another stub**. Return
to the source and ask the human. An event without a real poster is
not ready to publish.

When `publish` blocks, the failure envelope carries `code:
"poster_slop"` with `next_action: { action: "fix_poster", reason,
floor }`. The dominant `reason` is the most actionable vector
(`placeholder_hash` > `too_small` > `too_large` > `dimension_floor`
> `aspect_ratio` > `session_reuse`); every blocking finding still
appears in `findings[]` with its `vector` so an agent can render
every problem at once.

## workflow

A reasonable iteration loop:

1. Scrape the source page. Capture full body text, programme, door
   times, ticketing URL, poster image.
2. Mine for story hooks (see the mining section).
3. Draft the JSON.
4. Run `localpulse drafts lint event.json` offline. Read findings.
5. Revise paragraphs, entities, tags, embeds. Apply the Specificity
   Test to each sentence.
6. When lint is clean (or remaining findings are genuinely not
   applicable), run `localpulse drafts create event.json
   poster.jpg`.
7. Read the post-create summary card. Open the edit URL and
   eyeball the rendered page — anything looks off, refine.
