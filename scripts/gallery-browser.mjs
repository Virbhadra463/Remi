import { chromium, expect } from "@playwright/test";
import assert from "node:assert/strict";
const browser = await chromium.launch({
  channel: process.env.REMI_BROWSER || "chrome",
  headless: true,
  args: [
    "--use-fake-device-for-media-stream",
    "--use-fake-ui-for-media-stream",
    "--disable-accelerated-video-encode",
    "--disable-backgrounding-occluded-windows",
    "--disable-renderer-backgrounding",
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
    if (url.pathname.endsWith("/search/outfits"))
      return route.fulfill({ json: { available: true } });
    if (url.pathname.endsWith("/photos/details")) {
      return route.fulfill({
        json: Object.fromEntries(
          keys.map((key, i) => [
            key,
            {
              size: 2097152,
              date: new Date(Date.UTC(2026, 11, 30 - i)).toISOString(),
              folders:
                i === 0
                  ? [["city", "Amritsar"]]
                  : i === 2
                    ? [
                        ["city", "Amritsar"],
                        ["park", "Park"],
                      ]
                    : [["other", "Other"]],
            },
          ]),
        ),
      });
    }
    if (url.pathname.endsWith("/videos"))
      return route.fulfill({
        json: ["Trip.MOV", "Trail.MP4", "Trail.LRF"].map((name, i) => ({
          name,
          key: keys[i],
          duration: 65000,
          info: {
            folders: i === 1 ? [["city", "Amritsar"]] : [],
            date: new Date(Date.UTC(2026, 11, 30 - i)).toISOString(),
          },
          size: 50000000,
          drive_url: "https://drive.google.com/file/d/mock" + i + "/view",
        })),
      });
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
      assert.equal(
        req.headers()["x-outfit-consent"],
        posted ? "yes" : undefined,
      );
      const outfit = {
        ...candidate,
        kind: "outfit",
        review_key: "body",
        photo_key: keys[2],
        box: [0.2, 0.05, 0.6, 0.98],
      };
      posted = true;
      return route.fulfill({
        json: req.headers()["x-outfit-consent"]
          ? [candidate, outfit]
          : [candidate],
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
  await expect(page.getByText(/50 selected.*100.0 MiB/)).toBeVisible();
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
  await expect(button("Show more")).toHaveCount(0);
  await expect(page.locator("article")).toHaveCount(50);
  await page.reload();
  await page.getByRole("button", { name: /All photos/ }).click();
  await expect(button("Open photo 24")).toBeVisible();
  await expect(button("Show more")).toHaveCount(0);
  await button("Open photo 24").scrollIntoViewIfNeeded();
  await expect(button("Open photo 50")).toBeVisible();
  await expect(button("Show more")).toHaveCount(0);
  const folders = page.getByLabel("Drive folder", { exact: true });
  const order = page.getByLabel("Sort order", { exact: true });
  await folders.selectOption("city");
  await expect(page.locator("article")).toHaveCount(2);
  await order.selectOption("oldest");
  await save("Download all (2) · ZIP", "Remi.zip");
  assert.deepEqual(saves.at(-1), { keys: [keys[2], keys[0]], archive: true });
  if (process.env.REMI_SCREENSHOTS)
    await page.screenshot({ path: "data/filters.png" });
  await button("Open photo 1").click();
  await save("Download original", "trip photo.png");
  assert.deepEqual(saves.at(-1), { keys: [keys[2]], archive: false });
  await page.keyboard.press("Escape");
  await order.selectOption("newest");
  await save("Download all (2) · ZIP", "Remi.zip");
  assert.deepEqual(saves.at(-1), { keys: [keys[0], keys[2]], archive: true });
  await folders.selectOption("park");
  await expect(page.locator("article")).toHaveCount(1);
  await folders.selectOption("");
  await button("New selfie").click();
  await page
    .locator("input[type=file]")
    .setInputFiles({ name: "mock.png", mimeType: "image/png", buffer: png });
  await expect(button("Find my photos")).toBeDisabled();
  await page.getByLabel(/I agree to face matching/).check();
  await button("Find my photos").click();
  await expect(page.locator("article")).toHaveCount(1);
  assert(posted);
  await expect(order).toHaveValue("rank");
  await folders.selectOption("other");
  await expect(page.locator("article")).toHaveCount(0);
  await folders.selectOption("");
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
  // Hold a synthetic ZIP halfway through the real browser save path.
  await page.evaluate(() => {
    const originalFetch = window.fetch;
    window.fetch = async (...args) => {
      if (!String(args[0]).endsWith("/download")) return originalFetch(...args);
      window.fetch = originalFetch;
      return new Response(
        new ReadableStream({
          start(controller) {
            setTimeout(() => controller.enqueue(new Uint8Array(1048576)), 1100);
            window.finishZip = () => {
              controller.enqueue(new TextEncoder().encode("Remi missing=0"));
              controller.close();
            };
          },
        }),
      );
    };
  });
  await button("Download all (1) · ZIP").click();
  await expect(page.getByText(/Saving ZIP.*50%.*about .* left/)).toBeVisible();
  if (process.env.REMI_SCREENSHOTS)
    await page.screenshot({ path: "data/zip-progress.png" });
  await page.evaluate(() => window.finishZip());
  await expect(page.getByText("ZIP ready with 1 original.")).toBeVisible();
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
  await page.locator("video[controls]").evaluate(async (clip) => {
    await clip.play();
    clip.pause();
  });
  await page.getByLabel(/I agree to face matching/).check();
  await page.getByLabel(/Include possible outfit matches/).check();
  await button("Find my photos").click();
  await expect(page.locator("article")).toHaveCount(2);
  await button("Open Possible outfit matches 1").click();
  await expect(page.getByText(/Check the highlighted outfit/)).toBeVisible();
  await expect(page.locator(".faceMark")).toHaveCount(1);
  if (process.env.REMI_SCREENSHOTS)
    await page.screenshot({ path: "data/outfit-review.png" });
  await button("Close review").click();
  // Hold the foreground image open while the next twelve load. Exercise the
  // real dialog and request queue without a private album or physical camera.
  const series = keys.slice(0, 16).map((photo_key, i) => ({
    ...candidate,
    photo_key,
    review_key: "test" + i,
  }));
  const largeRequests = [];
  let unblock;
  const held = new Promise((resolve) => {
    unblock = resolve;
  });
  let active = 0;
  let peak = 0;
  await page.route("**/api/remi/search", (route) =>
    route.fulfill({ json: series }),
  );
  await page.route("**/api/remi/search/review", (route) => {
    const { answer, review_key } = route.request().postDataJSON();
    if (answer === "skip" && review_key === "test0")
      return route.fulfill({ json: series });
    assert.equal(review_key, "test1");
    assert.equal(answer, "no");
    return route.fulfill({ json: [series[15], series[2]] });
  });
  await page.route("**/api/remi/photos/*?large=true", async (route) => {
    const index = keys.indexOf(
      new URL(route.request().url()).pathname.split("/").at(-1),
    );
    largeRequests.push(index);
    peak = Math.max(++active, peak);
    if (index === 0) await held;
    active--;
    if (index === 15 && largeRequests.filter((n) => n === 15).length === 1)
      return route.fulfill({
        status: 502,
        json: { detail: "preview_unavailable" },
      });
    return route.fulfill({ contentType: "image/svg+xml", body: mockPhoto });
  });
  await page.reload();
  await button("Matches").click();
  await expect(page.locator("article img").first()).toBeVisible();
  await button("Review photos").click();
  await expect(page.getByAltText("Preparing photo for review")).toBeVisible();
  await expect(button("Yes")).toBeDisabled();
  await expect(page.locator(".faceMark")).toHaveCount(0);
  await expect.poll(() => largeRequests.length).toBe(13);
  assert.deepEqual(
    [...largeRequests].sort((a, b) => a - b),
    Array.from({ length: 13 }, (_, i) => i),
  );
  assert(peak > 1 && peak <= 3);
  unblock();
  await expect(button("Yes")).toBeEnabled();
  await button("Skip").click();
  await expect.poll(() => largeRequests.includes(13)).toBe(true);
  await expect(button("Yes")).toBeEnabled();
  assert.equal(largeRequests.filter((n) => n === 1).length, 1);
  await button("No").click();
  await expect(button("Retry preview")).toBeVisible();
  await expect(button("Yes")).toBeDisabled();
  await button("Retry preview").click();
  await expect(button("Yes")).toBeEnabled();
  const previewUrl = await page
    .getByAltText("Trip photo for review")
    .getAttribute("src");
  await button("Close review").click();
  await expect
    .poll(() =>
      page.evaluate(
        async (url) =>
          fetch(url).then(
            () => true,
            () => false,
          ),
        previewUrl,
      ),
    )
    .toBe(false);
  assert(!largeRequests.includes(14));
  const bulk = series.map((m, i) => ({ ...m, kind: i ? "auto" : "confirmed" }));
  await page.route("**/api/remi/search/review", (route) => {
    const { answer, review_key } = route.request().postDataJSON();
    if (answer === "no") {
      assert.equal(review_key, "test1");
      return route.fulfill({
        json: bulk.filter((m) => m.review_key !== review_key),
      });
    }
    return route.fulfill({ json: answer === "yes" ? bulk : series });
  });
  await page.reload();
  await button("Matches").click();
  await button("Review photos").click();
  await button("Yes").click();
  await expect(page.getByText("16 confirmed", { exact: true })).toBeVisible();
  await expect(
    page.locator(".reviewTag").filter({ hasText: "Auto" }),
  ).toHaveCount(15);
  await button("Select confirmed").click();
  await expect(page.getByText(/^16 selected.*32\.0 MiB$/)).toBeVisible();
  await button("Clear selection").click();
  await button("Open Confirmed 2").click();
  await button("No").click();
  await expect(page.getByText("15 confirmed", { exact: true })).toBeVisible();
  if (process.env.REMI_SCREENSHOTS)
    await page.screenshot({ path: "data/auto-confirm.png" });
  await page.reload();
  await button("Matches").click();
  await button("Review photos").click();
  for (let i = 1; i <= 10; i++) {
    await expect(page.getByText(`Quick review ${i}/10`)).toBeVisible();
    await button("Skip").click();
  }
  await expect(button("Close review")).toHaveCount(0);
  await expect(button("Review photos")).toHaveCount(0);
  await expect(button("Open Likely matches 11")).toBeVisible();
  let yesCount = 0;
  await page.route("**/api/remi/search/review", (route) => {
    assert.equal(route.request().postDataJSON().answer, "yes");
    yesCount++;
    return route.fulfill({
      json: series.map((m, i) =>
        i < yesCount ? { ...m, kind: "confirmed" } : m,
      ),
    });
  });
  await page.reload();
  await button("Matches").click();
  await button("Review photos").click();
  for (let i = 1; i <= 3; i++) {
    await expect(page.getByText(`Quick review ${i}/10`)).toBeVisible();
    await button("Yes").click();
  }
  await expect(button("Close review")).toHaveCount(0);
  await expect(button("Review photos")).toHaveCount(0);
  await expect(page.getByText("3 confirmed", { exact: true })).toBeVisible();
  for (const width of [1366, 390, 320]) {
    await page.setViewportSize({ width, height: 844 });
    await button("Videos").click();
    await expect(page.locator(".clips article")).toHaveCount(3);
    await expect(page.getByText("LRF preview", { exact: false })).toBeVisible();
    assert(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    );
    if (process.env.REMI_SCREENSHOTS)
      await page.screenshot({ path: "data/videos" + width + ".png" });
  }
  await folders.selectOption("city");
  await expect(page.locator(".clips article")).toHaveCount(1);
  await expect(
    page.getByRole("link", { name: /Open Trail.MP4 in Google Drive/ }),
  ).toBeVisible();
  await folders.selectOption("");
  await order.selectOption("oldest");
  await expect(page.locator(".clipFrame a").first()).toHaveAttribute(
    "aria-label",
    "Open Trail.LRF in Google Drive (new tab)",
  );
  await order.selectOption("newest");
  const beforeOpen = saves.length;
  await page
    .context()
    .route("https://drive.google.com/**", (route) =>
      route.fulfill({ contentType: "text/html", body: "Mock Drive" }),
    );
  const popup = page.context().waitForEvent("page", { timeout: 8000 });
  await page
    .getByRole("link", { name: /Open Trip.MOV in Google Drive/ })
    .click();
  const drive = await popup;
  await expect(drive).toHaveURL("https://drive.google.com/file/d/mock0/view");
  await drive.close();
  assert.equal(saves.length, beforeOpen);
  await expect(page.locator("video")).toHaveCount(0);
  await page.getByRole("button", { name: "Download original" }).first().click();
  await expect
    .poll(() => saves.at(-1))
    .toEqual({ archive: false, keys: [keys[0]] });
  await page.getByLabel("Select Trip.MOV").check();
  await page.getByLabel("Select Trail.MP4").check();
  await page.getByRole("button", { name: /Download selected/ }).click();
  await expect
    .poll(() => saves.at(-1))
    .toEqual({ archive: true, keys: keys.slice(0, 2) });
  await button("Clear selection").click();
  await button("Select all").click();
  await expect(page.getByText(/3 selected/)).toBeVisible();
  await button("Clear selection").click();
  await page.getByRole("button", { name: /Download all/ }).click();
  await expect
    .poll(() => saves.at(-1))
    .toEqual({ archive: true, keys: keys.slice(0, 3) });
  await page.route("**/api/remi/videos", (route) =>
    route.fulfill({
      json: Array.from({ length: 125 }, (_, i) => ({
        name: "Clip" + i + ".MP4",
        key: i.toString(16).padStart(64, "0"),
        duration: null,
        size: 1000,
        info: { folders: [], date: null },
        drive_url: "https://drive.google.com/file/d/mock" + i + "/view",
      })),
    }),
  );
  await button("Refresh").click();
  const clips = page.locator(".clips article");
  for (const count of [24, 72, 120, 125]) {
    await expect(clips).toHaveCount(count);
    await expect(button("Show more")).toHaveCount(0);
    await clips.last().scrollIntoViewIfNeeded();
  }
  if (process.env.REMI_SCREENSHOTS)
    await page.screenshot({ path: "data/continuous.png" });
  assert.deepEqual(errors, []);
  console.log(
    "PASS responsive gallery, camera, consent, review geometry, 12-photo preload, reranking, retry and cleanup",
  );
} finally {
  await browser.close();
}
console.log("Chrome closed");
process.exit(0);
