/**
 * Minimal CLI-input event payload (`EventInputObjectSchema`) that
 * passes the input schema, audits clean after `mapInputToWire`, and is
 * served from `/.well-known/localpulse/event-example.json` as the
 * agent's "copy → edit → drafts lint → events publish" starting point.
 * The publish skill body (`skill-content.ts`) explicitly tells agents
 * to copy this body and run `localpulse drafts lint event.json`, so
 * the shape MUST match what the CLI accepts as input — i.e. the
 * three-slot `description: {intro, lineup_focus, experience_focus}`
 * block, not the flat wire shape the backend persists. The CLI flattens
 * the slots into wire shape at the request boundary.
 *
 * `event_datetime_ranges` is generated relative to `now` so the example
 * never rots into "all past" and gets rejected by the audit gate. Update
 * the rest of this fixture whenever a required field is added to the
 * input schema or a new audit category appears — the linked tests
 * assert the example still passes both gates.
 */

// How far in the future to place the example start datetime. Far enough
// that a cached/long-lived served body stays valid, close enough that
// agents reading the example see plausible dates (not a sentinel decade).
const EVENT_EXAMPLE_START_OFFSET_DAYS = 180;
const EVENT_EXAMPLE_DURATION_MINUTES = 90;
// Evening slot (20:30) in Europe/Amsterdam local time. The generated ISO
// string uses `+02:00` year-round for stability; the audit only checks
// "current or future", not the zone offset's DST correctness.
const EVENT_EXAMPLE_START_HOUR = 20;
const EVENT_EXAMPLE_START_MINUTE = 30;

function pad2(n: number): string {
  return n.toString().padStart(2, "0");
}

function toLocalIso(date: Date): string {
  return `${date.getUTCFullYear()}-${pad2(date.getUTCMonth() + 1)}-${pad2(
    date.getUTCDate(),
  )}T${pad2(date.getUTCHours())}:${pad2(date.getUTCMinutes())}:00+02:00`;
}

function buildEventDatetimeRange(now: Date): { start: string; stop: string } {
  const start = new Date(
    Date.UTC(
      now.getUTCFullYear(),
      now.getUTCMonth(),
      now.getUTCDate() + EVENT_EXAMPLE_START_OFFSET_DAYS,
      EVENT_EXAMPLE_START_HOUR,
      EVENT_EXAMPLE_START_MINUTE,
      0,
      0,
    ),
  );
  const stop = new Date(
    start.getTime() + EVENT_EXAMPLE_DURATION_MINUTES * 60 * 1000,
  );
  return { start: toLocalIso(start), stop: toLocalIso(stop) };
}

export function buildEventExample(now: Date = new Date()) {
  return {
    title: "Sona Jobarteh — kora and voice",
    venue_name: "TivoliVredenburg",
    venue_city: "Utrecht",
    event_type: "concert",
    event_datetime_ranges: [buildEventDatetimeRange(now)],
    description: {
      intro:
        "Sona Jobarteh brings her band and her debut record into Utrecht's main hall for an attentive sit-down evening.",
      lineup_focus:
        "She is the first woman to work professionally in the griot kora tradition, a lineage that includes her grandfather Amadu Bansang Jobarteh. The evening leans on Mandinka song forms that shape her writing. Set lists pull from Fasiya alongside unreleased material from the 2024 tour.",
      experience_focus:
        "Acoustic kora and vocals lead against a small rhythm section. The room is programmed for attentive listening, not a club crowd. Tivoli's Grote zaal fills early on weeknights, so plan for the queue.",
    },
    performers: ["Sona Jobarteh"],
    lineup_text:
      "Solo headline set running approximately ninety minutes, with no opening act.",
    tags: ["utrecht", "concert", "kora", "west-african"],
    pricing: { free: false, amount: 32, currency: "EUR" },
    ticketing_url: "https://www.tivolivredenburg.nl/agenda/sona-jobarteh/",
    is_music_event: true,
    embed_urls: [
      {
        url: "https://open.spotify.com/artist/3ZIv1HLbLMm9CrlUq6X9KK",
        platform: "spotify" as const,
      },
    ],
    entities: [
      {
        name: "Sona Jobarteh",
        entity_type: "musician",
        event_role: "headliner",
        description:
          "Gambian-British kora player and vocalist; first woman to work professionally in the griot kora tradition.",
        links: [
          { type: "website", url: "https://sonajobarteh.com" },
          {
            type: "spotify",
            url: "https://open.spotify.com/artist/3ZIv1HLbLMm9CrlUq6X9KK",
          },
        ],
      },
    ],
  };
}
