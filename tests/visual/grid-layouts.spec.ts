import { test, expect } from "@playwright/test";

test.describe("Poster Grid Layouts", () => {
  test.beforeEach(async ({ page }) => {
    // Wait for grid to be fully rendered
    await page.goto("/");
    await page.waitForSelector(".poster-wall");
    await page.waitForSelector(".poster-card-wrapper");
  });

  test("desktop should render 4-6 columns", async ({ page }) => {
    await page.setViewportSize({ width: 1920, height: 1080 });

    const columns = await page.locator(".poster-wall").evaluate((el) => {
      const style = getComputedStyle(el);
      return style.gridTemplateColumns.split(" ").length;
    });

    expect(columns).toBeGreaterThanOrEqual(4);
    expect(columns).toBeLessThanOrEqual(6);
  });

  test("mobile portrait should render exactly 2 columns", async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 667 });
    await page.waitForTimeout(100); // Allow reflow

    const columns = await page.locator(".poster-wall").evaluate((el) => {
      return getComputedStyle(el).gridTemplateColumns.split(" ").length;
    });

    expect(columns).toBe(2);
  });

  test("mobile landscape should render 3-4 columns", async ({ page }) => {
    await page.setViewportSize({ width: 667, height: 375 });
    await page.waitForTimeout(100);

    const columns = await page.locator(".poster-wall").evaluate((el) => {
      return getComputedStyle(el).gridTemplateColumns.split(" ").length;
    });

    expect(columns).toBeGreaterThanOrEqual(3);
    expect(columns).toBeLessThanOrEqual(4);
  });

  test("ultrawide should have posters at least 300px wide", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 3440, height: 1440 });
    await page.waitForTimeout(100);

    const firstPoster = page.locator(".poster-card-wrapper").first();
    const box = await firstPoster.boundingBox();

    expect(box?.width).toBeGreaterThanOrEqual(300);
  });

  test("posters should maintain 2:3 aspect ratio", async ({ page }) => {
    const posterImage = page.locator(".poster-image-container").first();
    const box = await posterImage.boundingBox();

    if (box) {
      const aspectRatio = box.width / box.height;
      // 2:3 = 0.666..., allow 5% tolerance
      expect(aspectRatio).toBeGreaterThan(0.63);
      expect(aspectRatio).toBeLessThan(0.7);
    }
  });
});
