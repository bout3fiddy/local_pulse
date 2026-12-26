import { describe, expect, test } from "bun:test";

import { canonicalUrl, compareSameStart, foldText } from "../../../src/services/publish/same-start";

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
