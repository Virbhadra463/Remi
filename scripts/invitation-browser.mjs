import { chromium, expect } from "@playwright/test";
import assert from "node:assert/strict";
const browser = await chromium.launch({
  channel: process.env.REMI_BROWSER || "msedge",
});
try {
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
  const origin = "https://test.onrender.com";
  let calls = 0;
  let allowed = false;
  await page.route("https://accounts.google.com/gsi/client", (route) =>
    route.fulfill({
      contentType: "application/javascript",
      body: `window.google={accounts:{id:{
      initialize(o){this.cb=o.callback},
      renderButton(el){const b=document.createElement("button");b.textContent="Test Google";b.onclick=()=>this.cb({credential:"test"});el.append(b)}
    }}}`,
    }),
  );
  await page.route(origin + "/api/**", (route) => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    if (path === "/api/challenge")
      return route.fulfill({
        json: {
          nonce: "n".repeat(43),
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
  console.log("PASS locked, uninvited, invited and signed out");
} finally {
  await browser.close();
}
