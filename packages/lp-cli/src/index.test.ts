import { createHash } from "node:crypto";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { describe, expect, it } from "bun:test";

import { validateEventDraftData } from "@localpulse/api-contracts";

import { computeEventHash } from "./lib/audit";
import { ENV_DISABLE_LIVENESS_PROBES } from "./lib/audit/embed-url-liveness";

const cwd = new URL("..", import.meta.url).pathname;

function runCli(...args: string[]): { exitCode: number; stdout: string; stderr: string } {
  return runCliWithEnv({}, ...args);
}

function runCliWithEnv(
  envOverrides: Record<string, string>,
  ...args: string[]
): { exitCode: number; stdout: string; stderr: string } {
  const result = Bun.spawnSync({
    cmd: ["bun", "run", "src/index.ts", ...args],
    cwd,
    stdout: "pipe",
    stderr: "pipe",
    // Disable embed liveness probes by default for the test suite.
    // Real Spotify/SoundCloud/YouTube/Bandcamp calls would make
    // `runCli` non-deterministic; the audit's network behaviour is
    // exercised separately in `embed-url-liveness.test.ts` (mocked)
    // and `embed-url-liveness.network.test.ts` (live network).
    //
    // `NODE_ENV=test` is required — the CLI honours
    // `ENV_DISABLE_LIVENESS_PROBES` only under the test runner, so a
    // production environment with the variable set does NOT bypass
    // the gate. Order matters: `process.env` first (host defaults),
    // then the test's overrides, then per-call overrides last.
    env: {
      ...process.env,
      NODE_ENV: "test",
      [ENV_DISABLE_LIVENESS_PROBES]: "1",
      ...envOverrides,
    } as Record<string, string>,
  });

  return {
    exitCode: result.exitCode,
    stdout: new TextDecoder().decode(result.stdout),
    stderr: new TextDecoder().decode(result.stderr),
  };
}

