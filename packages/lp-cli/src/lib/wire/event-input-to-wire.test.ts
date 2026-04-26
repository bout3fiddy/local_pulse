import { describe, expect, it } from "bun:test";

import type { EventInput } from "../schema/event-input";
import { mapInputToWire } from "./event-input-to-wire";

const VALID_INPUT: EventInput = {
  title: "Omar Souleyman",
  venue_name: "Melkweg",
  venue_city: "Amsterdam",
  event_type: "concert",
  tags: ["dabke", "techno", "energetic"],
  description: {
    intro:
      "The Syrian dabke phenomenon returns to Amsterdam with a live band and a new programme of Damascus-via-diaspora dance music.",
    lineup_focus:
      "Souleyman first toured Western audiences after a compilation lifted his cassette catalogue out of Hasakah weddings. The set leans into the keyboard-and-saz duo format that drove his early international releases. Expect mejwiz lines doubled by trance synths, dabke breakdowns, and the kind of percussive lock that asks the room to keep up. The pacing is built for sweat, not contemplation.",
    experience_focus:
      "The new live band carries an Amsterdam string quartet adapting the call-and-response sections, plus two longtime collaborators on percussion. Set times run roughly seventy minutes with a short interlude. Doors are at the front of the Melkweg Max room, with the bar staying open through the set. Bring earplugs and a willingness to move.",
  },
  performers: ["Omar Souleyman"],
  lineup_text: "Omar Souleyman with full live band, plus a local opener confirmed closer to the date.",
  pricing: { free: false, amount: 18, currency: "EUR" },
  embed_urls: [
    { url: "https://open.spotify.com/artist/0wbV1wgB1IpDFvPI8jUyak", platform: "spotify" },
  ],
  ticketing_url: "https://example.com/tickets",
  entities: [
    {
      name: "Omar Souleyman",
      entity_type: "musician",
      event_role: "headliner",
      description: "Syrian dabke vocalist.",
      links: [
        { url: "https://open.spotify.com/artist/0wbV1wgB1IpDFvPI8jUyak", type: "spotify" },
      ],
    },
  ],
  is_cancelled: false,
  is_sold_out: false,
  is_postponed: false,
  is_music_event: true,
  event_datetime_ranges: [
    { start: "2027-05-21T20:00:00+02:00", stop: "2027-05-21T23:00:00+02:00" },
  ],
};

describe("mapInputToWire", () => {
  it("flattens the description block into description + description_paragraphs", () => {
    const wire = mapInputToWire(VALID_INPUT);
    expect(wire.description).toBe(VALID_INPUT.description.intro);
    expect(wire.description_paragraphs).toEqual([
      VALID_INPUT.description.lineup_focus,
      VALID_INPUT.description.experience_focus,
    ]);
  });

  it("preserves every other field unchanged", () => {
    const wire = mapInputToWire(VALID_INPUT);
    expect(wire.title).toBe(VALID_INPUT.title);
    expect(wire.venue_name).toBe(VALID_INPUT.venue_name);
    expect(wire.venue_city).toBe(VALID_INPUT.venue_city);
    expect(wire.event_type).toBe(VALID_INPUT.event_type);
    expect(wire.tags).toEqual(VALID_INPUT.tags);
    expect(wire.performers).toEqual(VALID_INPUT.performers);
    expect(wire.lineup_text).toBe(VALID_INPUT.lineup_text);
    expect(wire.pricing).toEqual(VALID_INPUT.pricing);
    expect(wire.embed_urls).toEqual(VALID_INPUT.embed_urls);
    expect(wire.ticketing_url).toBe(VALID_INPUT.ticketing_url);
    expect(wire.entities).toEqual(VALID_INPUT.entities);
    expect(wire.is_music_event).toBe(true);
    expect(wire.event_datetime_ranges).toEqual(VALID_INPUT.event_datetime_ranges);
  });

  it("does not leave a nested description object on the wire", () => {
    const wire = mapInputToWire(VALID_INPUT);
    expect(typeof wire.description).toBe("string");
    expect(Array.isArray(wire.description_paragraphs)).toBe(true);
    expect(wire.description_paragraphs).toHaveLength(2);
  });
});
