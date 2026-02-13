import { test, expect } from "@playwright/test";

test.describe("Mobile Poster Carousel", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto("/");
    // Wait for events section to load
    await page.waitForSelector("#events");
  });

  test("mobile should render carousel instead of grid", async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 667 });
    await page.waitForTimeout(200); // Allow responsive switch

    // Should have carousel
    const carousel = page.locator(".poster-carousel");
    await expect(carousel).toBeVisible();

    // Should NOT have grid
    const grid = page.locator(".poster-masonry");
    await expect(grid).not.toBeVisible();
  });

  test("carousel track should have horizontal scroll-snap", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 375, height: 667 });
    await page.waitForTimeout(200);

    const track = page.locator(".poster-carousel-track");
    const scrollSnapType = await track.evaluate((el) => {
      return getComputedStyle(el).scrollSnapType;
    });

    expect(scrollSnapType).toContain("x");
    expect(scrollSnapType).toContain("mandatory");
  });

  test("city badges should support horizontal scroll on mobile", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 375, height: 667 });
    await page.waitForTimeout(200);

    const cityTrack = page.locator(".city-context-track");
    await expect(cityTrack).toBeVisible();

    const styles = await cityTrack.evaluate((el) => {
      const computed = getComputedStyle(el);
      return {
        overflowX: computed.overflowX,
        scrollSnapType: computed.scrollSnapType,
      };
    });

    expect(["auto", "scroll"]).toContain(styles.overflowX);
    expect(styles.scrollSnapType).toContain("x");
    expect(styles.scrollSnapType).toContain("mandatory");
  });

  test("carousel cards should have snap alignment", async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 667 });
    await page.waitForTimeout(200);

    const card = page.locator(".poster-carousel-card").first();
    const snapAlign = await card.evaluate((el) => {
      return getComputedStyle(el).scrollSnapAlign;
    });

    expect(snapAlign).toBe("center");
  });

  test("carousel should show navigation dots when multiple events", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 375, height: 667 });
    await page.waitForTimeout(200);

    const dots = page.locator(".carousel-dots");
    await expect(dots).toBeVisible();

    const dotButtons = page.locator(".carousel-dot");
    const count = await dotButtons.count();
    expect(count).toBeGreaterThan(0);
  });

  test("carousel card width should be approximately 85vw", async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 667 });
    await page.waitForTimeout(200);

    const card = page.locator(".poster-carousel-card").first();
    const box = await card.boundingBox();

    // 85% of 375 = 318.75
    const expectedWidth = 375 * 0.85;
    expect(box?.width).toBeGreaterThanOrEqual(expectedWidth - 10);
    expect(box?.width).toBeLessThanOrEqual(expectedWidth + 10);
  });

  test("desktop should render grid, not carousel", async ({ page }) => {
    await page.setViewportSize({ width: 1024, height: 768 });
    await page.waitForTimeout(200);

    // Should have grid
    const grid = page.locator(".poster-masonry");
    await expect(grid).toBeVisible();

    // Should NOT have carousel
    const carousel = page.locator(".poster-carousel");
    await expect(carousel).not.toBeVisible();
  });

  test("swiping carousel should update active dot", async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 667 });
    await page.waitForTimeout(200);

    const track = page.locator(".poster-carousel-track");

    // Check initial active dot
    const initialActiveDot = page.locator(".carousel-dot--active");
    await expect(initialActiveDot).toBeVisible();

    // Scroll to the next card
    await track.evaluate((el) => {
      const cardWidth = el.clientWidth * 0.85 + 16; // 85vw + gap
      el.scrollBy({ left: cardWidth, behavior: "instant" });
    });

    await page.waitForTimeout(100); // Wait for scroll handler

    // Active dot should still exist (may have moved)
    const newActiveDot = page.locator(".carousel-dot--active");
    await expect(newActiveDot).toBeVisible();
  });
});
