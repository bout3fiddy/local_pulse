# `localpulse` CLI

## Current focus — guide agents to produce high-quality drafts

The CLI is the primary surface through which agents create event drafts on Local Pulse. Since the copywriter / enrichment pipeline was removed, **all editorial discipline now has to be communicated through the CLI itself** — help text, schema hints, `drafts create --help`, the audit output, and (planned) a `drafts guide` / `drafts template` surface.

North star for any CLI change on this branch:

> An agent invoking `localpulse drafts create` for the first time, with only the CLI's own output to learn from, should produce an event draft that is editorially clean, structurally rich, and matches the voice/discipline that the deleted `copywriter_agent_prompt.md` used to enforce — without us bringing that pipeline back.

Do **not** reintroduce the copywriter agent or enrichment pipeline. Instead:
- Encode the editorial rules in CLI help, audit findings, and agent-facing docs.
- Keep validation **structural** (field shape, length caps). Entity vocabulary stays free-form (see root AGENTS.md guardrail).
- Treat audit warnings as the primary teaching surface: if an agent did something the charter prohibits, the audit should say so concretely.

Inspiration (read-only reference):
- Deleted prompt — `git show 35852dd2^:src/local_pulse/pipeline/enrichment/copywriter/prompts/copywriter_agent_prompt.md`
- Structured-output prompt — `git show 35852dd2^:src/local_pulse/pipeline/enrichment/copywriter/prompts/copywriter_structured_prompt.md`

## Draft quality charter

These rules are what the CLI should nudge agents toward. Reference this charter from `--help`, audit findings, and a future `drafts guide` subcommand. It is intentionally a *charter*, not a validator — the CLI enforces structure, the charter teaches craft.

### 1. Paragraph discipline (`description_paragraphs`)

- **2–4 sentences per paragraph. ≤80 words per paragraph.** One idea per paragraph.
- If the source page is one long wall, *split it* along natural hooks (who/what → context → experience).
- If the source exceeds 10 paragraphs, merge/summarise the tail; do not drop information, condense it.
- Open with a **concrete hook**, not a tagline or subtitle fragment. Lines like `"Pop meets classical: masterworks, visuals and a light show."` are poster subtitles, not paragraphs — drop them or fold them into the first real paragraph.
- Never put logistics ("Doors 19:30, start 20:30, end 22:15, Room: X") in `description_paragraphs`. That belongs in `event_datetime_ranges` + `lineup_text`. Structural data should appear **once**.
- Never paste U-pas / favourites / login / cookie boilerplate.

### 2. `description` vs. `description_paragraphs`

- `description` is a **1–2 sentence hook** (≤1000 chars, but aim for ~250). It is shown in feed cards and SEO snippets.
- It must not be a verbatim copy of `description_paragraphs[0]`. That's duplication, not a summary.
- If you only have enough material for a hook, omit `description_paragraphs` rather than padding.

### 3. Banned voice (marketing fluff)

The deleted copywriter prompt maintained a banned-word list. Carry the spirit forward. Avoid:

- Banned adjectives: *incredible, amazing, unforgettable, extraordinary, magical, world-class, legendary, iconic, renowned, prestigious, electrifying, mesmerizing, captivating, stunning, breathtaking, phenomenal, spectacular, magnificent, sublime, exquisite, celebrated, elegant, illustrious.*
- Banned openers / CTAs: *"Get ready for…", "Get ready to have the time of your life", "Join us for…", "Don't miss…", "Experience the…", "Prepare to be…", "A night to remember", "Like never before", "Not to be missed", "Mark your calendars", "The ultimate…", "A celebration of…".*
- Hedging verbs that read as uncertainty or meta-narration: *appears, seems, likely, suggests,* and phrases like *"according to the profile", "credited on the poster", "shown on the poster", "tagged in the post".* If you can't source the claim, omit it — don't hedge.

Replace adjectives with **facts from the source**: specific albums, song titles, festivals played, collaborations, release years, instruments, origin city.

### 4. Entity hygiene

Entities are structural data. They are **not** a place for narrative bios, and they are not a substitute for description paragraphs.

Create an entity only if **at least one** of these holds:
- It is a performer / speaker / participant physically involved in the event, **and** you can attach real links (official site, Spotify, SoundCloud, YouTube, Instagram, Bandcamp, record label, etc.).
- It is an organising partner / presenter / collective / label / concert series with a canonical URL.

