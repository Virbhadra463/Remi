import { chromium, expect } from "@playwright/test";
import assert from "node:assert/strict";
const browser = await chromium.launch({
  channel: process.env.REMI_BROWSER || "chrome",
  headless: true,
  args: [
    "--use-fake-device-for-media-stream",
    "--use-fake-ui-for-media-stream",
  ],
});
try {
  const page = await browser.newPage();
  page.setDefaultTimeout(8000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const keys = Array.from({ length: 50 }, (_, i) =>
    i.toString(16).padStart(64, "0"),
  );
  const png = Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=",
    "base64",
  );
  let removed = false;
  let posted = false;
  await page.route("**/api/remi/**", async (route) => {
    const req = route.request();
    const url = new URL(req.url());
    if (url.pathname.endsWith("/photos")) return route.fulfill({ json: keys });
    if (url.pathname.endsWith("/search")) {
      if (req.method() === "GET")
        return route.fulfill({ status: 404, json: { detail: "no_reference" } });
      if (req.method() === "DELETE") {
        removed = true;
        return route.fulfill({ status: 204 });
      }
      assert.equal(req.headers()["x-face-consent"], "yes");
      posted = true;
      return route.fulfill({
        json: [
          { photo_key: keys[0], similarity: 0.65, box: [0.1, 0.1, 0.4, 0.5] },
        ],
      });
    }
    return route.fulfill({ contentType: "image/png", body: png });
  });
  const button = (name) => page.getByRole("button", { name, exact: true });
  await page.goto(process.env.REMI_TEST_URL + "#" + "x".repeat(43));
  await expect(
    page.getByRole("button", { name: /All photos 50/ }),
  ).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  for (const [width, height] of [
    [1366, 820],
    [390, 844],
    [320, 680],
  ]) {
    await page.setViewportSize({ width, height });
    assert(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    );
    if (process.env.REMI_SCREENSHOTS)
      await page.screenshot({
        path: "data/home" + width + ".png",
        fullPage: true,
      });
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: /All photos/ }).click();
  await expect(page.locator("article")).toHaveCount(24);
  await expect(page.locator("article img").first()).toBeVisible();
  assert((await page.locator("article img").count()) < 24);
  await button("Open photo 1").click();
  await button("Next photo").click();
  await expect(page.getByText("2 / 50")).toBeVisible();
  await page.keyboard.press("Escape");
  await button("Show more").click();
  await button("Show more").click();
  await expect(page.locator("article")).toHaveCount(50);
  await button("New selfie").click();
  await page
    .locator("input[type=file]")
    .setInputFiles({ name: "mock.png", mimeType: "image/png", buffer: png });
  await expect(button("Find my photos")).toBeDisabled();
  await page.getByRole("checkbox").check();
  await button("Find my photos").click();
  await expect(page.locator("article")).toHaveCount(1);
  assert(posted);
  await button("Delete my face reference").click();
  await expect(button("Record a short video")).toBeVisible();
  assert(removed);
  await button("Record a short video").click();
  await button("Record 3 seconds").click();
  await expect(page.locator("video[controls]")).toBeVisible({ timeout: 12000 });
  await page.getByRole("checkbox").check();
  await button("Find my photos").click();
  await expect(page.locator("article")).toHaveCount(1);
  assert.deepEqual(errors, []);
  console.log(
    "PASS responsive home, lazy gallery, viewer, 50 previews, file consent, deletion, simulated camera recording and frame submission",
  );
} finally {
  await browser.close();
}
console.log("Chrome closed");
process.exit(0);
