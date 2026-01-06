import { test, expect } from "@playwright/test";

const ASPECT_RATIO_TOLERANCE = 0.15;

test.describe("Poster Image Proportions", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto("/");
    await page.waitForSelector(".poster-card-img");
  });

  test("poster grid images preserve object-fit cover", async ({ page }) => {
    const img = page.locator(".poster-card .poster-card-img").first();
    await expect(img).toBeVisible();

    const objectFit = await img.evaluate((el) => getComputedStyle(el).objectFit);
    expect(objectFit).toBe("cover");

    const expectedRatio = await page.evaluate(() => {
      const value = getComputedStyle(document.documentElement)
        .getPropertyValue("--aspect-poster")
        .trim();
      if (!value) return null;
      const [rawNumerator, rawDenominator] = value.split("/");
      const numerator = Number.parseFloat(rawNumerator);
      const denominator = Number.parseFloat(rawDenominator);
      if (!Number.isFinite(numerator) || !Number.isFinite(denominator) || denominator === 0) {
        return null;
      }
      return numerator / denominator;
    });

    const naturalRatio = await img.evaluate((el) => {
      if (!el.currentSrc || !el.currentSrc.includes("/render/image/")) return null;
      if (!el.naturalWidth || !el.naturalHeight) return null;
      return el.naturalWidth / el.naturalHeight;
    });

    if (naturalRatio !== null && expectedRatio !== null) {
      expect(naturalRatio).toBeGreaterThan(expectedRatio - ASPECT_RATIO_TOLERANCE);
      expect(naturalRatio).toBeLessThan(expectedRatio + ASPECT_RATIO_TOLERANCE);
    }
  });

  test("poster containers retain aspect ratio styling", async ({ page }) => {
    const panel = page.locator(".poster-card .poster-image-panel").first();
    await expect(panel).toBeVisible();

    const expectedRatio = await page.evaluate(() => {
      const value = getComputedStyle(document.documentElement)
        .getPropertyValue("--aspect-poster")
        .trim();
      if (!value) return null;
      const [rawNumerator, rawDenominator] = value.split("/");
      const numerator = Number.parseFloat(rawNumerator);
      const denominator = Number.parseFloat(rawDenominator);
      if (!Number.isFinite(numerator) || !Number.isFinite(denominator) || denominator === 0) {
        return null;
      }
      return numerator / denominator;
    });

    expect(expectedRatio).not.toBeNull();

    const box = await panel.boundingBox();
    expect(box).not.toBeNull();
    const ratio = (box?.width ?? 0) / Math.max(box?.height ?? 1, 1);

    expect(ratio).toBeGreaterThan((expectedRatio ?? 0) - ASPECT_RATIO_TOLERANCE);
    expect(ratio).toBeLessThan((expectedRatio ?? 0) + ASPECT_RATIO_TOLERANCE);
  });

  test("featured card posters preserve object-fit cover", async ({ page }) => {
    const featuredImg = page.locator(".featured-card-poster-image .poster-card-img").first();
    if ((await featuredImg.count()) === 0) {
      test.skip(true, "No featured posters available");
    }

    await expect(featuredImg).toBeVisible();

    const objectFit = await featuredImg.evaluate((el) => getComputedStyle(el).objectFit);
    expect(objectFit).toBe("cover");
  });
});