Do **not** create entities for:
- **Venues or venue rooms / halls / stages.** The venue is `venue_name` + `venue_city`; the sub-venue belongs in `lineup_text` (e.g. `"Room: Grote Zaal"`). Examples to avoid: `TivoliVredenburg - Grote zaal`, `Hertz`, `Club Nine`, `Ronda`.
- **Dead or absent composers / authors / directors** who are merely programmed. Their names belong in `lineup_text` (the programme list) or inline in a paragraph, not as entities.
- **Source material**: films, novels, source records that are not performing. Example to avoid: `Dirty Dancing (1987 film)` as an entity for a live-band film concert.
- **On-screen actors from a source film** who are not on stage. Example to avoid: `Patrick Swayze`, `Jennifer Grey` as entities for a 2026 concert.
- **Band members that are already represented by the band/duo entity.** If `Ordinary Elephant` is the entity, `Peter Dalmore` and `Crystal Dalmore` should be folded into `Ordinary Elephant.description` + `performers`, not separate entities.
- **Visual credits** (illustrator, designer, photographer). Credits only; not entities.

If an entity has no links and no genuinely structural data (genre, origin, canonical category), **do not create it** — use `performers` or a mention in `lineup_text` instead.

Entity `description` should be short and structural (origin, instrument, role), not a narrative bio. Long bios belong in the event's `description_paragraphs`.

Free-form rule still applies: `entity_type` and `event_role` are not a closed vocabulary. The CLI must never reject values there. The charter only tells agents what **not to create in the first place**.

### 5. Embeds (`embed_urls`)

For music events, at least one `embed_urls` entry for the **headliner** is expected. Platforms: `spotify`, `soundcloud`, `youtube`. Pick the canonical artist page / top-track / official channel.

- Prefer Spotify (artist page or top track) → SoundCloud (if Spotify missing) → YouTube (official channel or an official clip).
- Do not invent URLs. If the agent cannot verify the embed belongs to the performer for this event, omit it.
- Support-act embeds may also be included, but keep the list focused on acts that actually play the event.

Non-music events (talks, philosophy nights, markets, screenings) don't need embeds.

### 6. `performers` vs. entities

- `performers` is a plain-text roster of names in billing order (max 50). Always populate it — it's the first-class lineup field.
- An entity may duplicate a performer name only when there is *real structural data* to attach (entity_type, event_role, description, links). If you're just going to write `{name: X, entity_type: "performer"}` with nothing else, put X in `performers` instead.

### 7. `lineup_text`

