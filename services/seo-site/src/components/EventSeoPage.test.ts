import { describe, expect, it } from "bun:test";
import { resolveVenueAddressLine } from "./EventSeoPage";

describe("resolveVenueAddressLine", () => {
  it("returns null when the address is empty", () => {
    expect(resolveVenueAddressLine("", "Club")).toBeNull();
    expect(resolveVenueAddressLine("   ", "Club")).toBeNull();
  });

  it("returns null when address and venue name are the same", () => {
    expect(resolveVenueAddressLine("Main Hall", "Main Hall")).toBeNull();
    expect(resolveVenueAddressLine(" Main Hall ", "Main Hall")).toBeNull();
  });

  it("returns the normalized address when it differs from venue name", () => {
    expect(resolveVenueAddressLine("Street 12, City", "Main Hall")).toBe("Street 12, City");
  });
});
