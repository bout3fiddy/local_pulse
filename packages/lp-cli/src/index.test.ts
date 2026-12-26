import { afterAll, beforeAll, describe, expect, it } from "bun:test";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

const cwd = new URL("..", import.meta.url).pathname;

let server: ReturnType<typeof Bun.serve>;
let baseUrl: string;
let tempConfigDir: string;

beforeAll(async () => {
  tempConfigDir = await mkdtemp(join(tmpdir(), "lp-cli-test-"));
  server = Bun.serve({
    port: 0,
    fetch(req) {
      const url = new URL(req.url);
      if (url.pathname === "/catalog.json") {
        return Response.json({
          total_events: 12,
          total_cities: 2,
          mcp_url: "https://localpulse.nl/mcp",
          cities: [
            {
              city: "Amsterdam",
              slug: "amsterdam",
              country: "Netherlands",
              venue_count: 5,
              today_count: 2,
              tomorrow_count: 1,
              next_week_count: 6,
              upcoming_count: 8,
              json_url: "/amsterdam.json",
              ics_url: "/amsterdam.ics",
            },
            {
              city: "Utrecht",
              slug: "utrecht",
              country: "Netherlands",
              venue_count: 2,
              today_count: 0,
              tomorrow_count: 1,
              next_week_count: 3,
              upcoming_count: 4,
              json_url: "/utrecht.json",
              ics_url: "/utrecht.ics",
            },
          ],
        });
      }
      if (url.pathname === "/api/events") {
        const city = url.searchParams.get("city");
        const free = url.searchParams.get("free");
        const events = [
          {
            poster_id: "11111111-1111-4111-8111-111111111111",
            title: "Club Night",
            schedule: null,
            event_datetime: "2026-06-01T22:00:00+02:00",
            event_datetimes: null,
            venue_name: "Garage Noord",
            venue_city: city ?? "Amsterdam",
            venue_maps_url: null,
            performers: null,
            pricing: free === "true" ? { free: true } : { free: false, amount: 15, currency: "EUR" },
            tags: ["techno"],
            event_type: url.searchParams.get("kind") ?? "club",
            poster_url: "https://images.localpulse.nl/a.jpg",
            poster_media: [],
            embed_urls: [],
            ticketing_url: null,
            is_recurring: false,
            recurrence_pattern: null,
            is_multi_day: false,
            is_series_instance: false,
            series_name: null,
            is_rejected: false,
            rejection_reason: null,
            rejection_details: null,
          },
        ];
        return Response.json({
          events,
          count: events.length,
          has_more: false,
          offset: Number(url.searchParams.get("offset") ?? 0),
          limit: Number(url.searchParams.get("limit") ?? 50),
          next_offset: null,
        });
      }
      if (url.pathname === "/api/events/11111111-1111-4111-8111-111111111111") {
        return Response.json({
          poster: {
            poster_id: "11111111-1111-4111-8111-111111111111",
            file_path: "a.jpg",
            status: "compiled",
            ticketing_url: "https://tickets.example.com/1",
          },
          event: {
            event_id: 1,
            title: "Club Night",
            description: "Late night electronics.",
            schedule: null,
            event_datetime: "2026-06-01T22:00:00+02:00",
            event_datetimes: null,
            performers: ["DJ A"],
            pricing: { free: false, amount: 15, currency: "EUR" },
            tags: ["techno"],
            event_type: "club",
            event_page_url: null,
            recurrence_pattern: null,
            series_name: null,
          },
          entities: [],
          poster_url: "https://images.localpulse.nl/a.jpg",
          poster_media: [],
          venue_name: "Garage Noord",
          venue_city: "Amsterdam",
          venue_maps_url: null,
        });
      }
      if (url.pathname.startsWith("/api/events/")) {
        return Response.json(
          { detail: "Event not found", code: "event_not_found" },
          { status: 404 },
        );
      }
      return new Response("Not found", { status: 404 });
    },
  });
  baseUrl = `http://127.0.0.1:${server.port}`;
});

