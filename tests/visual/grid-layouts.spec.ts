import { test, expect } from "@playwright/test";

test.describe("Poster Grid Layouts", () => {
  test.beforeEach(async ({ page }) => {
    // Wait for events section to be rendered
    await page.goto("/");
    await page.waitForSelector("#events");
  });

  test("desktop should render 5 columns", async ({ page }) => {
    await page.setViewportSize({ width: 1920, height: 1080 });
    await page.waitForTimeout(100);
    await page.waitForSelector(".poster-masonry");

    const columns = await page.locator(".poster-masonry").evaluate((el) => {
      const style = getComputedStyle(el);
      return style.gridTemplateColumns.split(" ").filter(Boolean).length;
    });

    expect(columns).toBe(5);
  });

  test("mobile portrait should render carousel instead of grid", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 375, height: 667 });
    await page.waitForTimeout(200); // Allow responsive switch

    // Mobile should show carousel
    const carousel = page.locator(".poster-carousel");
    await expect(carousel).toBeVisible();

    // Grid should not be visible on mobile
    const grid = page.locator(".poster-masonry");
    await expect(grid).not.toBeVisible();
  });

  test("mobile landscape should render carousel instead of grid", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 667, height: 375 });
    await page.waitForTimeout(200);

    // Mobile landscape (< 768px) should show carousel
    const carousel = page.locator(".poster-carousel");
    await expect(carousel).toBeVisible();

    // Grid should not be visible
    const grid = page.locator(".poster-masonry");
    await expect(grid).not.toBeVisible();
  });

  test("ultrawide should have posters at least 220px wide", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 3440, height: 1440 });
    await page.waitForTimeout(100);
    await page.waitForSelector(".poster-card-wrapper");

    const firstPoster = page.locator(".poster-card-wrapper").first();
    const box = await firstPoster.boundingBox();

    expect(box?.width).toBeGreaterThanOrEqual(220);
  });
});
