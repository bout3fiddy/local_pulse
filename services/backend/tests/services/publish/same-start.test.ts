import { describe, expect, test } from "bun:test";

import { canonicalUrl, compareSameStart, findSameStart, foldText } from "../../../src/services/publish/same-start";

const event = (title: string, venue: string, url: string | null = null, city = "Amsterdam") => ({
  title,
  venue_name: venue,
  venue_city: city,
  ticketing_url: url,
});

describe("compareSameStart", () => {
  test("same title and venue is a duplicate whatever the ticket links say", () => {
    expect(
      compareSameStart(
        event("Eva van Manen", "Cinetol", "https://www.cinetol.nl/events/eva-van-manen"),
        event("Eva van Manen", "Cinetol", "https://cinetol.stager.co/shop/events/111662438"),
      ),
    ).toBe("duplicate");
  });

  test("ignores case, accents, punctuation and a longer venue name", () => {
    expect(
      compareSameStart(
        event("CLUBNACHT / askmelater", "Comedy Café"),
        event("Clubnacht: askmelater", "Comedy Cafe Amsterdam"),
      ),
    ).toBe("duplicate");
  });

  test("a title that only gains words is a duplicate without a shared link", () => {
    expect(
      compareSameStart(event("Hedda Gabber (Studio Deddens)", "Kikker"), event("Hedda Gabber", "Theater Kikker")),
    ).toBe("duplicate");
    expect(
      compareSameStart(event("Hedda Gabber (Studio Deddens)", "Kikker"), event("Hedda Gabber", "Carré")),
    ).toBe("distinct");
    expect(compareSameStart(event("Dog Man: The Musical", "K"), event("Shrek: The Musical", "K"))).not.toBe("duplicate");
  });

  test("same link and a title that only gains words is a duplicate", () => {
    expect(
      compareSameStart(
        event("Paradiso Presenteert: The Delines", "Het Zonnehuis", "https://t.nl/a/"),
        event("The Delines", "Het Zonnehuis", "https://www.t.nl/a?utm_source=x"),
      ),
    ).toBe("duplicate");
  });

  test("reworded title at the same venue is only flagged", () => {
    expect(
      compareSameStart(
        event("Speuren en kleuren in het Grachtenmuseum", "Grachtenmuseum"),
        event("Speuren en Kleuren: Christmas Holiday Quest", "Grachtenmuseum"),
      ),
    ).toBe("review");
  });

  test("same title at an unrelated venue is only flagged", () => {
    expect(compareSameStart(event("Scientist", "Paradiso"), event("Scientist", "Tolhuistuin"))).toBe("review");
  });

  test("different numbers, cities or titles stay distinct", () => {
    expect(
      compareSameStart(event("Familiecarrousel 4+", "K"), event("Familiecarrousel 6+", "K")),
    ).toBe("distinct");
    expect(
      compareSameStart(event("Pub Quiz", "The Crown"), event("Pub Quiz", "The Crown", null, "London")),
    ).toBe("distinct");
    expect(compareSameStart(event("Club Kid", "K"), event("Wild Horse Nine", "K"))).toBe("distinct");
  });

  test("titles without letters or digits never match", () => {
    expect(compareSameStart(event("!!!", "K"), event("???", "K"))).toBe("distinct");
  });
});

describe("findSameStart", () => {
  const run = {
    poster_id: "run",
    ...event("Masters of Comedy", "Comedy Café"),
    starts: [new Date("2026-12-26T20:00:00Z"), new Date("2026-12-27T20:00:00Z")],
  };
  const find = (starts: string[], rows: unknown[] = [run], title = "Masters of Comedy") => {
    const conn = { unsafe: async () => rows } as unknown as Parameters<typeof findSameStart>[0];
    return findSameStart(conn, { ...event(title, "Comedy Café"), starts });
  };

  test("one night of a live run is a duplicate", async () => {
    const found = await find(["2026-12-27T21:00:00+01:00"]);
    expect(found.duplicate?.poster_id).toBe("run");
    expect(found.liveStarts).toEqual(["2026-12-27T21:00:00+01:00"]);
  });

  test("a longer run reports only the nights already live", async () => {
    const found = await find(["2026-12-27T21:00:00+01:00", "2026-12-28T21:00:00+01:00"]);
    expect(found.liveStarts).toEqual(["2026-12-27T21:00:00+01:00"]);
  });

  test("nights spread over several live listings are all found", async () => {
    const second = { ...run, poster_id: "b", starts: ["2026-12-28T20:00:00Z"] };
    const found = await find(["2026-12-27T20:00:00Z", "2026-12-28T20:00:00Z"], [run, second]);
    expect(found.liveStarts).toHaveLength(2);
  });

  test("another title is not a duplicate and blocks no dates", async () => {
    const found = await find(["2026-12-27T20:00:00Z"], [run], "Wild Horse Nine");
    expect(found).toEqual({ duplicate: null, liveStarts: [], review: [] });
  });

  test("an event without a readable start is not looked up", async () => {
    expect((await find(["soon"])).duplicate).toBeNull();
  });
});

describe("normalizers", () => {
  test("canonicalUrl drops scheme, www, fragment, slash and tracking only", () => {
    expect(canonicalUrl("http://www.a.nl/x/?_gl=1&id=7#tickets")).toBe("a.nl/x?id=7");
    expect(canonicalUrl("https://a.nl/koop?programid=1")).not.toBe(canonicalUrl("https://a.nl/koop?programid=2"));
    expect(canonicalUrl("  ")).toBeNull();
  });

  test("foldText keeps non-Latin letters", () => {
    expect(foldText("Café — Ночь!")).toBe("cafe ночь");
  });
});
