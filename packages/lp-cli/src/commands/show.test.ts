import { afterAll, beforeAll, describe, expect, it } from "bun:test";

import { parseArgv } from "../lib/runtime";
import { runShow } from "./show";

let server: ReturnType<typeof Bun.serve>;
let baseUrl: string;

beforeAll(() => {
  server = Bun.serve({
    port: 0,
    fetch(req) {
      const url = new URL(req.url);
      if (url.pathname === "/api/events/pid-1") {
        return Response.json({
          poster: { poster_id: "pid-1", file_path: "a.jpg", status: "compiled" },
          event: { event_id: 1, title: "Jazz Night", description: "Live trio." },
          entities: [],
          poster_url: "https://images.localpulse.nl/a.jpg",
          poster_media: [],
          venue_name: "Bimhuis",
          venue_city: "Amsterdam",
          venue_maps_url: null,
        });
      }
      return Response.json({ detail: "Not found", code: "event_not_found" }, { status: 404 });
    },
  });
  baseUrl = `http://127.0.0.1:${server.port}`;
});

afterAll(() => {
  server.stop();
});

describe("runShow", () => {
  it("fetches and prints event JSON", async () => {
    const chunks: string[] = [];
    const origWrite = process.stdout.write.bind(process.stdout);
    process.stdout.write = ((chunk: string | Uint8Array) => {
      chunks.push(typeof chunk === "string" ? chunk : new TextDecoder().decode(chunk));
      return true;
    }) as typeof process.stdout.write;
    try {
      await runShow(parseArgv(["pid-1", "--json"]), { api_url: baseUrl });
    } finally {
      process.stdout.write = origWrite;
    }
    const parsed = JSON.parse(chunks.join(""));
    expect(parsed.status).toBe("success");
    expect(parsed.code).toBe("event_show");
    expect(parsed.event.title).toBe("Jazz Night");
  });
});
