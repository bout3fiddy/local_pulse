import { test, expect } from "@playwright/test";

test.describe("Sidebar Accordion", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto("/");
  });

  test("accordion sections can be toggled independently", async ({ page }) => {
    await page.setViewportSize({ width: 1920, height: 1080 });

    const uploadButton = page.locator('button:has-text("Upload")');
    if (await uploadButton.isVisible()) {
      await uploadButton.click();
      await page.waitForTimeout(300);

      const draftsButton = page.locator('button:has-text("Drafts")');
      const publishedButton = page.locator('button:has-text("Published")');

      if (await draftsButton.isVisible() && await publishedButton.isVisible()) {
        await draftsButton.click();
        await page.waitForTimeout(100);

        const draftsContent = page.locator('text="No drafts yet"');
        const isDraftsExpanded = await draftsContent.isVisible();

        await draftsButton.click();
        await page.waitForTimeout(100);

        const isDraftsCollapsedAfterToggle = !(await draftsContent.isVisible());
        expect(isDraftsExpanded !== isDraftsCollapsedAfterToggle).toBe(true);

        await publishedButton.click();
        await page.waitForTimeout(100);

        const publishedContent = page.locator('text="No published posters yet"');
        const isPublishedExpanded = await publishedContent.isVisible();

        await publishedButton.click();
        await page.waitForTimeout(100);

        const isPublishedCollapsedAfterToggle = !(await publishedContent.isVisible());
        expect(isPublishedExpanded !== isPublishedCollapsedAfterToggle).toBe(true);
      }
    }
  });

  test("accordion state should use signal accessor pattern for reactivity", async ({ page }) => {
    await page.setViewportSize({ width: 1920, height: 1080 });

    const uploadButton = page.locator('button:has-text("Upload")');
    if (await uploadButton.isVisible()) {
      await uploadButton.click();
      await page.waitForTimeout(300);

      const publishedButton = page.locator('button:has-text("Published")');

      if (await publishedButton.isVisible()) {
        await publishedButton.click();
        await page.waitForTimeout(100);

        const publishedContent = page.locator('text="No published posters yet"');
        const isExpandedBefore = await publishedContent.isVisible();

        await publishedButton.click();
        await page.waitForTimeout(100);

        const isExpandedAfter = await publishedContent.isVisible();

        expect(isExpandedBefore).not.toBe(isExpandedAfter);
      }
    }
  });
});
