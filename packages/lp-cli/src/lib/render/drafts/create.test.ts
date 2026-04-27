import { describe, expect, it } from "bun:test";

import { makeStyles } from "../styles";
import { formatCreateDryRun, formatDraftCreated } from "./create";

const STYLES_OFF = makeStyles(false);
const STYLES_ON = makeStyles(true);

describe("formatDraftCreated", () => {
  it("uses the 'created' phrasing on a fresh draft", () => {
    const out = formatDraftCreated({
      draftId: "id-1",
      collided: false,
      baseUrl: "https://localpulse.nl",
      styles: STYLES_OFF,
    });
    expect(out).toContain("Draft created: id-1");
    expect(out).toContain("Status: ready (not published)");
    expect(out).toContain("https://localpulse.nl/publish/edit/id-1");
  });

  it("uses the 'reused' phrasing on a poster-hash collision", () => {
    const out = formatDraftCreated({
      draftId: "id-2",
      collided: true,
      baseUrl: "https://localpulse.nl",
      styles: STYLES_OFF,
    });
    expect(out).toContain("Draft reused: id-2");
    expect(out).toContain("(existing match by poster hash)");
  });

  it("emits ANSI when styles enabled", () => {
    expect(
      formatDraftCreated({
        draftId: "id-1",
        collided: false,
        baseUrl: "https://x.test",
        styles: STYLES_ON,
      }),
    ).toContain("\x1b[");
  });
});

describe("formatCreateDryRun", () => {
  it("renders title + venue + media + API summary", () => {
    const out = formatCreateDryRun({
      eventJsonPath: "ev.json",
      title: "Show",
      venue: "dB's",
      primaryMedia: "p.jpg",
      extraCount: 0,
      apiUrl: "http://localhost:8080",
      styles: STYLES_OFF,
    });
    expect(out).toContain("Dry run passed: ev.json");
    expect(out).toContain("Title:  Show");
    expect(out).toContain("Venue:  dB's");
    expect(out).toContain("Media:  p.jpg");
    expect(out).not.toContain("(+");
  });

  it("appends extras count when present", () => {
    const out = formatCreateDryRun({
      eventJsonPath: "ev.json",
      title: "Show",
      venue: "dB's",
      primaryMedia: "p.jpg",
      extraCount: 2,
      apiUrl: "x",
      styles: STYLES_OFF,
    });
    expect(out).toContain("Media:  p.jpg (+2 extra)");
  });
});
