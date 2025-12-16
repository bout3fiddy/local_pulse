import { test, expect } from "@playwright/test";

test.describe("Button Component System", () => {
  test("all buttons should have consistent base styling", async ({ page }) => {
    await page.goto("/");

    // Click to expand a card and reveal buttons
    const firstCard = page.locator(".poster-card-wrapper").first();
    await firstCard.click();
    await page.waitForTimeout(500);

    // Check share button has .btn class
    const shareBtn = page.locator(".expanded-share-btn");
    await expect(shareBtn).toHaveClass(/btn/);
    await expect(shareBtn).toHaveClass(/btn--primary/);
  });

  test("view details button should have correct classes", async ({ page }) => {
    await page.goto("/");

    const viewDetailsBtn = page.locator(".poster-view-details-btn").first();
    await expect(viewDetailsBtn).toHaveClass(/btn/);
    await expect(viewDetailsBtn).toHaveClass(/btn--primary/);
    await expect(viewDetailsBtn).toHaveClass(/btn--sm/);
  });
});