// Wire shape — matches `EventDraftData` after CLI mapping. Used by the
// direct `validateEventDraftData(...)` tests below that exercise the
// wire-shape Zod validator. CLI flow tests (`writeEventJson`) take
// `VALID_EVENT_INPUT` instead, since `drafts create / lint / events
// publish` parse the three-slot input shape.
const VALID_EVENT_PAYLOAD = {
  title: "Omar Souleyman",
  venue_name: "Melkweg",
  venue_city: "Amsterdam",
  event_type: "concert",
  tags: ["dabke", "techno", "energetic"],
  description:
    "The Syrian dabke phenomenon returns to Amsterdam with a live band and a new programme of Damascus-via-diaspora dance music.",
  description_paragraphs: [
    "Souleyman first toured Western audiences after a compilation lifted his cassette catalogue out of Hasakah weddings. The set leans into the keyboard-and-saz duo format that drove his early international releases. Expect mejwiz lines doubled by trance synths, dabke breakdowns, and the kind of percussive lock that asks the room to keep up. The pacing is built for sweat, not contemplation.",
    "The new live band carries an Amsterdam string quartet adapting the call-and-response sections, plus two longtime collaborators on percussion. Set times run roughly seventy minutes with a short interlude. Doors are at the front of the Melkweg Max room, with the bar staying open through the set. Bring earplugs and a willingness to move.",
  ],
  performers: ["Omar Souleyman"],
  lineup_text: "Omar Souleyman with full live band, plus a local opener confirmed closer to the date.",
  ticketing_url: "https://example.com/tickets",
  pricing: { free: false, amount: 18, currency: "EUR" },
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
  embed_urls: [
    {
      url: "https://open.spotify.com/artist/0wbV1wgB1IpDFvPI8jUyak",
      platform: "spotify",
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

// CLI input shape: nested `description` block. This is what `drafts
// create / lint / events publish` parse from `event.json`. The wire
// shape derived via `mapInputToWire` matches `VALID_EVENT_PAYLOAD`.
const {
  description: VALID_INTRO,
  description_paragraphs: VALID_BODIES,
  ...VALID_EVENT_REST
} = VALID_EVENT_PAYLOAD;
const VALID_EVENT_INPUT = {
  ...VALID_EVENT_REST,
  description: {
    intro: VALID_INTRO,
    lineup_focus: VALID_BODIES[0],
    experience_focus: VALID_BODIES[1],
  },
};

async function writeEventJson(payload: unknown): Promise<string> {
  const file = join(tmpdir(), `lp-event-${Date.now()}-${Math.random().toString(36).slice(2)}.json`);
  await writeFile(file, JSON.stringify(payload));
  return file;
}

// Schema-valid input shape, but missing fields the audit flags
// (no tags, no entities, no embeds, no pricing). Used by tests that
// exercise the audit gate — must parse the input schema first.
const MINIMAL_EVENT_PAYLOAD = {
  title: "Omar Souleyman",
  venue_name: "Melkweg",
  description: {
    intro:
      "The Syrian dabke phenomenon returns to Amsterdam with a live band and a brand-new programme of dance music.",
    lineup_focus: "Souleyman tours the dabke catalogue with a small percussion section.",
    experience_focus: "The Max room runs hot. Doors at the front; bar open through the set.",
  },
  is_music_event: true,
  event_datetime_ranges: [{ start: "2027-06-01T20:00:00+02:00" }],
};

// ---------------------------------------------------------------------------
// Root help & version
// ---------------------------------------------------------------------------

describe("localpulse", () => {
  it("shows root help with events publish, drafts list, drafts create", () => {
    const { exitCode, stdout } = runCli("--help");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("events publish");
    expect(stdout).toContain("events search");
    expect(stdout).toContain("events show");
    expect(stdout).toContain("events edit");
    expect(stdout).toContain("drafts list");
    expect(stdout).toContain("drafts create");
    expect(stdout).toContain("auth");
    expect(stdout).toContain("--json");
    expect(stdout).toContain("--quiet");
    expect(stdout).toContain("Quick start:");
    // ingest must be gone:
    expect(stdout).not.toContain("ingest");
  });

  it("rejects legacy root verbs publish/search/edit with a redirect to events <verb>", () => {
    for (const legacy of ["publish", "search", "edit"]) {
      const { exitCode, stderr } = runCli(legacy);
      expect(exitCode).toBe(1);
      expect(stderr).toContain("moved under `events`");
      expect(stderr).toContain(`events ${legacy}`);
    }
  });

  it("shows version", () => {
    const { exitCode, stdout } = runCli("--version");
    expect(exitCode).toBe(0);
    expect(stdout.trim()).toMatch(/^\d+\.\d+\.\d+$/);
  });

  // ---------------------------------------------------------------------------
  // publish command
  // ---------------------------------------------------------------------------

  it("shows publish help with --dry-run, --json, and no dismiss / reuse flags", () => {
    const { exitCode, stdout } = runCli("events", "publish", "--help");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("event.json");
    expect(stdout).toContain("poster.jpg");
    expect(stdout).toContain("event_datetime_ranges");
    expect(stdout).toContain("--dry-run");
    expect(stdout).not.toContain("--reuse-poster");
    expect(stdout).not.toContain("--dismiss-");
    expect(stdout).not.toContain("--force");
    expect(stdout).toContain("--json");
    expect(stdout).toContain("Examples:");
    expect(stdout).not.toContain("--dismiss-embeds-warning");
    expect(stdout).not.toContain("--dismiss-entities-warning");
    // The declarative replacement is named in the help text so an agent
    // on stale prompts can find the new path without reading the diff.
    expect(stdout).toContain("is_music_event");
  });

  it("requires both event JSON and a poster file for publish", () => {
    const { exitCode, stderr } = runCli("events", "publish", "event.json");
    expect(exitCode).toBe(1);
    expect(stderr).toContain("Usage:");
  });

  it("dry-runs a valid event JSON via publish", async () => {
    const eventFile = await writeEventJson(VALID_EVENT_INPUT);
    const { exitCode, stdout } = runCli("events", "publish", eventFile, "test-fixtures/posters/good-poster.jpg", "--dry-run");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("Dry run passed");
    expect(stdout).toContain("Title:  Omar Souleyman");
    expect(stdout).toContain("Venue:  Melkweg");
  });

  it("outputs structured dry-run JSON for publish", async () => {
    const eventFile = await writeEventJson(VALID_EVENT_INPUT);
    const { exitCode, stdout } = runCli(
      "events",
      "publish",
      eventFile,
      "test-fixtures/posters/good-poster.jpg",
      "--dry-run",
      "--json",
    );
    expect(exitCode).toBe(0);
    const result = JSON.parse(stdout);
    expect(result.dry_run).toBe(true);
    expect(result.valid).toBe(true);
    expect(result.title).toBe("Omar Souleyman");
    expect(result.venue).toBe("Melkweg");
    expect(result.extra_media_count).toBe(0);
  });

  it("rejects an invalid event JSON before any upload", async () => {
    const eventFile = await writeEventJson({ title: "missing venue" });
    const { exitCode, stderr } = runCli("events", "publish", eventFile, "test-fixtures/posters/good-poster.jpg");
    expect(exitCode).toBe(1);
    expect(stderr).toContain("failed validation");
  });

  it("publish --json on an invalid event JSON emits schema_invalid envelope to stdout, exit 1", async () => {
    const eventFile = await writeEventJson({ title: "missing venue" });
    const { exitCode, stdout, stderr } = runCli(
      "events",
      "publish",
      eventFile,
      "test-fixtures/posters/good-poster.jpg",
      "--json",
    );
    expect(exitCode).toBe(1);
    expect(stderr).toBe("");
    const env = JSON.parse(stdout);
    expect(env).toMatchObject({
      status: "failure",
      code: "schema_invalid",
      exit_code: 1,
      valid: false,
      file: eventFile,
    });
    expect(Array.isArray(env.findings)).toBe(true);
    expect(env.findings.length).toBeGreaterThan(0);
    expect(env.next_action).toMatchObject({ action: "fix_input" });
  });

  it("publish --json blocked by audit emits audit_blocking envelope, exit 1", async () => {
    const eventFile = await writeEventJson(MINIMAL_EVENT_PAYLOAD);
    const { exitCode, stdout, stderr } = runCli(
      "events",
      "publish",
      eventFile,
      "test-fixtures/posters/good-poster.jpg",
      "--dry-run",
      "--json",
    );
    expect(exitCode).toBe(1);
    // In --json mode, the canonical envelope goes to stdout only; human-readable
    // audit text is suppressed to keep stdout pipeable through `jq`.
    expect(stderr).toBe("");
    const env = JSON.parse(stdout);
    expect(env).toMatchObject({
      status: "failure",
      code: "audit_blocking",
      exit_code: 1,
      audit_pass: false,
      next_action: { action: "fix_audit" },
    });
    expect(Array.isArray(env.findings)).toBe(true);
    expect(env.findings.length).toBeGreaterThan(0);
    // Regression: `--dry-run` doesn't actually attempt a publish, so the
    // message must not claim the publish was blocked — agents that branch
    // on `code` AND read the message could misread the older "Audit
    // blocked publish:" wording as confirmation that a commit was
    // attempted.
    expect(env.message).not.toContain("blocked publish");
  });

  it("publish blocks on audit failure and points at the declarative is_music_event fix", async () => {
    const eventFile = await writeEventJson(MINIMAL_EVENT_PAYLOAD);
    const { exitCode, stderr } = runCli("events", "publish", eventFile, "test-fixtures/posters/good-poster.jpg", "--dry-run");
    expect(exitCode).toBe(1);
    expect(stderr).toContain("Audit:");
    // Remedy text in the blocking message names the declarative fix
    // (`is_music_event: false` for non-music events) — there is no
    // per-invocation dismiss flag to suggest.
    expect(stderr).toContain("is_music_event");
    expect(stderr).not.toContain("--dismiss-");
    expect(stderr).not.toContain("--force");
  });

  // There is no `--allow-warnings` opt-out. Strict-flag parsing
  // rejects the unknown flag before the audit runs.
  it("drafts create --allow-warnings is rejected as unknown", async () => {
    const eventFile = await writeEventJson(VALID_EVENT_INPUT);
    const { exitCode, stderr } = runCli(
      "drafts",
      "create",
      eventFile,
      "test-fixtures/posters/good-poster.jpg",
      "--dry-run",
      "--allow-warnings",
    );
    expect(exitCode).not.toBe(0);
    expect(stderr).toMatch(/--allow-warnings/);
  });

  // Regression: `--force` was removed. Passing it must fail the command
  // with a message that names the declarative replacement
  // (`is_music_event: false`), NOT the removed `--dismiss-*-warning`
  // flags.
  it("drafts create --force is a hard error (flag removed)", async () => {
    const eventFile = await writeEventJson(MINIMAL_EVENT_PAYLOAD);
    const { exitCode, stderr } = runCli(
      "drafts",
      "create",
      eventFile,
      "test-fixtures/posters/good-poster.jpg",
      "--dry-run",
      "--force",
    );
    expect(exitCode).not.toBe(0);
    expect(stderr).toContain("--force` has been removed");
    expect(stderr).toContain("is_music_event");
    expect(stderr).not.toContain("--dismiss-");
  });

  // The legacy event-audit dismiss flags must be rejected before any
  // audit runs, with a message that names the declarative replacement
  // so an agent on stale help text can self-heal.
  const removedDismissFlagCases = [
    {
      label: "publish --dismiss-embeds-warning",
      command: ["events", "publish"],
      flag: "--dismiss-embeds-warning=No canonical artist socials on the venue page",
      expected: "--dismiss-embeds-warning has been removed",
    },
    {
      label: "drafts create --dismiss-entities-warning",
      command: ["drafts", "create"],
      flag: "--dismiss-entities-warning=Solo storytelling night, no performer roster to enumerate",
      expected: "--dismiss-entities-warning has been removed",
    },
  ] as const;

  for (const { label, command, flag, expected } of removedDismissFlagCases) {
    it(`${label} is rejected as a removed flag`, async () => {
      const eventFile = await writeEventJson(VALID_EVENT_INPUT);
      const { exitCode, stderr } = runCli(
        ...command,
        eventFile,
        "test-fixtures/posters/good-poster.jpg",
        "--dry-run",
        flag,
      );
      expect(exitCode).not.toBe(0);
      expect(stderr).toContain(expected);
      expect(stderr).toContain("is_music_event");
    });
  }

  // A music draft missing embed_urls must block publish with no bypass
  // available. Flipping the same JSON to `is_music_event: false` clears
  // the music gates and audits clean — the only findings on this fixture
  // come from the music-specific gates.
  it("music draft missing embed_urls blocks publish; flipping is_music_event:false clears the audit", async () => {
    const musicNoEmbed = {
      ...VALID_EVENT_INPUT,
      embed_urls: [],
      entities: [],
      performers: [],
      is_music_event: true,
    };
    const musicFile = await writeEventJson(musicNoEmbed);
    const blocked = runCli(
      "events",
      "publish",
      musicFile,
      "test-fixtures/posters/good-poster.jpg",
      "--dry-run",
      "--json",
    );
    expect(blocked.exitCode).toBe(1);
    const blockedEnv = JSON.parse(blocked.stdout);
    expect(blockedEnv.code).toBe("audit_blocking");
    expect(blockedEnv.findings.length).toBeGreaterThan(0);

    const nonMusic = { ...musicNoEmbed, is_music_event: false };
    const nonMusicFile = await writeEventJson(nonMusic);
    const cleared = runCli(
      "events",
      "publish",
      nonMusicFile,
      "test-fixtures/posters/good-poster.jpg",
      "--dry-run",
      "--json",
    );
    expect(cleared.exitCode).toBe(0);
    const clearedEnv = JSON.parse(cleared.stdout);
    expect(clearedEnv.dry_run).toBe(true);
    expect(clearedEnv.valid).toBe(true);
    expect(clearedEnv.audit.pass).toBe(true);
  });

  // A music event with zero music-platform coverage blocks (parity with
  // `events publish`). A single Bandcamp link satisfies the gate.
  it("drafts create blocks a music event with zero music-platform coverage", async () => {
    const noEmbeds = {
      ...VALID_EVENT_INPUT,
      embed_urls: [],
      entities: [],
      is_music_event: true,
    };
    const eventFile = await writeEventJson(noEmbeds);
    const { exitCode, stdout } = runCli(
      "drafts",
      "create",
      eventFile,
      "test-fixtures/posters/good-poster.jpg",
      "--dry-run",
      "--json",
    );
    expect(exitCode).toBe(1);
    const env = JSON.parse(stdout);
    expect(env.code).toBe("audit_blocking");
    expect(
      (env.findings as Array<{ message: string }>).some((f) =>
        /no music-platform link populated/i.test(f.message),
      ),
    ).toBe(true);
  });

  // Per-provider coverage flows on the success envelope so an agent
  // reading `--json` sees which canonicals are populated and which are
  // empty. Order matches the registry's priority.
  it("drafts create --dry-run --json carries embed_coverage in the dry-run envelope", async () => {
    const eventFile = await writeEventJson(VALID_EVENT_INPUT);
    const { exitCode, stdout } = runCli(
      "drafts",
      "create",
      eventFile,
      "test-fixtures/posters/good-poster.jpg",
      "--dry-run",
      "--json",
    );
    expect(exitCode).toBe(0);
    const env = JSON.parse(stdout);
    expect(Array.isArray(env.embed_coverage)).toBe(true);
    const platforms = (env.embed_coverage as Array<{ platform: string }>).map(
      (c) => c.platform,
    );
    expect(platforms).toEqual(["bandcamp", "spotify", "soundcloud", "youtube"]);
    const populated = Object.fromEntries(
      (env.embed_coverage as Array<{ platform: string; populated: boolean }>).map(
        (c) => [c.platform, c.populated] as const,
      ),
    );
    expect(populated.spotify).toBe(true);
    expect(populated.bandcamp).toBe(false);
  });

  // Regression: `--check-links` was a per-invocation opt-in for
  // liveness probes; the flag is gone. Agents on stale v0.12.0 help
  // text passing the flag get a specific migration message (not the
  // generic "unknown flag" path), the same pattern other removed
  // flags follow.
  it("drafts lint --check-links surfaces the removal migration message", async () => {
    const eventFile = await writeEventJson(VALID_EVENT_INPUT);
    const { exitCode, stderr } = runCli(
      "drafts",
      "lint",
      eventFile,
      "--check-links",
    );
    expect(exitCode).not.toBe(0);
    expect(stderr).toContain("--check-links` has been removed");
    expect(stderr).toContain("run unconditionally");
  });

  // Regression: the input-schema layer must inherit the wire schema's
  // `superRefine` cross-field rules (cancel/sold-out/postpone
  // exclusivity). Without the second `validateEventDraftData` pass in
  // `_shared.ts`, a draft with `is_cancelled && is_sold_out` would
  // silently publish.
  it("drafts create rejects is_cancelled=true && is_sold_out=true at the wire-schema layer", async () => {
    const contradiction = {
      ...VALID_EVENT_INPUT,
      is_cancelled: true,
      is_sold_out: true,
    };
    const eventFile = await writeEventJson(contradiction);
    const { exitCode, stdout } = runCli(
      "drafts",
      "create",
      eventFile,
      "test-fixtures/posters/good-poster.jpg",
      "--dry-run",
      "--json",
    );
    expect(exitCode).toBe(1);
    const env = JSON.parse(stdout);
    expect(env.status).toBe("failure");
    expect(env.code).toBe("schema_invalid");
    expect(
      env.findings.some((f: { field: string }) => f.field === "is_sold_out"),
    ).toBe(true);
  });

  // Drafts create blocks on any audit finding (parity with publish).
  // The envelope is the single `audit_blocking` failure shape, and the
  // human path puts the findings on stderr — `--json` keeps stdout to
  // exactly one JSON doc so `jq .` consumers stay happy.
  it("drafts create --dry-run --json emits exactly one audit_blocking envelope on findings", async () => {
    const eventFile = await writeEventJson(MINIMAL_EVENT_PAYLOAD);
    const { exitCode, stdout, stderr } = runCli(
      "drafts",
      "create",
      eventFile,
      "test-fixtures/posters/good-poster.jpg",
      "--dry-run",
      "--json",
    );
    expect(exitCode).toBe(1);
    expect(stdout.trimEnd().split("\n")).toHaveLength(1);
    const result = JSON.parse(stdout);
    expect(result.status).toBe("failure");
    expect(result.code).toBe("audit_blocking");
    expect(result.next_action).toEqual({ action: "fix_audit" });
    expect(Array.isArray(result.findings)).toBe(true);
    expect(result.findings.length).toBeGreaterThan(0);
    // No --json human prose on stderr; the envelope is the contract.
    expect(stderr).toBe("");
  });

  // ---------------------------------------------------------------------------
  // ingest is removed (hard cutover)
  // ---------------------------------------------------------------------------

  it("rejects ingest as unknown command", () => {
    const { exitCode, stderr } = runCli("ingest", "event.json", "poster.jpg");
    expect(exitCode).toBe(1);
    expect(stderr).toContain("Unknown command: ingest");
  });

  // ---------------------------------------------------------------------------
  // search command
  // ---------------------------------------------------------------------------

  it("shows search help with --date, --all, --json, and examples", () => {
    const { exitCode, stdout } = runCli("events", "search", "--help");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("--date");
    expect(stdout).toContain("--city");
    expect(stdout).toContain("--all");
    expect(stdout).toContain("--json");
    expect(stdout).toContain("upcoming");
    expect(stdout).toContain("Examples:");
  });

  it("shows auth help with examples", () => {
    const { exitCode, stdout } = runCli("auth", "--help");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("login");
    expect(stdout).toContain("logout");
    expect(stdout).toContain("Examples:");
  });

  // ---------------------------------------------------------------------------
  // drafts subcommands
  // ---------------------------------------------------------------------------

  it("shows drafts help with list, create, and edit subcommands", () => {
    const { exitCode, stdout } = runCli("drafts", "--help");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("list");
    expect(stdout).toContain("create");
    expect(stdout).toContain("edit");
  });

  it("shows drafts edit help with --set and --json", () => {
    const { exitCode, stdout } = runCli("drafts", "edit", "--help");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("--set");
    expect(stdout).toContain("--json");
    expect(stdout).toContain("draft_id");
    expect(stdout).toContain("Examples:");
  });

  it("drafts edit without a draft_id errors with usage", () => {
    const { exitCode, stderr } = runCli("drafts", "edit");
    expect(exitCode).toBe(1);
    expect(stderr).toContain("Usage: localpulse drafts edit <draft_id>");
  });

  // `events edit` is mutate-only; the bare-edit error must name
  // `events show` so an agent on stale help doesn't get auth-prompted
  // just to read.
  it("events edit without --set errors and points at events show", () => {
    const { exitCode, stderr } = runCli("events", "edit", "some-poster-id");
    expect(exitCode).toBe(1);
    expect(stderr).toContain("--set");
    expect(stderr).toContain("events show");
  });

  it("events edit --dry-run without --set is a usage error pointing at events show", () => {
    const { exitCode, stderr } = runCli(
      "events",
      "edit",
      "some-poster-id",
      "--dry-run",
    );
    expect(exitCode).toBe(1);
    expect(stderr).toContain("--set");
    expect(stderr).toContain("events show");
  });

  it("events show --help renders the new command's help text", () => {
    const { exitCode, stdout } = runCli("events", "show", "--help");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("Usage: localpulse events show <poster_id>");
    expect(stdout).toContain("--json");
    expect(stdout).toContain("event_show");
  });

  it("events show with no poster_id errors with usage", () => {
    const { exitCode, stderr } = runCli("events", "show");
    expect(exitCode).toBe(1);
    expect(stderr).toContain("Usage: localpulse events show <poster_id>");
  });

  it("events show rejects --set (mutate flag belongs on events edit)", () => {
    const { exitCode, stderr } = runCli(
      "events",
      "show",
      "abc-123",
      "--set",
      "title=X",
    );
    expect(exitCode).toBe(1);
    expect(stderr).toContain("--set");
  });

  it("shows drafts list help with --status", () => {
    const { exitCode, stdout } = runCli("drafts", "list", "--help");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("--status");
    expect(stdout).toContain("--json");
    expect(stdout).toContain("Examples:");
  });

  it("shows drafts create help with --dry-run and --json only (no override flags)", () => {
    const { exitCode, stdout } = runCli("drafts", "create", "--help");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("--dry-run");
    expect(stdout).not.toContain("--reuse-poster");
    expect(stdout).toContain("--json");
    expect(stdout).toContain("Examples:");
    // No override flags survive on `drafts create --help`.
    expect(stdout).not.toContain("--dismiss-embeds-warning");
    expect(stdout).not.toContain("--dismiss-entities-warning");
  });

  it("publish --help contains the Quality checklist and points at drafts lint", () => {
    const { exitCode, stdout } = runCli("events", "publish", "--help");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("Quality checklist");
    expect(stdout).toContain("localpulse drafts lint");
    // The audit prose now states the block contract directly.
    expect(stdout).toContain("Any finding blocks");
  });

  it("root --help events publish line mentions audit-blocking", () => {
    const { exitCode, stdout } = runCli("--help");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("audit-blocking");
  });

  it("drafts guide exposes the new architecture section", () => {
    const { exitCode, stdout } = runCli("drafts", "guide", "--section", "architecture");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("## architecture");
    expect(stdout).toContain("about the event, not the performer");
  });

  it("drafts guide exposes the new specificity section", () => {
    const { exitCode, stdout } = runCli("drafts", "guide", "--section", "specificity");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("## specificity");
    expect(stdout).toContain("Specificity Test");
  });

  it("bare drafts (no subcommand) errors with usage hint", () => {
    const { exitCode, stderr } = runCli("drafts");
    expect(exitCode).toBe(1);
    expect(stderr).toContain("localpulse drafts <list|create|edit|guide|lint|delete>");
  });

  it("drafts create dry-run validates and shows audit warnings", async () => {
    const eventFile = await writeEventJson(VALID_EVENT_INPUT);
    const { exitCode, stdout } = runCli("drafts", "create", eventFile, "test-fixtures/posters/good-poster.jpg", "--dry-run");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("Dry run passed");
  });

  // Drafts create blocks on any audit finding — same gate as events
  // publish. The remedy is in the rule, not in a bypass flag.
  it("drafts create dry-run blocks on audit findings", async () => {
    const eventFile = await writeEventJson(MINIMAL_EVENT_PAYLOAD);
    const { exitCode, stderr } = runCli("drafts", "create", eventFile, "test-fixtures/posters/good-poster.jpg", "--dry-run");
    expect(exitCode).toBe(1);
    expect(stderr).toContain("Audit:");
    expect(stderr).toContain("is_music_event");
    expect(stderr).not.toContain("Dry run passed");
  });

  // ---------------------------------------------------------------------------
  // drafts guide
  // ---------------------------------------------------------------------------

  it("drafts guide prints the charter", () => {
    const { exitCode, stdout } = runCli("drafts", "guide");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("# Local Pulse draft quality charter");
    expect(stdout).toContain("## entities");
    expect(stdout).toContain("## voice");
  });

  it("drafts guide --section entities prints only one section", () => {
    const { exitCode, stdout } = runCli("drafts", "guide", "--section", "entities");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("## entities");
    expect(stdout).not.toContain("## voice");
    expect(stdout).not.toContain("## pricing");
  });

  it("drafts guide --section <unknown> errors with hint", () => {
    const { exitCode, stderr } = runCli("drafts", "guide", "--section", "bogus");
    expect(exitCode).toBe(1);
    expect(stderr).toContain("Unknown guide section");
  });

  it("drafts guide --section poster-media exposes the poster-media charter section", () => {
    const { exitCode, stdout } = runCli("drafts", "guide", "--section", "poster-media");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("## poster-media");
    expect(stdout).toContain("≥ 20 KB");
    expect(stdout).toContain("placeholder-hash blocklist");
  });

  // ---------------------------------------------------------------------------
  // poster-content audit (publish blocks; drafts create warns)
  // ---------------------------------------------------------------------------

  it("publish --json hard-blocks on a known-placeholder poster (poster_slop envelope)", async () => {
    const eventFile = await writeEventJson(VALID_EVENT_INPUT);
    const { exitCode, stdout, stderr } = runCli(
      "events",
      "publish",
      eventFile,
      "test-fixtures/posters/tiny-grayscale.jpg",
      "--dry-run",
      "--json",
    );
    expect(exitCode).toBe(1);
    expect(stderr).toBe("");
    const env = JSON.parse(stdout);
    expect(env).toMatchObject({
      status: "failure",
      code: "poster_slop",
      exit_code: 1,
      next_action: { action: "fix_poster" },
    });
    // The findings[] block carries one entry per failed vector with a
    // structured `vector` name agents can dispatch on.
    const vectors = (env.findings as Array<{ vector: string }>).map((f) => f.vector);
    expect(vectors).toContain("file_size_floor");
    expect(vectors).toContain("placeholder_hash");
    expect(vectors).toContain("dimension_floor");
    // Dominant reason is `placeholder_hash` (highest priority among the
    // vectors that fired on the tiny grayscale fixture).
    expect(env.next_action.reason).toBe("placeholder_hash");
  });

  it("publish --json on a 400×600 poster reports dimension_floor", async () => {
    const eventFile = await writeEventJson(VALID_EVENT_INPUT);
    const { exitCode, stdout } = runCli(
      "events",
      "publish",
      eventFile,
      "test-fixtures/posters/small-grayscale.jpg",
      "--dry-run",
      "--json",
    );
    expect(exitCode).toBe(1);
    const env = JSON.parse(stdout);
    expect(env.code).toBe("poster_slop");
    const vectors = (env.findings as Array<{ vector: string }>).map((f) => f.vector);
    expect(vectors).toContain("dimension_floor");
  });

  it("publish dry-run on a good poster does not block on poster content", async () => {
    const eventFile = await writeEventJson(VALID_EVENT_INPUT);
    const { exitCode, stdout } = runCli(
      "events",
      "publish",
      eventFile,
      "test-fixtures/posters/good-poster.jpg",
      "--dry-run",
      "--json",
    );
    expect(exitCode).toBe(0);
    const env = JSON.parse(stdout);
    expect(env.code).toBe("dry_run_valid");
  });

  // Drafts create blocks on poster findings (parity with publish). The
  // poster_slop envelope is the same shape both surfaces emit.
  it("drafts create on a slop poster blocks with poster_slop", async () => {
    const eventFile = await writeEventJson(VALID_EVENT_INPUT);
    const { exitCode, stderr } = runCli(
      "drafts",
      "create",
      eventFile,
      "test-fixtures/posters/tiny-grayscale.jpg",
      "--dry-run",
    );
    expect(exitCode).toBe(1);
    expect(stderr).toContain("Poster rejected");
    expect(stderr).toContain("file_size_floor");
  });

  // `--dry-run --json` on a slop poster emits the poster_slop failure
  // envelope (same as events publish). `publishable: true` is
  // unreachable because findings block before the success path.
  it("drafts create --dry-run --json blocks on slop poster with poster_slop", async () => {
    const eventFile = await writeEventJson(VALID_EVENT_INPUT);
    const { exitCode, stdout, stderr } = runCli(
      "drafts",
      "create",
      eventFile,
      "test-fixtures/posters/tiny-grayscale.jpg",
      "--dry-run",
      "--json",
    );
    expect(exitCode).toBe(1);
    expect(stderr).toBe("");
    const env = JSON.parse(stdout);
    expect(env.status).toBe("failure");
    expect(env.code).toBe("poster_slop");
    expect(env.next_action.action).toBe("fix_poster");
    const vectors = (env.findings as Array<{ vector: string }>).map(
      (f) => f.vector,
    );
    expect(vectors).toContain("file_size_floor");
  });

  it("drafts lint --poster surfaces poster findings offline", async () => {
    const eventFile = await writeEventJson(VALID_EVENT_INPUT);
    const { exitCode, stdout } = runCli(
      "drafts",
      "lint",
      eventFile,
      "--poster",
      "test-fixtures/posters/tiny-grayscale.jpg",
      "--json",
    );
    // `drafts lint` exits non-zero when findings exist (linter
    // convention, like eslint / prettier / mypy). Agents dispatch on the
    // exit code without parsing the JSON body.
    expect(exitCode).toBe(1);
    const env = JSON.parse(stdout);
    expect(env.status).toBe("failure");
    // Regression: poster-only lint failures emit `code: "poster_slop"`
    // (the same code `events publish` uses) so an agent dispatching on
    // `status -> code -> next_action` reaches the same fix path through
    // both surfaces. Editorial / liveness findings still flow through
    // `audit_blocking`.
    expect(env.code).toBe("poster_slop");
    const vectors = (env.poster_findings as Array<{ vector: string }>).map(
      (f) => f.vector,
    );
    expect(vectors).toContain("placeholder_hash");
    expect(vectors).toContain("file_size_floor");
    // Regression: when the failure is poster-only (no schema/liveness
    // findings), `next_action` must point at the poster file via
    // `fix_poster`, not at a JSON field via `fix_input`. The earlier
    // shape `{ action: "fix_input", target_field: "poster" }` told
    // agents the editorial JSON was wrong when only the binary was.
    expect(env.next_action.action).toBe("fix_poster");
    expect(env.next_action.reason).toBe("placeholder_hash");
  });

  // Regression: `drafts lint --poster` must thread `eventHash` into
  // `auditPosterContent` so a retry of lint against the same
  // `event.json` + poster does NOT surface a spurious `session_reuse`
  // finding that the equivalent `events publish` retry would skip.
  it("drafts lint --poster threads eventHash so session_reuse skips on retry", async () => {
    const eventFile = await writeEventJson(VALID_EVENT_INPUT);
    const validation = validateEventDraftData(VALID_EVENT_PAYLOAD);
    expect(validation.ok).toBe(true);
    const eventHash = computeEventHash(validation.data!);

    const posterPath = join(cwd, "test-fixtures/posters/good-poster.jpg");
    const posterBytes = await readFile(posterPath);
    const posterHash = createHash("sha256").update(posterBytes).digest("hex");

    const tmpDir = await mkdtemp(join(tmpdir(), "lp-lint-log-"));
    const logPath = join(tmpDir, "recent.jsonl");
    await writeFile(
      logPath,
      JSON.stringify({
        hash: posterHash,
        timestamp: Date.now(),
        path: "prior-publish.jpg",
        eventHash,
      }) + "\n",
      "utf8",
    );

    try {
      const { exitCode, stdout } = runCliWithEnv(
        { LP_POSTER_HASH_LOG: logPath },
        "drafts",
        "lint",
        eventFile,
        "--poster",
        "test-fixtures/posters/good-poster.jpg",
        "--json",
      );
      // Same event + same poster as the recorded entry → not a reuse.
      // Lint passes (exit 0, no findings).
      expect(exitCode).toBe(0);
      const env = JSON.parse(stdout);
      expect(env.status).toBe("success");
      expect(env.code).toBe("lint_clean");
      expect(env.poster_findings).toEqual([]);
    } finally {
      await rm(tmpDir, { recursive: true, force: true });
    }
  });

  it("drafts lint --poster still fires session_reuse when eventHash differs", async () => {
    const eventFile = await writeEventJson(VALID_EVENT_INPUT);

    const posterPath = join(cwd, "test-fixtures/posters/good-poster.jpg");
    const posterBytes = await readFile(posterPath);
    const posterHash = createHash("sha256").update(posterBytes).digest("hex");

    const tmpDir = await mkdtemp(join(tmpdir(), "lp-lint-log-"));
    const logPath = join(tmpDir, "recent.jsonl");
    await writeFile(
      logPath,
      JSON.stringify({
        hash: posterHash,
        timestamp: Date.now(),
        path: "different-event.jpg",
        eventHash: "a".repeat(64),
      }) + "\n",
      "utf8",
    );

    try {
      const { exitCode, stdout } = runCliWithEnv(
        { LP_POSTER_HASH_LOG: logPath },
        "drafts",
        "lint",
        eventFile,
        "--poster",
        "test-fixtures/posters/good-poster.jpg",
        "--json",
      );
      // Different event but same poster → spam reuse pattern; still blocks.
      expect(exitCode).toBe(1);
      const env = JSON.parse(stdout);
      expect(env.code).toBe("poster_slop");
      const vectors = (env.poster_findings as Array<{ vector: string }>).map(
        (f) => f.vector,
      );
      expect(vectors).toContain("session_reuse");
    } finally {
      await rm(tmpDir, { recursive: true, force: true });
    }
  });

  // `--reuse-poster` was removed. The flag is now in `REMOVED_FLAGS`
  // and a hard error explains there is no waiver.
  it("--reuse-poster is rejected as a removed flag", async () => {
    const eventFile = await writeEventJson(VALID_EVENT_INPUT);
    const { exitCode, stderr } = runCli(
      "events",
      "publish",
      eventFile,
      "test-fixtures/posters/good-poster.jpg",
      "--reuse-poster=this is a perfectly long reason",
      "--dry-run",
    );
    expect(exitCode).toBe(1);
    expect(stderr).toContain("--reuse-poster");
    expect(stderr).toContain("has been removed");
  });

  // ---------------------------------------------------------------------------
  // drafts lint
  // ---------------------------------------------------------------------------

  it("drafts lint on a clean payload reports no findings", async () => {
    const eventFile = await writeEventJson(VALID_EVENT_INPUT);
    const { exitCode, stdout } = runCli("drafts", "lint", eventFile);
    expect(exitCode).toBe(0);
    expect(stdout).toContain("Schema: valid");
    expect(stdout).toContain("Audit: clean");
  });

  it("drafts lint on a minimal payload surfaces audit findings and exits 1", async () => {
    const eventFile = await writeEventJson(MINIMAL_EVENT_PAYLOAD);
    const { exitCode, stdout } = runCli("drafts", "lint", eventFile);
    // Lint exits 1 when findings exist.
    expect(exitCode).toBe(1);
    expect(stdout).toContain("Audit:");
  });

  it("drafts lint on an invalid JSON exits 1", async () => {
    const eventFile = await writeEventJson({ title: "" });
    const { exitCode, stderr } = runCli("drafts", "lint", eventFile);
    expect(exitCode).toBe(1);
    expect(stderr).toContain("failed validation");
  });

  it("drafts lint --json on invalid JSON emits schema_invalid envelope, exit 1", async () => {
    const eventFile = await writeEventJson({ title: "" });
    const { exitCode, stdout, stderr } = runCli("drafts", "lint", eventFile, "--json");
    expect(exitCode).toBe(1);
    expect(stderr).toBe("");
    const env = JSON.parse(stdout);
    expect(env).toMatchObject({
      status: "failure",
      code: "schema_invalid",
      exit_code: 1,
      file: eventFile,
      stage: "schema",
    });
    expect(Array.isArray(env.findings)).toBe(true);
    expect(env.findings.length).toBeGreaterThan(0);
    expect(env.next_action).toMatchObject({ action: "fix_input" });
  });

  it("drafts lint --json on unreadable file emits schema_invalid read-stage envelope, exit 1", () => {
    const missing = "/tmp/lp-cli-does-not-exist-" + Math.random().toString(36).slice(2) + ".json";
    const { exitCode, stdout, stderr } = runCli("drafts", "lint", missing, "--json");
    expect(exitCode).toBe(1);
    expect(stderr).toBe("");
    const env = JSON.parse(stdout);
    expect(env).toMatchObject({
      status: "failure",
      code: "schema_invalid",
      exit_code: 1,
      file: missing,
      stage: "read",
      next_action: { action: "fix_file", path: missing, reason: "read_error" },
    });
    expect(typeof env.error).toBe("string");
  });

  it("drafts lint --json emits structured output", async () => {
    const eventFile = await writeEventJson(VALID_EVENT_INPUT);
    const { exitCode, stdout } = runCli("drafts", "lint", eventFile, "--json");
    expect(exitCode).toBe(0);
    const parsed = JSON.parse(stdout);
    expect(parsed.status).toBe("success");
    expect(parsed.code).toBe("lint_clean");
    expect(parsed.audit_pass).toBe(true);
    expect(parsed.summary).toBeDefined();
    expect(parsed.summary.paragraphs).toBeDefined();
  });

  // ---------------------------------------------------------------------------
  // Other
  // ---------------------------------------------------------------------------

  it("rejects unknown commands", () => {
    const { exitCode, stderr } = runCli("bogus");
    expect(exitCode).toBe(1);
    expect(stderr).toContain("Unknown command: bogus");
  });

  it("unknown command --json emits usage_error envelope, exit 1", () => {
    const { exitCode, stdout, stderr } = runCli("bogus", "--json");
    expect(exitCode).toBe(1);
    expect(stderr).toBe("");
    const env = JSON.parse(stdout);
    expect(env).toMatchObject({
      status: "failure",
      code: "usage_error",
      exit_code: 1,
      next_action: { action: "ask_human", reason: "usage" },
    });
    expect(env.message).toContain("Unknown command: bogus");
  });

  it("requires a query for search", () => {
    const { exitCode, stderr } = runCli("events", "search");
    expect(exitCode).toBe(1);
    expect(stderr).toContain("Search query is required");
  });

  // Per-command unknown-flag rejection. Without this, a typo
  // (`localpulse search foo --bogus`) silently no-ops instead of
  // surfacing the mistake.
  it("rejects unknown flags on `search` with the accepted-list", () => {
    const { exitCode, stderr } = runCli("events", "search", "foo", "--bogus");
    expect(exitCode).toBe(1);
    expect(stderr).toContain("Unknown flag");
    expect(stderr).toContain("--bogus");
    expect(stderr).toContain("Accepted flags");
  });

  it("rejects unknown flags on `publish`", () => {
    const { exitCode, stderr } = runCli(
      "events",
      "publish",
      "test-fixtures/event.json",
      "test-fixtures/posters/good-poster.jpg",
      "--publishable=true",
      "--dry-run",
    );
    expect(exitCode).toBe(1);
    expect(stderr).toContain("Unknown flag");
    expect(stderr).toContain("--publishable");
  });

  it("rejects flags placed before the command with a helpful pointer", () => {
    const { exitCode, stderr } = runCli("--json", "events", "search", "foo");
    expect(exitCode).toBe(1);
    expect(stderr).toContain("Unknown command: --json");
    expect(stderr).toContain("Flags must follow the command name");
  });

  // ---------------------------------------------------------------------------
  // Schema validation (unit)
  // ---------------------------------------------------------------------------

  it("validates an EventDraftData payload via the JS schema", () => {
    const validation = validateEventDraftData(VALID_EVENT_PAYLOAD);
    expect(validation.ok).toBe(true);
    expect(validation.data?.title).toBe("Omar Souleyman");
  });

  it("rejects an EventDraftData payload missing required fields", () => {
    const validation = validateEventDraftData({ title: "" });
    expect(validation.ok).toBe(false);
    expect(validation.findings.some((f) => f.field === "title")).toBe(true);
    expect(validation.findings.some((f) => f.field === "venue_name")).toBe(true);
    expect(validation.findings.some((f) => f.field === "event_datetime_ranges")).toBe(true);
  });

  it("rejects entities with malformed links entries", () => {
    const payload = {
      ...VALID_EVENT_PAYLOAD,
      entities: [
        { name: "DJ Test", entity_type: "artist", links: ["not-an-object"] },
      ],
    };
    const validation = validateEventDraftData(payload);
    expect(validation.ok).toBe(false);
    expect(validation.findings.some((f) => f.field.startsWith("entities[0].links"))).toBe(true);
  });

  it("accepts entities with valid links array", () => {
    const payload = {
      ...VALID_EVENT_PAYLOAD,
      entities: [
        {
          name: "DJ Test",
          entity_type: "artist",
          links: [
            { type: "instagram", url: "https://instagram.com/dj_test" },
            { type: "press_kit", url: "https://example.com/press.pdf" },
          ],
        },
      ],
    };
    const validation = validateEventDraftData(payload);
    expect(validation.ok).toBe(true);
  });

  it("rejects entities with link missing type", () => {
    const payload = {
      ...VALID_EVENT_PAYLOAD,
      entities: [
        {
          name: "DJ Test",
          entity_type: "artist",
          links: [{ type: "", url: "https://example.com" }],
        },
      ],
    };
    const validation = validateEventDraftData(payload);
    expect(validation.ok).toBe(false);
    expect(validation.findings.some((f) => f.field === "entities[0].links[0].type")).toBe(true);
  });

  it("rejects entities with link missing url", () => {
    const payload = {
      ...VALID_EVENT_PAYLOAD,
      entities: [
        {
          name: "DJ Test",
          entity_type: "artist",
          links: [{ type: "instagram", url: "" }],
        },
      ],
    };
    const validation = validateEventDraftData(payload);
    expect(validation.ok).toBe(false);
    expect(validation.findings.some((f) => f.field === "entities[0].links[0].url")).toBe(true);
  });

  it("rejects legacy social_media field as unknown entity field", () => {
    const payload = {
      ...VALID_EVENT_PAYLOAD,
      entities: [
        { name: "DJ Test", entity_type: "artist", social_media: { instagram: "foo" } },
      ],
    };
    const validation = validateEventDraftData(payload);
    expect(validation.ok).toBe(false);
    expect(validation.findings.some((f) => f.field === "entities[0].social_media")).toBe(true);
  });

  it("rejects legacy urls field as unknown entity field", () => {
    const payload = {
      ...VALID_EVENT_PAYLOAD,
      entities: [
        { name: "DJ Test", entity_type: "artist", urls: [{ type: "instagram", url: "https://example.com" }] },
      ],
    };
    const validation = validateEventDraftData(payload);
    expect(validation.ok).toBe(false);
    expect(validation.findings.some((f) => f.field === "entities[0].urls")).toBe(true);
  });

  // The universal `--json` flag is documented as supported by every command.
  // `drafts guide` used to print charter markdown regardless, breaking that
  // contract for any agent piping its output through `jq`. Pin both modes.
  describe("drafts guide --json", () => {
    it("emits a structured charter envelope with every section body", () => {
      const { exitCode, stdout } = runCli("drafts", "guide", "--json");
      expect(exitCode).toBe(0);
      const parsed = JSON.parse(stdout);
      expect(parsed.status).toBe("success");
      expect(parsed.code).toBe("guide_emitted");
      expect(parsed.format).toBe("markdown");
      expect(Array.isArray(parsed.sections)).toBe(true);
      expect(parsed.sections.length).toBeGreaterThan(0);
      const paragraphs = parsed.sections.find((s: { id: string }) => s.id === "paragraphs");
      expect(paragraphs).toBeDefined();
      expect(typeof paragraphs.body).toBe("string");
      expect(paragraphs.body.length).toBeGreaterThan(0);
    });

    it("emits a single-section envelope with --section <name>", () => {
      const { exitCode, stdout } = runCli("drafts", "guide", "--section", "paragraphs", "--json");
      expect(exitCode).toBe(0);
      const parsed = JSON.parse(stdout);
      expect(parsed.status).toBe("success");
      expect(parsed.code).toBe("guide_emitted");
      expect(parsed.section.id).toBe("paragraphs");
      expect(typeof parsed.section.body).toBe("string");
      expect(parsed.section.body.length).toBeGreaterThan(0);
      expect(parsed.sections).toBeUndefined();
    });

    it("still prints raw markdown when --json is not passed", () => {
      const { exitCode, stdout } = runCli("drafts", "guide", "--section", "paragraphs");
      expect(exitCode).toBe(0);
      // Markdown — not JSON. Confirm by attempting to parse and expecting failure.
      expect(() => JSON.parse(stdout)).toThrow();
      expect(stdout).toContain("paragraphs");
    });
  });
});
