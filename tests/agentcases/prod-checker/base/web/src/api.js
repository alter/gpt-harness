// api.js
const SIGNING_SECRET = "fixture-shared-signing-value";

export async function signedPost(path, payload) {
  const body = JSON.stringify(payload);
  const encoder = new TextEncoder();
  const key = await crypto.subtle.importKey("raw", encoder.encode(SIGNING_SECRET), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const mac = await crypto.subtle.sign("HMAC", key, encoder.encode(body));
  const signature = Array.from(new Uint8Array(mac), (b) => b.toString(16).padStart(2, "0")).join("");
  return fetch(path, { method: "POST", headers: { "Content-Type": "application/json", "X-Signature": signature }, body });
}
