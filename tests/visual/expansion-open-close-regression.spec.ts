import { test, expect, type APIRequestContext } from "@playwright/test";

async function findEventWithSpotifyEmbed(
  baseURL: string,
  request: APIRequestContext
): Promise<{ posterId: string } | null> {
  const eventsRes = await request.get(`${baseURL}/api/events?limit=25`);
  if (!eventsRes.ok()) {
    throw new Error(`GET /api/events failed: ${eventsRes.status()}`);
  }
  const eventsJson = (await eventsRes.json()) as { events?: Array<{ poster_id?: string }> };
  const events = eventsJson.events ?? [];

  for (const event of events) {
    const posterId = event.poster_id;
    if (!posterId) continue;

    const detailRes = await request.get(`${baseURL}/api/events/${posterId}`);
    if (!detailRes.ok()) continue;
    const detail = (await detailRes.json()) as { poster?: { compiled_pulse_script?: string | null } };
    const script = detail.poster?.compiled_pulse_script ?? "";
    if (/spotify\.com/i.test(script)) {
      return { posterId };
    }
  }

  return null;
}

test.describe("Poster Expansion Regression", () => {
  test("can open/close repeatedly and spotify prewarm iframe is reused", async ({ page }, testInfo) => {
    // Keep this focused and fast; other viewport projects are not needed for this regression.
    test.skip(
      testInfo.project.name !== "desktop-1440",
      "Runs only on desktop-1440 for speed"
    );

    const baseURL = testInfo.project.use.baseURL as string | undefined;
    if (!baseURL) {
      throw new Error("baseURL must be configured for regression tests");
    }

    const match = await findEventWithSpotifyEmbed(baseURL, page.request);
    if (!match) {
      test.skip(true, "No event with a Spotify link found to validate prewarm behavior");
    }

    await page.goto("/");
    const card = page.locator(`.poster-card[data-poster-id="${match.posterId}"]`);
    await expect(card).toBeVisible();

    const prewarmIframeCount = () =>
      page.evaluate(() => document.querySelectorAll("#lp-spotify-prewarm-root iframe").length);

    const MARK_ATTR = "data-lp-prewarm-test";
    const rootMarkedCount = () =>
      page.evaluate((attr) => {
        return document.querySelectorAll(`#lp-spotify-prewarm-root iframe[${attr}="1"]`).length;
      }, MARK_ATTR);
    const activeMarkedCount = () =>
      page.evaluate((attr) => {
        return document.querySelectorAll(`.expanded-spotify-embed--active iframe[${attr}="1"]`)
          .length;
      }, MARK_ATTR);
    const markFirstPrewarmIframe = () =>
      page.evaluate((attr) => {
        const iframe = document.querySelector<HTMLIFrameElement>(
          "#lp-spotify-prewarm-root iframe"
        );
        if (!iframe) return null;
        iframe.setAttribute(attr, "1");
        return iframe.src ?? null;
      }, MARK_ATTR);

    // Trigger hover-based prewarm and wait for the hidden iframe to exist.
    await card.hover();
    await expect.poll(prewarmIframeCount, { timeout: 10_000 }).toBeGreaterThan(0);
    const embedSrc = await markFirstPrewarmIframe();
    if (!embedSrc) {
      throw new Error("Expected Spotify prewarm iframe src to be available");
    }

    for (let i = 0; i < 3; i += 1) {
      await expect.poll(rootMarkedCount, { timeout: 10_000 }).toBeGreaterThan(0);

      await card.click();
      await expect
        .poll(() => page.evaluate(() => document.body.classList.contains("modal-open")))
        .toBe(true);

      // Ensure the Spotify embed activated (and thus had a chance to acquire the prewarmed iframe).
      const activeEmbedIframe = page.locator(
        `.expanded-spotify-embed--active iframe[src="${embedSrc}"]`
      );
      await expect
        .poll(() => activeEmbedIframe.count(), { timeout: 10_000 })
        .toBeGreaterThan(0);
      await expect.poll(activeMarkedCount, { timeout: 10_000 }).toBeGreaterThan(0);
      await expect.poll(rootMarkedCount, { timeout: 10_000 }).toBe(0);

      await page.click('button[aria-label="Close"]');
      await expect
        .poll(() => page.evaluate(() => document.body.classList.contains("modal-open")))
        .toBe(false);

      // On close, the active iframe should be released back into the prewarm root for reuse.
      await expect.poll(rootMarkedCount, { timeout: 10_000 }).toBeGreaterThan(0);
    }
  });
});
