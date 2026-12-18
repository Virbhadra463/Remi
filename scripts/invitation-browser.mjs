import { chromium, expect } from "@playwright/test";
import assert from "node:assert/strict";
const browser = await chromium.launch({
  channel: process.env.REMI_BROWSER || "msedge",
});
try {
  const context = await browser.newContext({
    viewport: { width: 390, height: 844 },
  });
  const page = await context.newPage();
  const origin = "https://test.onrender.com";
  let calls = 0;
  let allowed = false;
  let reference = false;
  await context.route("https://accounts.google.com/gsi/client", (route) =>
    route.fulfill({
      contentType: "application/javascript",
      body: `window.google={accounts:{id:{
      initialize(o){this.cb=o.callback},
      renderButton(el){const b=document.createElement("button");b.textContent="Test Google";b.onclick=()=>this.cb({credential:"test"});el.append(b)}
    }}}`,
    }),
  );
  await context.route(origin + "/api/**", (route) => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    if (path === "/api/challenge")
      return route.fulfill({
        json: {
          nonce: (allowed ? "y" : "n").repeat(43),
          client: "test",
          registration: allowed ? "open" : "invite",
        },
      });
    if (path === "/api/session" && req.method() === "POST")
      return route.fulfill(
        allowed
          ? { json: { token: "t".repeat(43) } }
          : { status: 403, json: {} },
      );
    assert.equal(req.headers().authorization, "Bearer " + "t".repeat(43));
    calls++;
    if (path === "/api/search") {
      if (req.method() === "DELETE") {
        reference = false;
        return route.fulfill({ status: 204 });
      }
      if (req.method() === "POST") reference = true;
      return reference
        ? route.fulfill({ json: [] })
        : route.fulfill({ status: 404, json: { detail: "no_reference" } });
    }
    if (path === "/api/session") return route.fulfill({ status: 204 });
    return route.fulfill({ json: [] });
  });
  await page.goto(process.env.REMI_TEST_URL);
  const login = page.getByText("Test Google");
  await expect(login).toBeVisible();
  assert.equal(calls, 0);
  await login.click();
  await expect(page.getByText(/isn’t on the trip list/)).toBeVisible();
  assert.equal(calls, 0);
  allowed = true;
  await page.reload();
  await expect(page.getByText(/Sign in with Google to browse/)).toBeVisible();
  await login.click();
  await expect(page.getByText("Upload your selfie")).toBeVisible();
  await expect.poll(() => calls).toBeGreaterThanOrEqual(2);
  await page.getByText("Sign out").click();
  await expect(login).toBeVisible();
  if (process.env.REMI_SCREENSHOTS)
    await page.screenshot({ path: "data/invitation.png" });
  await expect(page.getByRole("checkbox")).toHaveCount(0);
  await expect(page.getByText(/stays signed in for 30 days/)).toBeVisible();
  await login.click();
  const upload = page.getByText("Upload your selfie");
  await expect(upload).toBeVisible();
  const cookies = await page.context().cookies();
  const cookie = cookies.find((c) => c.name === "__Host-remi-device");
  assert(cookie?.secure && cookie.httpOnly && cookie.sameSite === "Lax");
  assert(cookie.expires > Date.now() / 1000 + 29 * 86400);
  assert(!(await page.evaluate(() => document.cookie)).includes("remi-device"));
  await upload.click();
  await page.locator("input[type=file]").setInputFiles({
    name: "test.png",
    mimeType: "image/png",
    buffer: Buffer.from(
      "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=",
      "base64",
    ),
  });
  await page.getByLabel(/I agree to face matching and saving/).check();
  await page.getByText("Find my photos").click();
  await expect(page.getByText("Delete my face reference")).toBeVisible();
  await page.close();
  const reopened = await context.newPage();
  await reopened.goto(process.env.REMI_TEST_URL);
  await expect(reopened.getByText("View my matches")).toBeVisible();
  await reopened.getByText("Delete my face reference").click();
  await expect(reopened.getByText("Upload your selfie")).toBeVisible();
  await reopened.reload();
  await expect(reopened.getByText("Upload your selfie")).toBeVisible();
  await reopened.getByText("Sign out").click();
  await expect(reopened.getByText("Test Google")).toBeVisible();
  assert(
    !(await context.cookies()).some((c) => c.name === "__Host-remi-device"),
  );
  console.log(
    "PASS private and trusted sign-in, cookie flags, restore, delete and logout",
  );
} finally {
  await browser.close();
}
