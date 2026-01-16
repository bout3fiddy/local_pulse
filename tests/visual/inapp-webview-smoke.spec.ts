import { test, expect } from "@playwright/test";

const IN_APP_USER_AGENTS = [
  {
    label: "telegram-ios",
    userAgent:
      "Mozilla/5.0 (iPhone; CPU iPhone OS 15_3_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.3 Mobile/15E148 Safari/604.1 Telegram 3.6.1123",
  },
  {
    label: "facebook-ios",
    userAgent:
      "Mozilla/5.0 (iPhone; CPU iPhone OS 8_2 like Mac OS X) AppleWebKit/600.1.4 (KHTML, like Gecko) Mobile/12D508 [FBAN/FBIOS;FBAV/27.0.0.10.12;FBBV/8291884;FBDV/iPhone7,1;FBMD/iPhone;FBSN/iPhone OS;FBSV/8.2;FBSS/3; FBCR/vodafoneIE;FBID/phone;FBLC/en_US;FBOP/5]",
  },
  {
    label: "instagram-ios",
    userAgent:
      "Mozilla/5.0 (iPhone; CPU iPhone OS 12_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 Instagram 93.0.0.14.101 (iPhone10,4; iOS 12_2; en_US; en-US; scale=2.00; gamut=normal; 750x1334; 153868846)",
  },
];

test.use({ browserName: "webkit", viewport: { width: 390, height: 844 } });

test.describe("In-app webview smoke", () => {
  for (const { label, userAgent } of IN_APP_USER_AGENTS) {
    test(`loads the landing page with ${label} user agent`, async ({ browser }, testInfo) => {
      const baseURL = testInfo.project.use.baseURL as string | undefined;
      if (!baseURL) {
        throw new Error("baseURL must be configured for in-app webview smoke tests");
      }

      const pageErrors: string[] = [];
      const context = await browser.newContext({
        baseURL,
        userAgent,
        viewport: { width: 390, height: 844 },
      });
      const page = await context.newPage();

      page.on("pageerror", (error) => {
        pageErrors.push(error.message);
      });

      await page.goto("/");
      await expect(page.locator(".header-logo")).toBeVisible();

      expect(pageErrors).toEqual([]);
      await context.close();
    });
  }
});
