import { test, expect } from "@playwright/test";

test.describe("Poster Expansion", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto("/");
    await page.waitForSelector(".poster-card-wrapper");
  });

  test("desktop expansion should span 3 columns", async ({ page }) => {
    await page.setViewportSize({ width: 1920, height: 1080 });

    const firstCard = page.locator(".poster-card-wrapper").first();

    // Click to expand (may need double-click on touch devices)
    await firstCard.click();
    await page.waitForTimeout(500); // Wait for animation

    await expect(firstCard).toHaveClass(/is-expanded/);

    const gridColumn = await firstCard.evaluate(
      (el) => getComputedStyle(el).gridColumn
    );

    // Should contain "span 3" (the --expansion-columns value)
    expect(gridColumn).toContain("span 3");
  });

  test("right-edge card should not overflow viewport", async ({ page }) => {
    await page.setViewportSize({ width: 1920, height: 1080 });

    // Find cards and click one that might be on right edge
    const cards = page.locator(".poster-card-wrapper");
    const count = await cards.count();

    // Click the 4th card (likely to be near right edge on 4-col grid)
    if (count >= 4) {
      await cards.nth(3).click();
      await page.waitForTimeout(500);

      const expandedCard = page.locator(".poster-card-wrapper.is-expanded");
      const box = await expandedCard.boundingBox();
      const viewportWidth = 1920;

      if (box) {
        expect(box.x + box.width).toBeLessThanOrEqual(viewportWidth + 1);
      }
    }
  });

  test("mobile should show overlay instead of inline expansion", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 375, height: 667 });

    const firstCard = page.locator(".poster-card-wrapper").first();
    await firstCard.click();
    await page.waitForTimeout(300);

    // Mobile uses overlay portal, not inline expansion
    const overlay = page.locator("#mobile-event-overlay");
    await expect(overlay).toBeVisible();
    await expect(overlay).toHaveClass(/is-visible/);
  });

  test("escape key should close expanded card", async ({ page }) => {
    await page.setViewportSize({ width: 1920, height: 1080 });

    const firstCard = page.locator(".poster-card-wrapper").first();
    await firstCard.click();
    await page.waitForTimeout(500);

    await expect(firstCard).toHaveClass(/is-expanded/);

    await page.keyboard.press("Escape");
    await page.waitForTimeout(300);

    await expect(firstCard).not.toHaveClass(/is-expanded/);
  });

  test("URL hash should update on expansion", async ({ page }) => {
    await page.setViewportSize({ width: 1920, height: 1080 });

    const firstCard = page.locator(".poster-card-wrapper").first();
    await firstCard.click();
    await page.waitForTimeout(500);

    const url = page.url();
    expect(url).toContain("#");
  });
});
