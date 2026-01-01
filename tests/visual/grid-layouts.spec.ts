import { test, expect } from "@playwright/test";

test.describe("Poster Grid Layouts", () => {
  test.beforeEach(async ({ page }) => {
    // Wait for grid to be fully rendered
    await page.goto("/");
    await page.waitForSelector(".poster-masonry");
    await page.waitForSelector(".poster-card-wrapper");
  });

  test("desktop should render 5 columns", async ({ page }) => {
    await page.setViewportSize({ width: 1920, height: 1080 });

    const columns = await page.locator(".poster-masonry").evaluate((el) => {
      const style = getComputedStyle(el);
      return style.gridTemplateColumns.split(" ").filter(Boolean).length;
    });

    expect(columns).toBe(5);
  });

  test("mobile portrait should render exactly 1 column", async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 667 });
    await page.waitForTimeout(100); // Allow reflow

    const columns = await page.locator(".poster-masonry").evaluate((el) => {
      return getComputedStyle(el).gridTemplateColumns.split(" ").filter(Boolean).length;
    });

    expect(columns).toBe(1);
  });

  test("mobile landscape should render 2 columns", async ({ page }) => {
    await page.setViewportSize({ width: 667, height: 375 });
    await page.waitForTimeout(100);

    const columns = await page.locator(".poster-masonry").evaluate((el) => {
      return getComputedStyle(el).gridTemplateColumns.split(" ").filter(Boolean).length;
    });

    expect(columns).toBe(2);
  });

  test("ultrawide should have posters at least 220px wide", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 3440, height: 1440 });
    await page.waitForTimeout(100);

    const firstPoster = page.locator(".poster-card-wrapper").first();
    const box = await firstPoster.boundingBox();

    expect(box?.width).toBeGreaterThanOrEqual(220);
  });
});
