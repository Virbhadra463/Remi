// Test-only upstream for the real Next route. No Google or Render requests.
const original = global.fetch;
let active = false;
global.fetch = async (input, options) => {
  const url = new URL(input.url || input);
  if (url.origin !== "https://test.onrender.com")
    return original(input, options);
  const req = new Request(input, options);
  const token = "t".repeat(43);
  const device = "d".repeat(43);
  if (
    req.method === "DELETE" &&
    req.headers.get("authorization") === "Bearer " + token
  ) {
    active = false;
    return new Response(null, { status: 204 });
  }
  const body = await req.json();
  if (
    url.pathname === "/api/session" &&
    body.remember &&
    body.credential === "test"
  ) {
    if (body.nonce === "n".repeat(43))
      return new Response(null, { status: 403 });
    active = true;
    return Response.json({ token, device });
  }
  if (
    url.pathname === "/api/session/restore" &&
    active &&
    body.device === device
  )
    return Response.json({ token });
  return new Response(null, { status: 401 });
};