afterAll(async () => {
  server.stop();
  await rm(tempConfigDir, { recursive: true, force: true });
});

async function runCli(
  ...args: string[]
): Promise<{ exitCode: number; stdout: string; stderr: string }> {
  const proc = Bun.spawn({
    cmd: ["bun", "run", "src/index.ts", ...args],
    cwd,
    stdout: "pipe",
    stderr: "pipe",
    env: {
      ...process.env,
      LP_API_URL: baseUrl,
      XDG_CONFIG_HOME: tempConfigDir,
    } as Record<string, string>,
  });
  const [exitCode, stdout, stderr] = await Promise.all([
    proc.exited,
    new Response(proc.stdout).text(),
    new Response(proc.stderr).text(),
  ]);
  return { exitCode, stdout, stderr };
}

describe("localpulse read-only CLI", () => {
  it("shows root help with cities, events list, events show, config and zero write commands", async () => {
    const { exitCode, stdout } = await runCli("--help");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("cities");
    expect(stdout).toContain("events list");
    expect(stdout).toContain("events show");
    expect(stdout).toContain("config");
    expect(stdout).not.toMatch(/\bauth\b/);
    expect(stdout).not.toContain("drafts");
    expect(stdout).not.toContain("publish");
    expect(stdout).not.toContain("search");
  });

  it("prints version 0.20.0", async () => {
    const { exitCode, stdout } = await runCli("--version");
    expect(exitCode).toBe(0);
    expect(stdout.trim()).toBe("0.20.0");
  });

  it("rejects removed commands (auth, drafts, publish, search)", async () => {
    for (const cmd of ["auth", "drafts", "publish", "search"]) {
      const { exitCode, stderr } = await runCli(cmd);
      expect(exitCode).toBe(1);
      expect(stderr).toContain(`Unknown command: ${cmd}`);
    }
  });

  it("lists cities in human, --json, and --quiet modes", async () => {
    const human = await runCli("cities");
    expect(human.exitCode).toBe(0);
    expect(human.stdout).toContain("Amsterdam");
    expect(human.stdout).toContain("/amsterdam.json");

    const json = await runCli("cities", "--json");
    expect(json.exitCode).toBe(0);
    const env = JSON.parse(json.stdout);
    expect(env.status).toBe("success");
    expect(env.code).toBe("cities_listed");
    expect(env.total_events).toBe(12);
    expect(env.cities).toHaveLength(2);

    const quiet = await runCli("cities", "--quiet");
    expect(quiet.exitCode).toBe(0);
    expect(quiet.stdout.trim().split("\n")).toEqual(["amsterdam", "utrecht"]);
  });

  it("lists events with filters in human, --json, and --quiet modes", async () => {
    const res = await runCli(
      "events",
      "list",
      "--city",
      "amsterdam",
      "--kind",
      "club",
      "--free",
      "--limit",
      "250",
      "--offset",
      "10",
      "--json",
    );
    expect(res.exitCode).toBe(0);
    const env = JSON.parse(res.stdout);
    expect(env.status).toBe("success");
    expect(env.code).toBe("events_listed");
    expect(env.limit).toBe(250);
    expect(env.offset).toBe(10);
    expect(env.events[0].pricing.free).toBe(true);

    const quiet = await runCli("events", "list", "--quiet");
    expect(quiet.exitCode).toBe(0);
    expect(quiet.stdout.trim()).toBe("11111111-1111-4111-8111-111111111111");
  });

  it("shows one event and exits 6 on 404", async () => {
    const ok = await runCli("events", "show", "11111111-1111-4111-8111-111111111111", "--json");
    expect(ok.exitCode).toBe(0);
    const env = JSON.parse(ok.stdout);
    expect(env.status).toBe("success");
    expect(env.code).toBe("event_show");
    expect(env.event.title).toBe("Club Night");

    const missing = await runCli("events", "show", "99999999-9999-4999-8999-999999999999", "--json");
    expect(missing.exitCode).toBe(6);
    expect(JSON.parse(missing.stdout).code).toBe("not_found");
  });
});