- Holds the structured programme: doors/start/end times, room/sub-venue, support acts, per-act roles, programme pieces (for classical/chamber), host DJ, etc.
- Use when the programme has internal structure worth preserving (a philosophy night's speakers-with-topics, a chamber concert's composer–work list, a club night's set times).
- Do not repeat `lineup_text` content verbatim in `description_paragraphs`.

### 8. Tags

- Lowercase, slug-ish, no leading `#`, no diacritics-only stylistic tags.
- Include: city (`utrecht`), format (`concert`, `philosophy night`, `film concert`, `clubnight`, `market`), genre/subgenre, one or two mood/vibe tags if genuinely signalled on the source page.
- Do **not** include: venue name (`tivolivredenburg`), venue rooms (`grote zaal`, `hertz`, `club-nine`), the event title itself (`dirty dancing`), or programming brand names (`pieces of tomorrow`) — those are navigational and pollute discovery.

### 9. Pricing & ticketing

- `pricing.free: true` only when the event page says explicitly free. Sold-out is still free if it was free; add `is_sold_out: true`.
- For paid events, `amount` is the cheapest real ticket tier. Mention rang 1 / rang 2 / early bird / door differences in `lineup_text`, not `description_paragraphs`.
- `ticketing_url` must point at the real buy flow (for Tivoli that's `ticket.tivolivredenburg.nl/nl/buyingflow/tickets/<a>/<b>`), not the event-detail page or the cart/login URL.
- For free / sold-out events without a buy flow, it's acceptable to point `ticketing_url` at the venue's event page so users can still reach the source. Note this choice in the audit report.

### 10. Translation

- Translate source language → English.
- Preserve proper names, album titles, song titles, opus numbers, book titles, and short quoted phrases **verbatim**. Italicise titles (or keep them as-is without ornament) but don't anglicise them.
- Do not translate the `title` field if the event is marketed in its source language (e.g. *Utrechtse Nacht van de Filosofie* stays as-is). Translate the body.

## 2026-04-15 audit — TivoliVredenburg drafts

Five drafts were created by parallel Opus subagents against the real production API on 2026-04-15. They all went to `ready`. Audit below — findings are what the CLI *should have caught and nudged*.

Drafts: `9c55138b` Dirty Dancing · `f51c9297` Nacht Filosofie · `a4fcefbd` Ordinary Elephant · `d1bbb233` Sona Jobarteh · `a71057b5` Janáček Quartet.

### Cross-cutting findings

1. **Paragraph discipline is weak across the board.** Paragraphs routinely run 6+ sentences and 500+ characters (e.g. Nacht Filosofie `[0]` 449 chars / 6 sentences, `[1]` 597 chars / 6 sentences; Janáček `[1]` 545 chars / 6 sentences, `[2]` 742 chars / 7 sentences). Single-idea-per-paragraph discipline was ignored.
2. **Every draft has a logistics paragraph** (`"Doors 19:30, start 20:30..."`) duplicating `lineup_text` + `event_datetime_ranges`. Structural data appears twice. Should be **stripped** from `description_paragraphs`.
3. **Marketing fluff slipped through.** `"Get ready to have the time of your life!"` (Dirty Dancing `[0]`), `"Get ready for a whirlwind evening"` (Nacht Filosofie `[1]`), `"celebrated for her musicianship… distinctive voice, captivating melodies, and elegant stage presence… renowned… illustrious"` (Sona Jobarteh `[2]` & `[1]`). Three banned-phrase categories in three drafts.
4. **No `embed_urls` on any of the 4 music drafts.** Sona Jobarteh has a substantial Spotify / YouTube presence; Ordinary Elephant has a current album; Max Richter / Ruysdael String Quartet are embeddable. Embed discovery was skipped — the CLI didn't require it.
5. **Entities are bloated and under-linked.** Of 28 total entities across 5 drafts, only 6 carry any URL. Most entities are structurally empty — just `{name, entity_type, event_role, description: "short bio"}`.
6. **Venue-room entities appear in 3 of 5 drafts** (`Grote Zaal`, `Hertz`, `TivoliVredenburg — Club Nine`, `TivoliVredenburg - Grote zaal`). Charter §4 forbids.
7. **Non-performing entities appear** (`Dirty Dancing (1987 film)`, `Patrick Swayze`, `Jennifer Grey`, historical composers `Beethoven`/`Janáček`). Charter §4 forbids.
8. **Band-member redundancy** (`Peter Dalmore` + `Crystal Dalmore` as entities alongside the `Ordinary Elephant` duo entity).
9. **Venue / venue-room tags** leak into `tags`: `tivolivredenburg`, `grote zaal`, `club-nine`, `hertz`, `pieces of tomorrow`. Pollutes discovery.
10. **`description` duplicates paragraph content** on most drafts — it should be a 1–2 sentence hook, not a paragraph replica.
11. **Entity `description` contains narrative bios** (40–194 chars of prose per entity). Charter §4 wants this in body copy, entity description staying structural.
12. **Audit currently only checks for presence.** It surfaces "entity has no links" as a warning, but does not catch any of findings 1–4, 6–11.

### Per-draft notes

- **Dirty Dancing (`9c55138b`)** — 6 entities, 1 with links. Non-performer entities: `Dirty Dancing (1987 film)`, `Patrick Swayze`, `Jennifer Grey`, `Grote Zaal`. `performers` is just one string (`"Dirty Dancing In Concert Live Band"`); the actual touring band is not named because the source page didn't surface members. Tags include `tivolivredenburg`, `grote zaal`, `dirty dancing`, `afterparty`. Paragraph `[3]` is logistics. No Spotify/YouTube embed (the 1987 soundtrack is on every platform — headliner embed should have pointed at e.g. the soundtrack album or an official live-show clip).
- **Nacht Filosofie (`f51c9297`)** — 8 entities: 6 philosophers with no links, 1 musician with no links, 1 organiser (Studium Generale) **with** a link. Charter-clean call would be: keep the 1 organiser entity, move the 6 speakers to `performers` + `lineup_text` until we can attach canonical URLs (UU faculty page, personal website). Description paragraphs `[0]` and `[1]` both exceed the 4-sentence cap. `ticketing_url` points at the Tivoli agenda page (acceptable — free + sold out, no buyingflow URL existed).
- **Ordinary Elephant (`a4fcefbd`)** — 4 entities: duo (with 1 link), two band members (0 links, redundant), one venue-room (forbidden). Paragraph `[0]` is an operational note ("rescheduled from 13 May 2026") that belongs in `lineup_text` or a top-level flag. Paragraph `[4]` is the U-pas boilerplate the agent was told to drop. No Spotify/YouTube embed for the duo.
- **Sona Jobarteh (`d1bbb233`)** — Cleanest on entity count (2, one forbidden venue-room). Banned adjectives in `[1]` and `[2]`. Paragraph `[0]` is a 40-char subtitle fragment. No embed — despite the headliner being one of the most embeddable kora artists on Spotify/YouTube. Paragraph `[6]` is pure logistics.
- **Janáček Quartet (`a71057b5`)** — 8 entities: 3 programmed composers (2 dead + 1 living but not present), 1 host-DJ, 1 concert-series "Pieces of Tomorrow", 1 venue-hall "Hertz", plus the actual Ruysdael quartet and guest cellist. Five of eight fail charter §4. The *strong* content here is `lineup_text` — the programme is fully captured. Paragraphs `[0]` and `[4]` are poster taglines. No embed for Max Richter's *Vivaldi Recomposed* or the Ruysdael Quartet.

## CLI improvement roadmap

The audit above is the backlog: each finding is something the CLI should teach or catch. No implementation here — just the direction.

### Stricter, more pedagogical audit (`event-draft-audit.ts`)

Add structural-only checks that implement charter §1–§9 **without** semantic allowlists:

- **Paragraph hygiene:** flag paragraphs with >4 terminal punctuation marks (`.!?`) or >80 words.
- **Logistics duplication:** flag any `description_paragraphs[i]` that contains two or more of the regex hits `doors?`, `start`, `begins?`, `starts?`, `end(s|ing)?`, `location:`, `room:`, or the `lineup_text` substring.
- **Description duplication:** flag if `description` has ≥85% character overlap with `description_paragraphs[0]`.
- **Banned-voice hints:** warning (not error) when banned adjectives/phrases are present. A small regex list is structural, not semantic — it catches voice, not entity classification.
- **Entity underlinked:** flag entities that have `links.length === 0` **and** have no other structural data beyond `{name, entity_type, event_role}`. The fix suggestion should be "move to `performers` or `lineup_text`".
- **Entity/performer ratio:** flag when `entities.length > performers.length * 2` for music events (event_type contains `concert`/`club`/`night`/`festival`).
- **Embed presence for music events:** warn if `event_type` contains `concert` / `club` / `festival` and `embed_urls.length === 0`.
- **Tag hygiene:** warn when any tag equals `venue_name` (case-insensitive) or appears in a small structural list of sub-venue tokens derived from the draft itself (e.g. tokens from `lineup_text` like "grote zaal", "club nine") — this is structural string comparison, not a hardcoded venue allowlist.

All of the above are **warnings**, not hard blocks. The existing soft-warn-on-draft, hard-block-on-publish model stays.

### `drafts guide` (new subcommand)

Prints the charter above (markdown) to stdout. Agents that invoke `--help` aren't guaranteed to scroll; a dedicated `drafts guide` gives them one copy-pasteable document. Could also accept `--section paragraphs|entities|embeds|…`.

### `drafts template` (new subcommand)

Emits a starter JSON with **inline `// field —` comments stripped on parse**, plus a companion `.md` that explains each field referencing the charter. Solves the "agent invents field names" problem (`event_datetime` vs `event_datetime_ranges`) and front-loads the rules.

### Richer `drafts create --help`

Currently the help is just usage. Add a short "Quality checklist" block (8–10 lines) that links to `drafts guide` — enough for an agent reading `--help` only to produce a non-disastrous first draft.

### Audit output: show the fix, not just the problem

Today findings print `field / message / -> action`. Expand `action` with a concrete delta for common cases, e.g. *"Move `Patrick Swayze` out of `entities` — this is a 1987 on-screen actor, not a performer at the 2026 concert. Mention the film cast inline in `description_paragraphs` instead."* The harder cases can be generic, but the common ones (venue entity, redundant band-member entity, logistics paragraph) deserve tailored copy.

### Post-create summary card

After `drafts create` succeeds, print a one-screen summary: paragraph count, entities-with-links ratio, embed count, top 3 audit suggestions, edit URL. Right now agents see the raw CLI response and an audit block; a summary teaches the shape of the ideal draft.

### Stretch: `drafts lint <file>` as a pre-submit hook

Runs `validateEventDraftData` + `auditEventDraftData` on a local JSON without touching the network. Lets agents iterate on `/tmp/event.json` before even authenticating.

### What we are **not** doing

- No LLM / model-driven rewriter inside the CLI. The CLI informs; the agent composes.
- No semantic allowlists for `entity_type`, `event_role`, `tags`, `event_type`. Validation stays structural — the charter teaches.
- No reintroduction of the copywriter / enrichment pipeline, or any async worker that edits drafts after creation.
- No hard blocks in the audit for editorial findings. Structural validation blocks; editorial audit warns.

---

- **Source**: `packages/lp-cli/` (`@localpulse/cli`, TypeScript/Bun). Published to npm as `@localpulse/cli`.
- **Linked globally** via `bun install -g @localpulse/cli`; symlink at `~/.bun/bin/localpulse` points into the repo source — edits to `packages/lp-cli/src/` take effect immediately without re-linking.
- **Config file**: `~/.config/localpulse/config.json`.

## Targeting an API URL

| Priority | Method | Example |
|----------|--------|---------|
| 1 (highest) | Env var | `LP_API_URL=http://localhost:8000 localpulse search "test"` |
| 2 | Persistent config | `localpulse config set api-url http://localhost:8000` |
| 3 (default) | Production | `https://localpulse.nl` (restored by `localpulse config reset`) |

Check current target: `localpulse config` (or `localpulse config --json`).

## Commands quick-ref

| Command | Purpose | Key flags |
|---------|---------|-----------|
| `publish <event.json> <poster> [extra...]` | Publish event + media | `--dry-run`, `--force`, `--json` |
| `drafts list` | List submission drafts | `--status <uploading\|ready\|failed>`, `--json` |
| `drafts create <event.json> <poster> [extra...]` | Create draft without publishing | `--dry-run`, `--force`, `--json` |
| `search <query>` | Search upcoming events | `--city`, `--date`, `--all`, `--limit`, `--json` |
| `edit <poster_id>` | View/update published event (incl. entities) | `--set key=value` (repeatable), `--json` |
| `auth login --token <token>` | Authenticate | `auth status`, `auth logout` |
| `config` | Show/change config | `set api-url <url>`, `reset` |

All commands accept `--json` for structured output.

A quality audit runs before `publish` (blocks unless `--force`) and `drafts create` (warns only).

## Version & updates

- Check version: `localpulse --version`.
- The CLI runs directly from repo source via the Bun symlink. To get the latest version: `cd packages/lp-cli && git pull && bun install` (only needed if dependencies changed; code changes are picked up automatically).
- Build standalone binaries: `cd packages/lp-cli && bun run build` (current platform) or `bun run build:all` (darwin-arm64, darwin-x64, linux-x64) → outputs to `packages/lp-cli/dist/`.

### Stale global symlink gotcha

`~/.bun/bin/localpulse` can end up pointing at the npm-published tarball (`~/.bun/install/global/node_modules/@localpulse/cli`) instead of this repo — for example if someone previously ran `bun install -g @localpulse/cli`. When that happens, locally-added commands (`drafts guide`, `drafts lint`, `drafts delete`, newer audit rules, updated help text) silently go missing and `localpulse --help` shows an older surface than `src/index.ts`. Symptoms: agents report "CLI missing command" and fall back to `bun run src/index.ts` or reading `src/guides/draft-quality.md` directly. Fix: `cd packages/lp-cli && bun link` — re-registers the local package into the same global slot so edits to `src/` apply immediately. Re-check with `localpulse --help` (should list `drafts guide | lint | delete`) and `ls -la ~/.bun/bin/localpulse` (should resolve into `~/.bun/install/global/node_modules/@localpulse/cli → packages/lp-cli`). No automation enforces this today; run `bun link` when in doubt.

## Auth

- Production requires a token: `localpulse auth login --token lp_cli_...`.
- Local dev (`localhost`) skips auth automatically.
- Env override: `LP_TOKEN=<token>` (takes precedence over stored credential).
- Check status: `localpulse auth status` (or `--json`).

## Testing the published CLI against production

The dev symlink (`~/.bun/bin/localpulse`) runs repo source directly. To test the npm-published version without conflicting with the dev setup:

```bash
# 1. Publish latest
cd packages/lp-cli && npm publish

# 2. Run the published version ephemerally (no install conflict)
LP_API_URL=https://localpulse.nl bunx @localpulse/cli@latest search "amsterdam"
LP_API_URL=https://localpulse.nl LP_TOKEN=lp_cli_... bunx @localpulse/cli@latest edit <poster_id> --set title="Test"
```

- `bunx` runs the npm version without touching the dev symlink.
- `LP_API_URL` overrides the persistent config (which may point at localhost) so you don't need to `config reset`.
- `LP_TOKEN` injects auth without storing credentials.
