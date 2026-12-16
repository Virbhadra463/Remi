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
  await page.addInitScript(() => {
    Object.defineProperty(window, "showSaveFilePicker", {
      value: undefined,
      configurable: true,
    });
  });
  const saves = [];
  const preloads = new Set();
  const tiles = new Set();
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
  const candidate = {
    photo_key: keys[0],
    review_key: "face1",
    kind: "match",
    similarity: 0.65,
    box: [0.6, 0.2, 0.8, 0.55],
  };
  const confirmed = { ...candidate, kind: "confirmed", can_undo: true };
  const nearby = {
    photo_key: keys[1],
    review_key: "time1",
    kind: "nearby",
    box: null,
    delta: 37,
    similarity: 0,
  };
  const mockPhoto =
    '<svg xmlns="http://www.w3.org/2000/svg" width="600" height="400"><rect width="600" height="400" fill="#c5cbe3"/><circle cx="130" cy="150" r="60" fill="#4056a1"/><circle cx="420" cy="150" r="60" fill="#4056a1"/></svg>';
  await page.route("**/api/remi/**", async (route) => {
    const req = route.request();
    const url = new URL(req.url());
    if (url.pathname.includes("/photos/")) {
      const id = url.pathname.split("/").at(-1);
      if (url.searchParams.has("prefetch")) {
        preloads.add(id);
        if (id === keys[1]) return route.fulfill({ status: 204 });
      } else if (!url.searchParams.has("large")) tiles.add(id);
    }
    if (url.pathname.endsWith("/download")) {
      const body = req.postDataJSON();
      saves.push(body);
      if (!body.archive && body.keys[0] === keys[1])
        return route.fulfill({
          status: 502,
          json: { detail: "original_unavailable" },
        });
      return route.fulfill(
        body.archive
          ? {
              contentType: "application/zip",
              body: "PK mock Remi missing=" + (body.keys.length === 2 ? 1 : 0),
            }
          : {
              headers: {
                "content-disposition":
                  "attachment; filename*=UTF-8''trip%20photo.png",
              },
              body: png,
            },
      );
    }
    if (url.pathname.endsWith("/photos")) return route.fulfill({ json: keys });
    if (url.pathname.endsWith("/nearby"))
      return route.fulfill({ json: [confirmed, nearby] });
    if (url.pathname.endsWith("/review")) {
      const { answer, review_key } = req.postDataJSON();
      assert.equal(review_key, answer === "no" ? "time1" : "face1");
      return route.fulfill({
        json: [answer === "yes" || answer === "no" ? confirmed : candidate],
      });
    }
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
        json: [candidate],
      });
    }
    return route.fulfill({ contentType: "image/svg+xml", body: mockPhoto });
  });
  const button = (name) => page.getByRole("button", { name, exact: true });
  await page.goto(process.env.REMI_TEST_URL + "#" + "x".repeat(43));
  await expect(
    page.getByRole("button", { name: /All photos 50/ }),
  ).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  await expect.poll(() => preloads.size).toBe(8);
  assert.equal(tiles.size, 0);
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
  await expect(page.locator("article img").nth(1)).toBeVisible();
  assert(!tiles.has(keys[0]) && tiles.has(keys[1]));
  assert((await page.locator("article img").count()) < 24);
  async function save(label, name) {
    const event = page.waitForEvent("download");
    await button(label).click();
    const file = await event;
    assert.equal(file.suggestedFilename(), name);
    assert.equal(await file.failure(), null);
  }
  await save("Download all (50) · ZIP", "Remi.zip");
  assert.deepEqual(saves.at(-1), { keys, archive: true });
  await page.getByLabel("Select photo 1", { exact: true }).check();
  await page.getByLabel("Select photo 3", { exact: true }).check();
  if (process.env.REMI_SCREENSHOTS)
    await page.screenshot({ path: "data/downloads390.png" });
  await save("Download selected · ZIP", "Remi.zip");
  assert.deepEqual(saves.at(-1), { keys: [keys[0], keys[2]], archive: true });
  await expect(page.getByText(/1 unavailable/)).toBeVisible();
  await button("Clear selection").click();
  await button("Select all").click();
  await expect(page.getByText("50 selected")).toBeVisible();
  await button("Clear selection").click();
  await button("Open photo 1").click();
  await save("Download original", "trip photo.png");
  assert.deepEqual(saves.at(-1), { keys: [keys[0]], archive: false });
  await button("Next photo").click();
  await button("Download original").click();
  await expect(page.getByText(/Original unavailable/)).toBeVisible();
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
  await page.getByRole("dialog").getByRole("checkbox").check();
  await button("Find my photos").click();
  await expect(page.locator("article")).toHaveCount(1);
  assert(posted);
  await page.evaluate(() => {
    Object.defineProperty(window, "showSaveFilePicker", {
      value: async () => ({
        createWritable: async () =>
          new WritableStream({
            write(data) {
              window.saved =
                (window.saved || "") + new TextDecoder().decode(data);
            },
          }),
      }),
    });
  });
  await button("Download all (1) · ZIP").click();
  await expect(page.getByText("ZIP ready with 1 original.")).toBeVisible();
  assert.equal(
    await page.evaluate(() => window.saved),
    "PK mock Remi missing=0",
  );
  assert.deepEqual(saves.at(-1), { keys: [keys[0]], archive: true });
  await button("Review photos").click();
  await save("Download original", "trip photo.png");
  await expect(
    page.getByRole("heading", { name: "Is this you?" }),
  ).toBeVisible();
  await expect(button("Yes")).toBeEnabled();
  for (const [width, height] of [
    [390, 844],
    [1366, 820],
  ]) {
    await page.setViewportSize({ width, height });
    const stage = await page.locator(".reviewDialog .photo").boundingBox();
    const frame = await page.locator(".faceMark .frame").boundingBox();
    const scale = Math.min(stage.width / 600, stage.height / 400);
    assert(
      Math.abs(
        frame.x + frame.width / 2 - (stage.x + stage.width / 2 + 120 * scale),
      ) < 2,
    );
    assert(
      Math.abs(
        frame.y + frame.height / 2 - (stage.y + stage.height / 2 - 50 * scale),
      ) < 2,
    );
    if (process.env.REMI_SCREENSHOTS)
      await page.screenshot({ path: "data/review" + width + ".png" });
  }
  await button("Skip").click();
  await expect(page.getByText("Skipped", { exact: true })).toBeVisible();
  await button("Open Likely matches 1").click();
  await button("Yes").click();
  await button("Undo").click();
  await button("Open Likely matches 1").click();
  await button("Yes").click();
  await button("Find nearby photos").click();
  await button("Open Taken nearby in time 1").click();
  await expect(page.locator(".faceMark")).toHaveCount(0);
  await expect(page.getByText("Are you in this photo?")).toBeVisible();
  await button("No").click();
  await expect(page.locator("article")).toHaveCount(1);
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
