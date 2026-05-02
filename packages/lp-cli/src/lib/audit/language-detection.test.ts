import { describe, expect, it } from "bun:test";

import { detectNonEnglish } from "./language-detection";

// Cases ported from `.local/lang-detection-probe/probe3.ts`. Each one pins
// the exact decision so a future `franc-min` upgrade that flips a case
// fails loudly instead of silently changing audit behaviour.

describe("detectNonEnglish", () => {
  it("flags a Dutch full paragraph", () => {
    expect(
      detectNonEnglish(
        "Eén van de meest invloedrijke artiesten uit Brazilië komt naar Nederland. Vanavond brengt hij zijn nieuwe plaat naar Melkweg, met een band die de wortels van zijn werk laat horen.",
      ),
    ).toBe("not-en");
  });

  it("flags a single-sentence Dutch fragment", () => {
    expect(
      detectNonEnglish(
        "Eén van de meest invloedrijke artiesten uit Brazilië komt naar Nederland.",
      ),
    ).toBe("not-en");
  });

  it("passes a full English paragraph", () => {
    expect(
      detectNonEnglish(
        "One of the most influential artists from Brazil comes to the Netherlands. Tonight he brings his new record to Melkweg, with a band that highlights the roots of his work.",
      ),
    ).toBe("en");
  });

  it("passes English that quotes a Dutch album title in italics", () => {
    expect(
      detectNonEnglish(
        "She returns to the stage with songs from her new album *Iemand Die Op Sarah Lijkt*, joined by a six-piece band.",
      ),
    ).toBe("en");
  });

  it("passes English with foreign proper names and opus numbers", () => {
    expect(
      detectNonEnglish(
        "The trio performs Bach — Chaconne in d-moll alongside new commissions by Jörg Widmann and Caroline Shaw. The programme closes with a quiet encore from the Goldberg Variations.",
      ),
    ).toBe("en");
  });

  it("flags a Spanish body", () => {
    expect(
      detectNonEnglish(
        "Una noche de tango en vivo con bailarines invitados de Buenos Aires. La orquesta repasa clásicos de Piazzolla y nuevas obras escritas para esta gira europea.",
      ),
    ).toBe("not-en");
  });

  it("flags a French body", () => {
    expect(
      detectNonEnglish(
        "Un concert exceptionnel autour des chansons de Brel et Brassens, accompagné par un quatuor à cordes. Une soirée intime, suivie d'un échange avec le public.",
      ),
    ).toBe("not-en");
  });

  it("flags a Portuguese body", () => {
    expect(
      detectNonEnglish(
        "Uma noite de bossa nova e samba com convidados especiais do Rio de Janeiro. A banda apresenta canções do novo álbum, gravado ao vivo no Theatro Municipal.",
      ),
    ).toBe("not-en");
  });

  it("flags a German body", () => {
    expect(
      detectNonEnglish(
        "Ein Abend mit Liedern aus dem neuen Album. Die Band spielt im Quartett, begleitet von einem Streicherensemble aus Berlin.",
      ),
    ).toBe("not-en");
  });

  it("flags an Italian body", () => {
    expect(
      detectNonEnglish(
        "Una serata di musica classica con il quartetto d'archi di Milano. Il programma include opere di Vivaldi, Boccherini e Respighi.",
      ),
    ).toBe("not-en");
  });

  it("skips an empty string", () => {
    expect(detectNonEnglish("")).toBe("skip");
  });

  it("skips a fragment shorter than MIN_LEN (12 chars)", () => {
    expect(detectNonEnglish("Doors at 8pm")).toBe("skip");
  });

  it("passes a short English sentence above MIN_LEN", () => {
    expect(
      detectNonEnglish(
        "Doors open at 8pm; the support act starts at 8:30 and the headliner takes the stage at 9:30.",
      ),
    ).toBe("en");
  });

  it("flags a single-block paragraph that mixes English hook + Dutch body", () => {
    expect(
      detectNonEnglish(
        "An evening of stories, rhythms and special guests. Eén van de meest invloedrijke artiesten uit Brazilië komt naar Nederland en speelt vanavond in Melkweg.",
      ),
    ).toBe("not-en");
  });

  it("flags Dutch prose that contains English loanwords (doors, show, sold out)", () => {
    expect(
      detectNonEnglish(
        "Tickets zijn vanaf vrijdag verkrijgbaar via de website. De doors gaan open om 19:30 en de show begint om 20:30. Sold out shows worden niet verlengd.",
      ),
    ).toBe("not-en");
  });

  it("passes English copy with quoted French titles (carve-out via *…*)", () => {
    expect(
      detectNonEnglish(
        "Tonight's programme opens with the world premiere of a piece titled *Tussen Licht en Donker*, written for solo cello and electronics. The composer joins the cellist on stage for a brief Q&A after the performance.",
      ),
    ).toBe("en");
  });

  it("passes English with heavy proper-noun density (band names)", () => {
    expect(
      detectNonEnglish(
        "Joining the bill: Wilco, Yo La Tengo, Phoebe Bridgers, and a surprise opener from the Big Thief camp. Doors at seven, support starts at eight.",
      ),
    ).toBe("en");
  });

  it("flags a ~50-char Dutch body", () => {
    expect(detectNonEnglish("Een avond vol bijzondere gasten en nieuwe nummers.")).toBe(
      "not-en",
    );
  });

  it("passes a ~50-char English body", () => {
    expect(detectNonEnglish("An evening of new songs with several special guests.")).toBe(
      "en",
    );
  });

  it("passes English with a German opus marker and a Dutch venue name", () => {
    expect(
      detectNonEnglish(
        "The ensemble performs Brahms' Klavierquintett in f-moll at Concertgebouw, followed by an encore from the new chamber suite.",
      ),
    ).toBe("en");
  });

  it("skips a stage-credit fragment under MIN_LEN", () => {
    expect(detectNonEnglish("Wilco · Yo La Tengo")).toBe("skip");
  });

  it("flags Dutch prose with English-named acts in the lineup", () => {
    expect(
      detectNonEnglish(
        "Op het podium vanavond: The Smashing Pumpkins, Pavement en Slowdive. De doors gaan open om half acht en de show begint om negen uur.",
      ),
    ).toBe("not-en");
  });

  it("passes English with quoted French titles in straight quotes", () => {
    expect(
      detectNonEnglish(
        'The recital includes Debussy\'s "Clair de lune" and Ravel\'s "Pavane pour une infante défunte", alongside premieres from two London-based composers.',
      ),
    ).toBe("en");
  });

  // franc-min's trigram model false-positives on short English
  // fragments using verbs whose trigrams overlap Dutch ("opens",
  // "closes", "bill"). The Germanic override demotes nld/swe/...
  // → en when no strong function word for that language is present.
  it("passes 'Support opens, headliner closes.' (English verb false-positive)", () => {
    expect(
      detectNonEnglish("Support opens, headliner closes. All standing."),
    ).toBe("en");
  });

  it("passes 'Top of the bill, support second.' (English idiom)", () => {
    expect(
      detectNonEnglish(
        "Top of the bill, support second. Doors at half eight, music at nine.",
      ),
    ).toBe("en");
  });

  it("still flags Dutch even when carrying English loanwords (override only fires without a strong Dutch token)", () => {
    expect(
      detectNonEnglish(
        "De doors gaan open om 19:30. Het is een avond met bijzondere gasten.",
      ),
    ).toBe("not-en");
  });

  // The Dutch stoplist must not include `door` — common English event
  // copy ("Doors open at 8pm; door price 15") should not satisfy
  // hasStrongDutchToken and lock the override out.
  it("passes English event copy that mentions doors", () => {
    expect(
      detectNonEnglish(
        "Doors open at 8pm; door price is 15. Two opening acts and a long headline set.",
      ),
    ).toBe("en");
  });
});
