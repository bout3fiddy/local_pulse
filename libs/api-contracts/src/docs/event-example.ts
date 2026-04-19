/**
 * Minimal `EventDraftData` payload that passes both `EventDraftDataSchema`
 * (structural) and the editorial audit (`AUDIT_CHECKS`). Served verbatim from
 * `/.well-known/localpulse/event-example.json` so an agent can copy a known-good
 * starting point before fetching the JSON Schema.
 *
 * Update this whenever a required field is added to the schema or a new audit
 * category appears — the linked tests assert the example still passes both
 * gates.
 */
export const EVENT_EXAMPLE = {
  title: "Sona Jobarteh — kora and voice",
  venue_name: "TivoliVredenburg",
  venue_city: "Utrecht",
  event_type: "concert",
  event_datetime_ranges: [
    { start: "2026-09-15T20:30:00+02:00", stop: "2026-09-15T22:00:00+02:00" },
  ],
  description:
    "Sona Jobarteh plays her first Utrecht show in Grote zaal, drawing on Fasiya (2011) and the 2024 touring band.",
  description_paragraphs: [
    "She is the first woman to work professionally in the griot kora tradition, and the evening leans on the Mandinka song forms that shape her writing.",
    "Acoustic kora and vocals are foregrounded against a small rhythm section, with material drawn mostly from her debut record.",
  ],
  performers: ["Sona Jobarteh"],
  lineup_text: "Solo headline set, ~90 minutes, no opener.",
  tags: ["utrecht", "concert", "kora", "west-african"],
  pricing: { free: false, amount: 32, currency: "EUR" },
  ticketing_url: "https://www.tivolivredenburg.nl/agenda/sona-jobarteh-15-09-2026/",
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
} as const;
