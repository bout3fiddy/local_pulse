# Local Pulse draft quality charter

This charter is what a great event draft looks like. The CLI audit
surfaces warnings against these rules; `drafts lint` runs them
offline. The structural JSON schema is enforced elsewhere — this
file is about editorial craft.

Run `localpulse drafts guide --section <name>` to print one section.
Section names: paragraphs, description, voice, entities, embeds,
performers, lineup, tags, pricing, translation.

## paragraphs

`description_paragraphs` is body copy, not a dumping ground.

- 2 to 4 sentences per paragraph. Max 80 words.
- One idea per paragraph: who/what, context, experience, detail.
- Open each paragraph with a concrete hook — not a tagline, not a
  subtitle fragment, not a logistics line.
- Never put logistics ("Doors 19:30, start 20:30, end 22:15") in
  `description_paragraphs`. That belongs in `event_datetime_ranges`
  and `lineup_text`. Structural data appears once.
- If the source page has more than 10 paragraphs, merge and condense
  the tail. Do not drop information, compress it.
- Drop venue boilerplate (discount-card clauses, favourites toasts,
  login nudges). Keep the voice of the event, not the venue CMS.

## description

`description` is a hook, not a paragraph replica.

- 1 to 2 sentences. Aim for roughly 250 characters.
- Do not copy `description_paragraphs[0]` verbatim. If you only
  have enough material for the hook, omit the paragraphs list
  rather than padding.
- This is what shows in feed cards and SEO snippets. Make it
  concrete: who is performing, what kind of evening, one specific
  detail.

## voice

Write like an informed local, not a marketing department.

Avoid marketing fluff and filler:
- "Get ready for…", "Don't miss…", "Join us for…",
  "Experience the…", "Mark your calendars", "A night to remember",
  "Not to be missed", "The ultimate…", "A celebration of…".
- Empty adjectives: incredible, amazing, unforgettable,
  extraordinary, magical, world-class, legendary, iconic, renowned,
  prestigious, electrifying, mesmerizing, captivating, stunning,
  breathtaking, phenomenal, spectacular, magnificent, sublime,
  exquisite, celebrated, elegant, illustrious.
- Hedging and meta-narration: "appears", "seems", "likely",
  "according to the profile", "credited on the poster".

Replace adjectives with facts the source supports: specific albums,
song titles, festivals played, years, collaborations, instruments,
origin city.

## entities

Entities are structural data, not a place for bios.

Create an entity only when at least one holds:
- It is a performer, speaker, or participant physically involved,
  AND you can attach at least one canonical URL (official site,
  Spotify, SoundCloud, YouTube, Instagram, Bandcamp, label, etc.).
- It is an organising partner, presenter, collective, label, or
  concert series that has a canonical URL.

Do not create entities for:
- Venues or venue rooms. Venue goes in `venue_name` + `venue_city`;
  sub-venue (room, stage, hall) goes in `lineup_text`.
- Dead or absent composers, authors, directors. Their names go in
  `lineup_text` as programme items, or inline in a paragraph.
- Source material: films, novels, records that are not performing.
- On-screen actors from a source film who are not on stage.
- Band or duo members that are already represented by the band
  entity. Fold them into `performers` and the band's description.
- Visual credits: illustrator, designer, photographer.

If an entity has no links and no genuinely structural data, do not
create it. Use `performers` or mention it in `lineup_text`.

Entity `description` stays short and structural (origin, instrument,
role). Long narrative bios live in `description_paragraphs`.

`entity_type` and `event_role` are free-form. The CLI never rejects
values there. This section describes what not to create, not what
to name things.

## embeds

`embed_urls` attach canonical sound to the event.

- For music events, include at least one entry for the headliner.
- Platforms: `spotify`, `soundcloud`, `youtube`.
- Prefer Spotify (artist page or top track), then SoundCloud, then
  YouTube (official channel or official clip).
- Do not invent URLs. If the match for the headliner is uncertain,
  omit the embed.
- Support acts may have embeds too; keep the list focused on acts
  that actually play the event.

Non-music events (talks, philosophy nights, markets, screenings)
do not need embeds. Dismiss the audit warning when it does not
apply.

## performers

`performers` is a plain-text roster in billing order.

- Populate it. It is the first-class lineup field (max 50 entries).
- An entity may duplicate a performer name only when there is real
  structural data to attach. A bare `{name, entity_type,
  event_role}` with nothing else should live in `performers`, not
  as an entity.

## lineup

`lineup_text` carries programme structure.

- Doors, start, end times. Room or sub-venue name.
- Support acts with their roles.
- For classical or chamber: composer — work (year) list.
- For philosophy or panel nights: speaker — topic list.
- For club nights: set times per performer.
- Do not repeat `lineup_text` content verbatim in
  `description_paragraphs`.

## tags

Tags drive discovery. Keep them clean.

- Lowercase, slug-ish, no leading `#`.
- Include: city, format (concert, club night, philosophy night,
  market, film concert), one or two genre tokens, one mood tag
  only when the source genuinely signals it.
- Do NOT include: venue name, venue rooms, the event title, or
  programming brand names. Those pollute discovery.

## pricing

- `pricing.free: true` only when the page says explicitly free.
  Sold-out does not change `free`; add `is_sold_out: true`.
- For paid events, `amount` is the cheapest real ticket tier. Tier
  differences (rang 1 / rang 2, early bird, door) belong in
  `lineup_text`, not in `description_paragraphs`.
- `ticketing_url` must point at the real buy flow (not the event
  detail page, not a cart/login URL).
- For free or sold-out events without a buy flow, pointing
  `ticketing_url` at the venue's event page is acceptable. Flag it
  in your report.

## translation

Translate source language to English for the body.

- Preserve proper names, album and song titles, opus numbers, book
  titles, and short quoted phrases verbatim.
- Do not anglicise titles.
- The `title` field stays in the source language when the event is
  marketed that way (for example a Dutch festival name). Translate
  the body, not the brand.

## workflow

A reasonable iteration loop:

1. Scrape the source page. Capture full body text, programme, door
   times, ticketing URL, poster image.
2. Draft the JSON.
3. Run `localpulse drafts lint event.json` offline. Read findings.
4. Revise paragraphs, entities, tags, embeds.
5. When lint is clean (or remaining findings are genuinely not
   applicable), run `localpulse drafts create event.json
   poster.jpg`.
6. Read the post-create summary card. Edit the draft in the web
   editor if anything still looks off.
