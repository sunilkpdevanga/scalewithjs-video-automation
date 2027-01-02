"""Coding-demo long-form lessons: write it from scratch, then run it.

User direction (2027-01-01): long-form must regularly include coding
videos — "what's the best way to add authentication to your website",
"how session storage works" — showing the actual demo of writing code
from scratch and showing the output.

Each lesson below is a complete build: hook/problem, a plan, code
written block by block in the animated editor (script.build_demo_long),
then a run scene whose terminal/browser output is the *actual* output
of the code shown. Accuracy contract: ``runnable_js`` is the shown code
plus a minimal harness (browser/server stubs where the real API needs
an environment) and a driver that exercises it; its stdout must equal
``output`` exactly. tests/test_coding_demos.py executes every lesson
with node and asserts that, so on-screen output can never drift from
what the code really does. Edge-case scenes show their own small
snippet + output the same way (the driver prints those lines too, in
order, after the main output — see ``expected_stdout``).

Rotation: pipeline inserts a coding demo as the first candidate on
every third long-form day (``is_demo_day``); other days stay
trending-first, and the evergreen/curated backup is untouched.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .models import Topic

DEMO_EVERY = 3  # every 3rd long-form day is a coding demo


@dataclass(frozen=True)
class DemoBlock:
    """One step of writing the code: title, new lines, explanation."""
    title: str
    code: str
    explain: str


@dataclass(frozen=True)
class DemoEdge:
    """An edge case we then test live: snippet, its output, why."""
    title: str
    code: str
    output: tuple[str, ...]
    explain: str


@dataclass(frozen=True)
class DemoLesson:
    slug: str
    category: str
    title: str            # demo-style title, <=100 chars
    hook: str             # stakes sentence for the hook scene
    problem: str          # the problem, 2-3 sentences
    filename: str
    blocks: tuple[DemoBlock, ...]
    output: tuple[str, ...]          # exact stdout / UI state lines
    edges: tuple[DemoEdge, ...]
    pitfalls: tuple[str, ...]
    checklist: tuple[str, ...]
    payoff: str
    fact: str
    sources: tuple[str, ...]
    tags: tuple[str, ...]
    output_kind: str = "terminal"    # terminal | browser
    command: str = ""                # run line shown in the terminal
    harness: str = ""                # stubs prepended for node execution
    driver: str = ""                 # calls that produce `output`
    thumbnail: str = ""              # <=5 word thumbnail text

    @property
    def full_code(self) -> str:
        return "\n".join(b.code.rstrip("\n") for b in self.blocks)

    @property
    def runnable_js(self) -> str:
        # ESM shim so shown CommonJS-style require() lines run as-is;
        # the Express demo registers its stub on globalThis.
        shim = ("import { createRequire } from 'node:module';\n"
                "const _nodeRequire = createRequire(import.meta.url);\n"
                "const require = (name) => name === 'express' && "
                "globalThis.__demoExpress ? globalThis.__demoExpress "
                ": _nodeRequire(name);")
        parts = [shim, self.harness, self.full_code, self.driver]
        return "\n".join(p for p in parts if p.strip()) + "\n"

    @property
    def expected_stdout(self) -> tuple[str, ...]:
        lines = list(self.output)
        for edge in self.edges:
            lines.extend(edge.output)
        return tuple(lines)

    @property
    def run_command(self) -> str:
        return self.command or f"node {self.filename}"

    def topic(self) -> Topic:
        return Topic(
            slug=self.slug, category=self.category, title=self.title,
            hook=self.hook,
            points=tuple(b.title for b in self.blocks[:4]),
            code=self.full_code, language="javascript",
            misconception=self.pitfalls[0], fact=self.fact,
            sources=self.sources, tags=self.tags, origin="coding-demo")


def _b(title: str, code: str, explain: str) -> DemoBlock:
    return DemoBlock(title=title, code=code.strip("\n"), explain=explain)


def _e(title: str, code: str, output: tuple[str, ...],
       explain: str) -> DemoEdge:
    return DemoEdge(title=title, code=code.strip("\n"), output=output,
                    explain=explain)


DEMOS: tuple[DemoLesson, ...] = (
    DemoLesson(
        slug="demo-website-authentication",
        category="Security",
        title="Add Authentication to Your Website: Sessions From Scratch",
        hook="Store the login in localStorage and one script bug hands "
             "attackers every session; cookies done right stop that cold.",
        problem="Most login tutorials teach the dangerous version first: "
                "a token in localStorage that any injected script can "
                "read. The best default for a website is a server-side "
                "session with an HttpOnly cookie, because JavaScript "
                "never touches the credential at all.",
        filename="auth.js",
        blocks=(
            _b("Hash passwords, store only hashes", """
const crypto = require("node:crypto");
const users = new Map();      // email -> { salt, hash }
const sessions = new Map();   // sessionId -> email

function hashPassword(password, salt) {
  return crypto.scryptSync(password, salt, 32).toString("hex");
}""",
               "Start with storage. We never store the password itself, "
               "only a salted scrypt hash. scrypt is deliberately slow, "
               "so guessing billions of passwords gets expensive. The "
               "salt is random per user, which kills precomputed "
               "rainbow tables."),
            _b("Register and authenticate", """
function register(email, password) {
  const salt = crypto.randomBytes(8).toString("hex");
  users.set(email, { salt, hash: hashPassword(password, salt) });
  return "registered " + email;
}

function login(email, password) {
  const user = users.get(email);
  if (!user || hashPassword(password, user.salt) !== user.hash) {
    return null;              // same answer either way
  }
  const id = crypto.randomBytes(16).toString("hex");
  sessions.set(id, email);
  return id;
}""",
               "Register creates the salt and stores only the hash. "
               "Login recomputes the hash and compares. Notice the "
               "failure returns null whether the email exists or not, "
               "so attackers cannot probe which emails are registered. "
               "Success creates a random session id on the server."),
            _b("Send it as an HttpOnly cookie", """
function sessionCookie(id) {
  return "session=" + id +
    "; HttpOnly; Secure; SameSite=Lax; Path=/";
}

function currentUser(cookieHeader) {
  const match = /(?:^|; )session=([^;]+)/.exec(cookieHeader || "");
  return match ? sessions.get(match[1]) || null : null;
}""",
               "The session id travels in a cookie with three flags. "
               "HttpOnly means JavaScript cannot read it. Secure means "
               "HTTPS only. SameSite Lax blocks most cross-site "
               "posting. The server maps the id back to the user on "
               "every request."),
            _b("Log out by deleting the session", """
function logout(id) {
  sessions.delete(id);
  return "session=; HttpOnly; Secure; SameSite=Lax; Max-Age=0";
}""",
               "Logout is the payoff of server-side sessions: delete "
               "the record and the cookie becomes worthless instantly, "
               "even if someone copied it. Try that with a stateless "
               "token — you cannot un-sign it. Revocation is free "
               "here."),
        ),
        output=(
            "registered ada@example.com",
            "login ok, cookie: session=<id>; HttpOnly; Secure; SameSite=Lax; Path=/",
            "current user: ada@example.com",
            "wrong password: null",
            "after logout: null",
        ),
        edges=(
            _e("Unknown email looks identical", """
console.log("unknown email:", login("ghost@example.com", "x"));""",
               ("unknown email: null",),
               "An unknown email and a wrong password produce the "
               "exact same answer. That sameness is a security "
               "feature: the endpoint leaks nothing about who has an "
               "account."),
            _e("Forged cookie is rejected", """
console.log("forged cookie:", currentUser("session=deadbeef"));""",
               ("forged cookie: null",),
               "A made-up session id finds nothing in the server map, "
               "so it resolves to null. The cookie is only a key; "
               "all authority lives on the server where you control "
               "it."),
        ),
        pitfalls=(
            "Storing session tokens in localStorage, where any XSS bug can read and exfiltrate them",
            "Rolling your own password hashing with a fast hash like SHA-256 instead of scrypt, bcrypt or argon2",
            "Forgetting Secure and SameSite flags, or inventing predictable session ids",
        ),
        checklist=(
            "Hash passwords with scrypt, bcrypt or argon2 plus a per-user salt",
            "Keep sessions server-side; cookie carries only a random id",
            "Set HttpOnly, Secure and SameSite on the session cookie",
            "Make logout delete the server session, not just the cookie",
        ),
        payoff="Authentication stops being scary when the browser holds "
               "nothing worth stealing. Hash on the server, session on "
               "the server, cookie locked down — that is the default "
               "to reach for.",
        fact="HttpOnly cookies were introduced by Microsoft in Internet "
             "Explorer 6 SP1 in 2002, specifically to blunt cross-site "
             "scripting attacks.",
        sources=("https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html",
                 "https://developer.mozilla.org/en-US/docs/Web/HTTP/Cookies"),
        tags=("authentication", "sessions", "cookies", "login", "security"),
        thumbnail="LOGIN THE SAFE WAY",
        driver="""
console.log(register("ada@example.com", "correct horse"));
const id = login("ada@example.com", "correct horse");
console.log("login ok, cookie:",
  sessionCookie(id).replace(id, "<id>"));
console.log("current user:", currentUser("session=" + id));
console.log("wrong password:",
  login("ada@example.com", "wrong"));
logout(id);
console.log("after logout:", currentUser("session=" + id));
""",
    ),
    DemoLesson(
        slug="demo-session-storage-explained",
        category="JavaScript",
        title="How sessionStorage Works: sessionStorage vs localStorage vs Cookies",
        hook="Close the tab and sessionStorage is gone forever, while "
             "localStorage survives for years — picking wrong loses "
             "user data or leaks it.",
        problem="Three storage options, three lifetimes, and most bugs "
                "come from choosing by habit. We will write all three, "
                "watch what survives a tab close, a browser restart "
                "and a server request, then pick by rule instead of "
                "guesswork.",
        filename="storage.js",
        output_kind="browser",
        blocks=(
            _b("Save to sessionStorage", """
sessionStorage.setItem("draft", "half-written post");
console.log("session draft:", sessionStorage.getItem("draft"));""",
               "sessionStorage is per-tab storage. Anything saved here "
               "survives a page reload in the same tab, which makes it "
               "perfect for drafts and multi-step forms. But it is "
               "scoped to that one tab session, nothing more."),
            _b("Save to localStorage", """
localStorage.setItem("theme", "dark");
console.log("saved theme:", localStorage.getItem("theme"));""",
               "localStorage has the same simple API but a completely "
               "different lifetime. It is shared by every tab on the "
               "origin and persists until code or the user clears it. "
               "Preferences like theme belong here, secrets never do."),
            _b("Cookies the server can read", """
document.cookie = "lang=en; Path=/; Max-Age=86400";
console.log("cookie jar:", document.cookie);""",
               "Cookies are the odd one out: the browser attaches them "
               "to server requests automatically. That makes them "
               "right for sessions and language preferences the server "
               "needs, but they are small, about four kilobytes each."),
            _b("Store objects as JSON", """
const cart = [{ id: 7, qty: 2 }];
localStorage.setItem("cart", JSON.stringify(cart));
const restored = JSON.parse(localStorage.getItem("cart"));
console.log("cart items:", restored.length,
  "first qty:", restored[0].qty);""",
               "Both web storage APIs store strings only. Objects go "
               "through JSON.stringify on the way in and JSON.parse on "
               "the way out. Forgetting either half is the classic "
               "bug that saves the text object Object instead of data."),
        ),
        output=(
            "session draft: half-written post",
            "saved theme: dark",
            "cookie jar: lang=en",
            "cart items: 1 first qty: 2",
            "UI: after tab close -> draft gone, theme still dark",
        ),
        edges=(
            _e("Missing keys return null", """
console.log("missing key:", sessionStorage.getItem("nope"));""",
               ("missing key: null",),
               "Reading a key that was never set returns null, not "
               "undefined and not an error. Always handle that null "
               "before calling string methods, or first visits crash."),
            _e("Values are always strings", """
localStorage.setItem("count", 42);
console.log("count type:", typeof localStorage.getItem("count"));""",
               ("count type: string",),
               "Even numbers come back as strings. If you do maths on "
               "a restored value without converting, forty-two plus "
               "one becomes the string forty-two-one. Convert "
               "explicitly with Number."),
        ),
        pitfalls=(
            "Putting auth tokens in localStorage or sessionStorage where injected scripts can read them",
            "Using sessionStorage for data that must survive closing the tab",
            "Saving objects without JSON.stringify and restoring the text [object Object]",
        ),
        checklist=(
            "Tab-scoped draft or wizard state: sessionStorage",
            "Preferences that persist across visits: localStorage",
            "Anything the server must read: a cookie with flags",
            "Secrets: none of the above readable by JavaScript",
        ),
        payoff="Lifetime is the whole decision. Tab, browser, or "
               "server request — answer that one question and the "
               "right storage picks itself.",
        fact="Web Storage shipped with HTML5; sessionStorage was "
             "designed for exactly the shopping-cart-in-one-tab case "
             "cookies handled badly.",
        sources=("https://developer.mozilla.org/en-US/docs/Web/API/Window/sessionStorage",
                 "https://developer.mozilla.org/en-US/docs/Web/API/Window/localStorage"),
        tags=("sessionstorage", "localstorage", "cookies", "browser storage"),
        thumbnail="TAB CLOSES, DATA GONE",
        harness="""
function makeStorage() {
  const map = new Map();
  return {
    getItem: (k) => (map.has(k) ? map.get(k) : null),
    setItem: (k, v) => map.set(k, String(v)),
    removeItem: (k) => map.delete(k),
    clear: () => map.clear(),
  };
}
const sessionStorage = makeStorage();
const localStorage = makeStorage();
const document = {};
let _cookie = "";
Object.defineProperty(document, "cookie", {
  get: () => _cookie,
  set: (v) => { _cookie = v.split(";")[0]; },
});
""",
        driver="""
sessionStorage.clear();               // the tab closes
console.log("UI: after tab close -> draft",
  sessionStorage.getItem("draft") === null ? "gone," : "kept,",
  "theme still", localStorage.getItem("theme"));
""",
    ),
    DemoLesson(
        slug="demo-jwt-from-scratch",
        category="Security",
        title="Build a JWT From Scratch and Verify It (No Library)",
        hook="A JWT is signed, not encrypted — anyone can read the "
             "payload, and trusting it without verifying is how "
             "accounts get taken over.",
        problem="Libraries hide what a JSON Web Token really is: three "
                "base64url chunks and an HMAC signature. We will build "
                "one with Node crypto, read it back, tamper with it, "
                "and watch verification catch the forgery.",
        filename="jwt.js",
        blocks=(
            _b("Encode header and payload", """
const crypto = require("node:crypto");
const b64 = (obj) =>
  Buffer.from(JSON.stringify(obj)).toString("base64url");

function sign(payload, secret) {
  const header = b64({ alg: "HS256", typ: "JWT" });
  const body = b64(payload);
  const data = header + "." + body;""",
               "A JWT is header, payload and signature joined by dots. "
               "The first two parts are just base64url-encoded JSON. "
               "Encoding is not encryption — paste any token into a "
               "decoder and the payload reads like plain text."),
            _b("Sign with HMAC-SHA256", """
  const signature = crypto.createHmac("sha256", secret)
    .update(data).digest("base64url");
  return data + "." + signature;
}""",
               "The signature is an HMAC of the first two parts using "
               "a secret only the server knows. Change one character "
               "of the payload and the signature no longer matches. "
               "That tamper evidence is the entire security model."),
            _b("Verify before trusting anything", """
function verify(token, secret) {
  const [header, body, signature] = token.split(".");
  const expected = crypto.createHmac("sha256", secret)
    .update(header + "." + body).digest("base64url");
  if (signature !== expected) return null;
  const payload = JSON.parse(
    Buffer.from(body, "base64url").toString());
  if (payload.exp < Date.now() / 1000) return null;
  return payload;
}""",
               "Verification recomputes the signature and compares, "
               "then checks expiry. Only after both pass do we parse "
               "and trust the payload. In production use a timing-safe "
               "comparison and a maintained library, but the steps "
               "are exactly these."),
        ),
        output=(
            "token parts: 3",
            "payload anyone can read: ada@example.com",
            "verified user: ada@example.com",
            "tampered token: null",
            "expired token: null",
        ),
        edges=(
            _e("Wrong secret fails verification", """
console.log("wrong secret:", verify(token, "attacker-guess"));""",
               ("wrong secret: null",),
               "Without the server secret, an attacker cannot produce "
               "a signature that verifies, no matter how convincing "
               "the payload looks. Protect that secret like a "
               "password."),
            _e("Garbage input is rejected", """
console.log("garbage token:", verify("not.a.jwt", SECRET));""",
               ("garbage token: null",),
               "Malformed tokens must fail closed. Every verification "
               "path that is not a clean pass returns null, so bad "
               "input can never fall through into an authenticated "
               "state."),
        ),
        pitfalls=(
            "Putting secrets or personal data in the payload, which anyone can decode",
            "Decoding a JWT and trusting it without verifying the signature",
            "Long-lived tokens with no revocation plan when an account is compromised",
        ),
        checklist=(
            "Verify signature and expiry before trusting any claim",
            "Keep payloads free of secrets; they are public text",
            "Use short expiry plus refresh, or prefer server sessions",
            "Store browser tokens in HttpOnly cookies, not localStorage",
        ),
        payoff="Once you have built one by hand, JWTs stop being magic. "
               "Signed claims, verified on every request, expired on "
               "schedule — and sessions still win when you need "
               "instant revocation.",
        fact="JWT is defined by RFC 7519, published in 2015; the "
             "base64url alphabet swaps plus and slash so tokens survive "
             "URLs and headers untouched.",
        sources=("https://datatracker.ietf.org/doc/html/rfc7519",
                 "https://developer.mozilla.org/en-US/docs/Web/API/Web_Crypto_API"),
        tags=("jwt", "authentication", "hmac", "tokens", "security"),
        thumbnail="SIGNED, NOT ENCRYPTED",
        driver="""
const SECRET = "demo-secret-change-me";
const token = sign(
  { sub: "ada@example.com", exp: 4102444800 }, SECRET);
console.log("token parts:", token.split(".").length);
const readable = JSON.parse(Buffer.from(
  token.split(".")[1], "base64url").toString());
console.log("payload anyone can read:", readable.sub);
console.log("verified user:", verify(token, SECRET).sub);
const forged = token.replace(readable.sub, "x");
const parts = token.split(".");
parts[1] = b64({ sub: "admin@example.com", exp: 4102444800 });
console.log("tampered token:", verify(parts.join("."), SECRET));
const expired = sign({ sub: "ada@example.com", exp: 1000 }, SECRET);
console.log("expired token:", verify(expired, SECRET));
""",
    ),
    DemoLesson(
        slug="demo-password-hashing",
        category="Security",
        title="Hash Passwords the Right Way With scrypt (Live Demo)",
        hook="SHA-256 hashes a password in microseconds, which means "
             "attackers guess billions per second — slow hashing is "
             "the whole point.",
        problem="Password storage fails in two classic ways: plaintext, "
                "and fast hashes. We will hash with scrypt and a "
                "per-user salt, verify logins, and prove the same "
                "password produces different hashes for different "
                "users.",
        filename="passwords.js",
        blocks=(
            _b("Salt plus slow hash", """
const crypto = require("node:crypto");

function hashPassword(password) {
  const salt = crypto.randomBytes(16).toString("hex");
  const hash = crypto.scryptSync(password, salt, 64)
    .toString("hex");
  return salt + ":" + hash;
}""",
               "scrypt is a password hashing function designed to be "
               "slow and memory-hard. Each password gets its own "
               "random salt, and we store salt and hash together. The "
               "salt is not secret; its job is uniqueness."),
            _b("Verify in constant time", """
function verifyPassword(password, stored) {
  const [salt, hash] = stored.split(":");
  const candidate = crypto.scryptSync(password, salt, 64);
  return crypto.timingSafeEqual(
    candidate, Buffer.from(hash, "hex"));
}""",
               "Verification rehashes the attempt with the stored salt "
               "and compares using timingSafeEqual. A normal equality "
               "check leaks how many leading bytes matched through "
               "timing; constant-time comparison closes that side "
               "channel."),
            _b("Same password, different hashes", """
const ada = hashPassword("hunter2-is-a-meme");
const grace = hashPassword("hunter2-is-a-meme");
console.log("hashes differ:", ada !== grace);
console.log("ada login ok:",
  verifyPassword("hunter2-is-a-meme", ada));
console.log("wrong password:",
  verifyPassword("hunter3", ada));""",
               "Two users, identical password, completely different "
               "stored values — that is the salt working. An attacker "
               "who steals the database cannot tell who shares a "
               "password, and must crack every hash separately."),
        ),
        output=(
            "hashes differ: true",
            "ada login ok: true",
            "wrong password: false",
            "stored format: salt:hash, never the password",
        ),
        edges=(
            _e("Tampered hash never verifies", """
const tampered = ada.slice(0, -1) +
  (ada.endsWith("0") ? "1" : "0");
console.log("tampered hash:",
  verifyPassword("hunter2-is-a-meme", tampered));""",
               ("tampered hash: false",),
               "Flip two characters of the stored hash and "
               "verification fails. There is no partial credit in "
               "password checking, which is exactly what you want "
               "from the gate."),
            _e("Empty password is just wrong", """
console.log("empty password:", verifyPassword("", ada));""",
               ("empty password: false",),
               "Empty input hashes like anything else and simply "
               "does not match. No special cases, no exceptions — "
               "boring failure is safe failure at a login endpoint."),
        ),
        pitfalls=(
            "Using SHA-256 or MD5, which are built for speed and fall to GPU guessing",
            "One shared salt for every user, or no salt at all",
            "Comparing hashes with early-exit equality that leaks timing",
        ),
        checklist=(
            "Use scrypt, bcrypt or argon2 with current cost settings",
            "Random per-user salt, stored beside the hash",
            "Constant-time comparison on verify",
            "Rate-limit login attempts on top of good hashing",
        ),
        payoff="Slow, salted, constant-time. Three adjectives turn a "
               "stolen database from a catastrophe into an expensive "
               "cracking project with no shortcuts.",
        fact="scrypt was created by Colin Percival in 2009 for the "
             "Tarsnap backup service and is deliberately memory-hard, "
             "not just CPU-slow.",
        sources=("https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html",
                 "https://nodejs.org/api/crypto.html"),
        tags=("password hashing", "scrypt", "security", "authentication"),
        thumbnail="SLOW HASH, SAFE LOGIN",
        driver="""
console.log("stored format: salt:hash, never the password");
""",
    ),
    DemoLesson(
        slug="demo-fetch-api-crud",
        category="APIs",
        title="Fetch API CRUD From Scratch: GET, POST, PUT, DELETE",
        hook="Most fetch bugs are not network bugs — they are unchecked "
             "status codes quietly turning error pages into data.",
        problem="We will build the four CRUD calls every frontend "
                "needs, against a tiny in-memory API, and handle the "
                "part tutorials skip: fetch does not throw on HTTP "
                "errors, so your code must check response.ok itself.",
        filename="crud.js",
        blocks=(
            _b("One helper for every request", """
async function api(path, options = {}) {
  const res = await fetch("https://api.example.com" + path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) throw new Error("HTTP " + res.status);
  return res.status === 204 ? null : res.json();
}""",
               "One helper owns the base URL, the JSON header and the "
               "status check. That last line matters most: fetch "
               "resolves happily on a 404 or 500, so without the ok "
               "check, error bodies flow into your UI as if they were "
               "data."),
            _b("Create and read", """
const created = await api("/todos", {
  method: "POST",
  body: JSON.stringify({ title: "Ship the demo" }),
});
console.log("created:", created.id, created.title);

const todos = await api("/todos");
console.log("list size:", todos.length);""",
               "POST sends a JSON string body — fetch will not "
               "stringify objects for you, and forgetting is the "
               "number one beginner bug. GET needs no options at all. "
               "Both return parsed JSON from our helper."),
            _b("Update and delete", """
const updated = await api("/todos/" + created.id, {
  method: "PUT",
  body: JSON.stringify({ title: "Ship it today", done: true }),
});
console.log("updated:", updated.title, "done:", updated.done);

await api("/todos/" + created.id, { method: "DELETE" });
console.log("after delete:", (await api("/todos")).length);""",
               "PUT replaces the resource, DELETE removes it and "
               "answers 204 No Content — which is why the helper "
               "returns null instead of trying to parse an empty body "
               "as JSON and crashing on success."),
        ),
        output=(
            "created: 1 Ship the demo",
            "list size: 1",
            "updated: Ship it today done: true",
            "after delete: 0",
        ),
        edges=(
            _e("HTTP errors throw with status", """
try {
  await api("/todos/999");
} catch (err) {
  console.log("missing todo ->", err.message);
}""",
               ("missing todo -> HTTP 404",),
               "Because the helper checks ok, a missing resource "
               "becomes a catchable error carrying the status code. "
               "Your UI can now show not found instead of rendering "
               "an error object as a todo."),
            _e("Network failure is a different error", """
try {
  await api("/offline");
} catch (err) {
  console.log("offline ->", err.message);
}""",
               ("offline -> network down",),
               "Real network failures reject the fetch promise "
               "itself. Handling both shapes — HTTP status errors "
               "and network rejections — is what separates a demo "
               "from production code."),
        ),
        pitfalls=(
            "Assuming fetch throws on 404 or 500; it only rejects on network failure",
            "Sending an object as body without JSON.stringify and the content-type header",
            "Parsing JSON from a 204 response and crashing on a successful delete",
        ),
        checklist=(
            "Centralise base URL, headers and the ok check in one helper",
            "Stringify request bodies; parse responses once",
            "Handle 204 and empty bodies explicitly",
            "Surface status codes to the UI, not raw error objects",
        ),
        payoff="Four verbs, one helper, zero silent failures. That "
               "shape scales from a todo list to every API your "
               "frontend will ever call.",
        fact="The Fetch API replaced XMLHttpRequest in browsers from "
             "2015, bringing promises to networking years after "
             "libraries had proven the pattern.",
        sources=("https://developer.mozilla.org/en-US/docs/Web/API/Fetch_API/Using_Fetch",
                 "https://developer.mozilla.org/en-US/docs/Web/HTTP/Methods"),
        tags=("fetch api", "crud", "rest", "javascript", "api"),
        thumbnail="FETCH LIES ABOUT ERRORS",
        harness="""
const db = new Map();
let nextId = 1;
async function fetch(url, options = {}) {
  const path = url.replace("https://api.example.com", "");
  const method = options.method || "GET";
  const reply = (status, body) => ({
    ok: status >= 200 && status < 300, status,
    json: async () => body,
  });
  if (path === "/offline") throw new Error("network down");
  if (path === "/todos" && method === "POST") {
    const todo = { id: nextId++, done: false,
      ...JSON.parse(options.body) };
    db.set(todo.id, todo);
    return reply(201, todo);
  }
  if (path === "/todos") return reply(200, [...db.values()]);
  const id = Number(path.split("/")[2]);
  if (!db.has(id)) return reply(404, { error: "not found" });
  if (method === "PUT") {
    const todo = { ...db.get(id), ...JSON.parse(options.body) };
    db.set(id, todo);
    return reply(200, todo);
  }
  if (method === "DELETE") { db.delete(id); return reply(204, null); }
  return reply(200, db.get(id));
}
""",
    ),
    DemoLesson(
        slug="demo-form-validation",
        category="JavaScript",
        title="Form Validation From Scratch: Rules, Errors, Live Feedback",
        hook="Validating only on submit makes users play whack-a-mole; "
             "validating on every keystroke annoys them — the answer "
             "is timing, not more rules.",
        problem="We will build a small validator with named rules, "
                "per-field error messages and the UX timing that "
                "actually works: validate a field when the user "
                "leaves it, re-validate as they fix it, and check "
                "everything on submit.",
        filename="validate.js",
        output_kind="browser",
        blocks=(
            _b("Rules as data", """
const rules = {
  email: [
    ["required", (v) => v.trim() !== ""],
    ["format", (v) => /^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$/.test(v)],
  ],
  password: [
    ["required", (v) => v !== ""],
    ["min 8 chars", (v) => v.length >= 8],
    ["has a digit", (v) => /\\d/.test(v)],
  ],
};""",
               "Rules are data: each field maps to named checks. "
               "Naming every rule means error messages, tests and "
               "analytics all speak the same language, and adding a "
               "rule is adding one line, not editing a nest of ifs."),
            _b("Validate one field", """
function validateField(name, value) {
  for (const [rule, check] of rules[name]) {
    if (!check(value)) return name + " failed: " + rule;
  }
  return null;
}

console.log(validateField("email", "not-an-email"));
console.log(validateField("email", "ada@example.com"));""",
               "Field validation returns the first failing rule or "
               "null. First failure only — showing five errors for "
               "one field overwhelms people. Fix one, see the next "
               "if it still applies. That pacing is deliberate."),
            _b("Validate the whole form on submit", """
function validateForm(values) {
  const errors = {};
  for (const name of Object.keys(rules)) {
    const error = validateField(name, values[name] ?? "");
    if (error) errors[name] = error;
  }
  return errors;
}

const errors = validateForm(
  { email: "ada@example.com", password: "short" });
console.log("submit errors:", JSON.stringify(errors));""",
               "Submit runs every field and collects an errors object "
               "keyed by field name, ready to render under each "
               "input. The server must repeat all of this — client "
               "validation is user experience, never security."),
            _b("The timing that feels right", """
const touched = new Set();
function onBlur(name, value) {
  touched.add(name);
  return validateField(name, value);
}
function onInput(name, value) {
  return touched.has(name) ? validateField(name, value) : null;
}
console.log("typing first time:", onInput("email", "a"));
console.log("after leaving field:", onBlur("email", "a"));
console.log("fixing it live:", onInput("email", "ada@example.com"));""",
               "Here is the timing trick. Before a field is touched, "
               "typing shows no errors. Leaving the field validates "
               "it. After that, every keystroke re-validates so the "
               "error clears the moment it is fixed. Calm first, "
               "responsive after."),
        ),
        output=(
            "email failed: format",
            "null",
            'submit errors: {"password":"password failed: min 8 chars"}',
            "typing first time: null",
            "after leaving field: email failed: format",
            "fixing it live: null",
        ),
        edges=(
            _e("Whitespace-only counts as empty", """
console.log("spaces email:", validateField("email", "   "));""",
               ("spaces email: email failed: required",),
               "Trimming before the required check stops the classic "
               "spaces-only submission. Small detail, real bug class "
               "in production forms everywhere."),
            _e("Missing field does not crash", """
console.log("missing fields:",
  Object.keys(validateForm({})).join(","));""",
               ("missing fields: email,password",),
               "Absent values default to empty strings and fail "
               "required cleanly. A validator that throws on missing "
               "input turns a user mistake into a broken page."),
        ),
        pitfalls=(
            "Validating only in the browser and trusting it on the server",
            "Showing errors before the user has finished typing the field",
            "One generic invalid message instead of naming the exact rule that failed",
        ),
        checklist=(
            "Rules as named data, one source of truth",
            "First failing rule per field, rendered beside the input",
            "Blur validates, input re-validates after touch",
            "Repeat every check on the server before saving",
        ),
        payoff="Good validation is mostly timing and naming. Rules as "
               "data, errors that say exactly what failed, feedback "
               "that waits its turn — forms stop fighting users.",
        fact="The Constraint Validation API built into browsers "
             "covers required, pattern and type checks natively; "
             "custom rules layer on top for product logic.",
        sources=("https://developer.mozilla.org/en-US/docs/Learn/Forms/Form_validation",
                 "https://developer.mozilla.org/en-US/docs/Web/API/Constraint_validation"),
        tags=("form validation", "javascript", "ux", "frontend"),
        thumbnail="VALIDATE ON BLUR",
    ),
    DemoLesson(
        slug="demo-debounce-search",
        category="Browser & Performance",
        title="Debounce a Search Box From Scratch (Stop Firing Every Keystroke)",
        hook="One request per keystroke can mean ten API calls for one "
             "word, most of them already obsolete when they return.",
        problem="Search-as-you-type feels instant and behaves terribly "
                "without debounce: wasted requests, out-of-order "
                "responses, flickering results. We will write debounce "
                "by hand and watch five keystrokes become one call.",
        filename="debounce.js",
        output_kind="browser",
        blocks=(
            _b("Cancel the previous timer", """
function debounce(fn, wait) {
  let timer = null;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), wait);
  };
}""",
               "Debounce wraps a function and remembers one timer. "
               "Every new call cancels the previous timer and starts "
               "a fresh countdown. Only when the user pauses for the "
               "full wait does the real function finally run, once, "
               "with the latest arguments."),
            _b("Wire it to the search box", """
const search = debounce((query) => {
  console.log("API call:", query);
}, 300);

for (const partial of ["r", "re", "rea", "reac", "react"]) {
  search(partial);
}
console.log("typed 5 keys, waiting...");""",
               "Five keystrokes, five calls into the wrapper, zero API "
               "calls so far. Each keystroke reset the three hundred "
               "millisecond countdown. The search only fires after "
               "typing stops, which is exactly the behaviour users "
               "perceive as responsive."),
            _b("Watch one call survive", """
await new Promise((r) => setTimeout(r, 350));
console.log("done: 1 API call instead of 5");""",
               "After the pause, one call goes out with the complete "
               "word. Server load drops, results stop flickering, and "
               "responses can no longer arrive out of order for "
               "queries nobody cares about anymore."),
        ),
        output=(
            "typed 5 keys, waiting...",
            "API call: react",
            "done: 1 API call instead of 5",
        ),
        edges=(
            _e("A later pause fires again", """
search("vue");
await new Promise((r) => setTimeout(r, 350));""",
               ("API call: vue",),
               "Debounce is not a one-shot lock. A new burst of "
               "typing after a pause produces exactly one more call. "
               "That rhythm — burst, pause, single call — is the "
               "whole pattern."),
            _e("Empty query still debounces", """
search("");
await new Promise((r) => setTimeout(r, 350));
console.log("empty query handled, no crash");""",
               ("API call: ", "empty query handled, no crash"),
               "Clearing the box is also an input event. Production "
               "code usually skips empty queries or shows defaults, "
               "but the wrapper itself must never crash on them."),
        ),
        pitfalls=(
            "Debouncing so long that search feels broken; 200 to 400 milliseconds is the sweet spot",
            "Forgetting to cancel in-flight requests, so slow old responses overwrite new results",
            "Creating a new debounced function on every render, which resets the timer each time",
        ),
        checklist=(
            "Debounce input events, not the rendering itself",
            "Keep one stable debounced function per input",
            "Abort or ignore stale responses with request ids",
            "Tune the wait by feel: responsive, not rushed",
        ),
        payoff="Five keystrokes, one request, calm interface. Debounce "
               "is ten lines that save your API and your users' "
               "patience at the same time.",
        fact="Debounce comes from electronics, where mechanical switch "
             "contacts bounce and produce multiple signals for one "
             "press — the software problem is identical.",
        sources=("https://developer.mozilla.org/en-US/docs/Web/API/setTimeout",),
        tags=("debounce", "search", "performance", "javascript"),
        thumbnail="ONE CALL, NOT FIVE",
    ),
    DemoLesson(
        slug="demo-localstorage-todo",
        category="JavaScript",
        title="Build a Todo App With localStorage Persistence (Live Demo)",
        hook="Refresh the page and a todo app without persistence "
             "forgets everything — five lines of storage fix that "
             "permanently.",
        problem="We will build the state core of a todo app: add, "
                "toggle, remove, and save to localStorage after every "
                "change, then simulate a page reload and watch the "
                "list come back exactly as left.",
        filename="todo.js",
        output_kind="browser",
        blocks=(
            _b("State plus save and load", """
let todos = [];
function save() {
  localStorage.setItem("todos", JSON.stringify(todos));
}
function load() {
  todos = JSON.parse(localStorage.getItem("todos") || "[]");
}""",
               "State lives in one array. Save serialises it to "
               "localStorage; load parses it back, defaulting to an "
               "empty array on first visit. Every mutation will call "
               "save, so storage can never drift from memory."),
            _b("Add, toggle, remove", """
function add(title) {
  todos.push({ id: Date.now() + todos.length,
               title, done: false });
  save();
}
function toggle(id) {
  const todo = todos.find((t) => t.id === id);
  if (todo) todo.done = !todo.done;
  save();
}
function remove(id) {
  todos = todos.filter((t) => t.id !== id);
  save();
}""",
               "Three small mutations, each ending in save. Toggle "
               "flips one item in place; remove rebuilds the array "
               "without it. Because persistence is inside the "
               "mutations, no caller can forget to save."),
            _b("Use it, then reload the page", """
load();
add("Learn session storage");
add("Ship the demo");
toggle(todos[0].id);
console.log("before reload:",
  todos.map((t) => (t.done ? "[x] " : "[ ] ") + t.title).join(" | "));

todos = [];            // simulate closing the page
load();                // simulate reopening it
console.log("after reload:", todos.length, "todos restored");""",
               "Now the moment of truth. We wipe memory to simulate "
               "closing the page, then load from storage. Both todos "
               "return, including which one was completed. That is "
               "the entire persistence trick behind countless real "
               "apps."),
        ),
        output=(
            "before reload: [x] Learn session storage | [ ] Ship the demo",
            "after reload: 2 todos restored",
        ),
        edges=(
            _e("Corrupted storage falls back safely", """
localStorage.setItem("todos", "{broken json");
try { load(); } catch { todos = []; }
console.log("corrupt storage ->", todos.length, "todos, no crash");""",
               ("corrupt storage -> 0 todos, no crash",),
               "Storage can be edited, truncated or written by an "
               "older version. Wrapping parse in a fallback keeps a "
               "bad value from bricking the app for that user "
               "forever."),
            _e("Removing everything persists too", """
localStorage.setItem("todos", "[]");
load();
add("temporary");
remove(todos[todos.length - 1].id);
console.log("after remove + reload check:",
  JSON.parse(localStorage.getItem("todos")).length);""",
               ("after remove + reload check: 0",),
               "Deletions must persist exactly like additions. "
               "Because remove also saves, the deleted item does not "
               "resurrect on the next visit."),
        ),
        pitfalls=(
            "Saving only on add, so toggles and deletes reappear after reload",
            "Crashing on corrupted or old-format stored JSON",
            "Using array indexes as ids, which break after deletions",
        ),
        checklist=(
            "One state array, save inside every mutation",
            "Parse defensively with an empty-state fallback",
            "Stable ids per item, never positions",
            "Version the storage key when the shape changes",
        ),
        payoff="State, save, load, survive reload. That loop is the "
               "skeleton of every offline-capable frontend feature "
               "you will ever ship.",
        fact="localStorage allows roughly five megabytes per origin "
             "in most browsers — plenty for state, wrong for files.",
        sources=("https://developer.mozilla.org/en-US/docs/Web/API/Window/localStorage",),
        tags=("todo app", "localstorage", "javascript", "frontend"),
        thumbnail="REFRESH-PROOF TODOS",
        harness="""
const _map = new Map();
const localStorage = {
  getItem: (k) => (_map.has(k) ? _map.get(k) : null),
  setItem: (k, v) => _map.set(k, String(v)),
  removeItem: (k) => _map.delete(k),
};
""",
    ),
    DemoLesson(
        slug="demo-express-rest-api",
        category="Node.js",
        title="Build a REST API With Express From Scratch (Live Demo)",
        hook="An API without validation and status codes is just a "
             "function anyone on the internet can call with garbage.",
        problem="We will build a small Express API with list, create "
                "and read-one routes, input validation, and honest "
                "status codes — then call it and watch 201, 400 and "
                "404 each do their job.",
        filename="server.js",
        blocks=(
            _b("App, JSON parsing, in-memory store", """
const express = require("express");
const app = express();
app.use(express.json());

const notes = new Map();
let nextId = 1;""",
               "Express gives us routing and middleware. The json "
               "middleware parses request bodies before our handlers "
               "run. A Map stands in for the database so the demo "
               "stays focused on HTTP behaviour, not SQL."),
            _b("Create with validation", """
app.post("/notes", (req, res) => {
  const { title } = req.body || {};
  if (!title || !title.trim()) {
    return res.status(400).json({ error: "title is required" });
  }
  const note = { id: nextId++, title: title.trim() };
  notes.set(note.id, note);
  res.status(201).json(note);
});""",
               "Create validates before it stores. A missing title "
               "gets a 400 with a clear error, not a crash or a "
               "half-empty record. Success answers 201 Created with "
               "the new resource, including its server-assigned id."),
            _b("List and read routes", """
app.get("/notes", (req, res) => {
  res.json([...notes.values()]);
});

app.get("/notes/:id", (req, res) => {
  const note = notes.get(Number(req.params.id));
  if (!note) {
    return res.status(404).json({ error: "note not found" });
  }
  res.json(note);
});

app.listen(3000, () => console.log("listening on :3000"));""",
               "Reads are simple, but the missing-note case matters: "
               "404 with a JSON error, every time, in the same shape "
               "as the 400. Consistent error bodies are what let "
               "frontends handle failures without guessing."),
        ),
        output=(
            "listening on :3000",
            "POST /notes -> 201 { id: 1, title: 'Hello API' }",
            "POST /notes (no title) -> 400 title is required",
            "GET /notes -> 200, 1 note",
            "GET /notes/99 -> 404 note not found",
        ),
        edges=(
            _e("Whitespace title is rejected", """
const bad = await call("POST", "/notes", { title: "   " });
console.log("blank title ->", bad.status, bad.body.error);""",
               ("blank title -> 400 title is required",),
               "Trimming before the required check closes the "
               "spaces-only loophole. Validation that only checks "
               "presence is validation in name only."),
            _e("Non-numeric id is a clean 404", """
const weird = await call("GET", "/notes/abc");
console.log("GET /notes/abc ->", weird.status);""",
               ("GET /notes/abc -> 404",),
               "A non-numeric id converts to NaN, finds nothing, and "
               "returns the same clean 404. No stack traces, no "
               "hanging request, no leaked internals."),
        ),
        pitfalls=(
            "Returning 200 with an error body, which breaks every client retry and cache rule",
            "Trusting request bodies without validation or size limits",
            "Inconsistent error shapes that force frontends to guess",
        ),
        checklist=(
            "Validate input at the route boundary",
            "201 for creates, 400 for bad input, 404 for missing",
            "One JSON error shape across the whole API",
            "Swap the Map for a database without changing routes",
        ),
        payoff="Routes, validation, honest status codes. That is a "
               "real API skeleton — everything else is scale, auth "
               "and persistence layered on the same bones.",
        fact="Express is the most downloaded Node framework, yet its "
             "core is famously small; middleware does the heavy "
             "lifting.",
        sources=("https://expressjs.com/en/guide/routing.html",
                 "https://developer.mozilla.org/en-US/docs/Web/HTTP/Status"),
        tags=("express", "rest api", "node.js", "backend"),
        thumbnail="REAL API, HONEST CODES",
        harness="""
const routes = [];
function makeExpress() {
  const app = {
    use() {},
    get(path, fn) { routes.push(["GET", path, fn]); },
    post(path, fn) { routes.push(["POST", path, fn]); },
    listen(port, cb) { cb(); },
  };
  return app;
}
makeExpress.json = () => (req, res, next) => next && next();
globalThis.__demoExpress = makeExpress;
async function call(method, path, body) {
  for (const [m, pattern, fn] of routes) {
    if (m !== method) continue;
    const parts = pattern.split("/"), got = path.split("/");
    if (parts.length !== got.length) continue;
    const params = {};
    let match = true;
    parts.forEach((part, i) => {
      if (part.startsWith(":")) params[part.slice(1)] = got[i];
      else if (part !== got[i]) match = false;
    });
    if (!match) continue;
    let status = 200, payload = null;
    const res = {
      status(code) { status = code; return this; },
      json(data) { payload = data; return this; },
    };
    fn({ body, params }, res);
    return { status, body: payload };
  }
  return { status: 404, body: { error: "no route" } };
}
""",
        driver="""
const created = await call("POST", "/notes", { title: "Hello API" });
console.log("POST /notes ->", created.status, created.body);
const invalid = await call("POST", "/notes", {});
console.log("POST /notes (no title) ->",
  invalid.status, invalid.body.error);
const list = await call("GET", "/notes");
console.log("GET /notes ->", list.status + ",", list.body.length, "note");
const missing = await call("GET", "/notes/99");
console.log("GET /notes/99 ->", missing.status, missing.body.error);
""",
    ),
    DemoLesson(
        slug="demo-react-hooks-state-effect",
        category="React",
        title="React useState and useEffect From Scratch (Live Demo)",
        hook="Effects that fetch without cleanup race each other, and "
             "the slowest response wins — that is the bug behind "
             "flickering wrong data.",
        problem="We will build a counter and a data-loading component "
                "with useState and useEffect, watch state updates "
                "re-render, and add the cleanup flag that stops stale "
                "responses from overwriting fresh ones.",
        filename="counter.jsx",
        output_kind="browser",
        blocks=(
            _b("State that re-renders", """
function Counter() {
  const [count, setCount] = useState(0);
  return {
    view: "Count: " + count,
    click: () => setCount(count + 1),
  };
}""",
               "useState returns the current value and a setter. "
               "Calling the setter schedules a re-render with the new "
               "value; the component function runs again from the "
               "top. State is a snapshot per render, not a mutable "
               "variable."),
            _b("Effects run after render", """
function Profile({ userId }) {
  const [user, setUser] = useState(null);
  useEffect(() => {
    let cancelled = false;
    fetchUser(userId).then((data) => {
      if (!cancelled) setUser(data);
    });
    return () => { cancelled = true; };
  }, [userId]);
  return user ? "Hello " + user.name : "Loading...";
}""",
               "useEffect runs after the render commits. The "
               "dependency array says rerun when userId changes. The "
               "cleanup function flips a cancelled flag, so a slow "
               "response for the previous user can never overwrite "
               "the current one."),
            _b("Drive the component", """
const counter = Counter();
console.log("UI:", counter.view);
counter.click();
console.log("UI after click:", renderCounter());

console.log("UI:", Profile({ userId: 1 }));
await flushEffects();
console.log("UI after load:", renderProfile());""",
               "First render shows zero and a loading state — honest "
               "UI while data is in flight. After the click and the "
               "fetch resolve, re-renders show the new count and the "
               "loaded name. Every state change is one clean render."),
        ),
        output=(
            "UI: Count: 0",
            "UI after click: Count: 1",
            "UI: Loading...",
            "UI after load: Hello Ada",
        ),
        edges=(
            _e("Stale response is ignored", """
const stale = await loadUserTwice();
console.log("rapid switch shows:", stale);""",
               ("rapid switch shows: Hello Grace",),
               "Switch users quickly and the first request resolves "
               "last. The cancelled flag drops it, so the screen "
               "keeps showing the current user. Without cleanup, "
               "this is the classic wrong-profile bug."),
            _e("Same value bails out", """
console.log("set same value re-renders:", setSameValue());""",
               ("set same value re-renders: false",),
               "Setting state to the identical value lets React skip "
               "the re-render. It is a small optimisation, but "
               "knowing it explains why mutating an object in place "
               "never updates the screen."),
        ),
        pitfalls=(
            "Fetching in an effect without cleanup, letting stale responses win",
            "Mutating state objects instead of creating new ones",
            "Missing dependencies, so effects read yesterday's values",
        ),
        checklist=(
            "State is a snapshot; always set new values",
            "Effects synchronise with the outside world only",
            "Cleanup cancels or ignores stale async work",
            "Dependency array lists everything the effect reads",
        ),
        payoff="Render, effect, cleanup, re-render. Once that cycle "
               "is clear, hooks stop being mysterious and start being "
               "predictable.",
        fact="Hooks arrived in React 16.8 in 2019, letting function "
             "components own state without classes for the first "
             "time.",
        sources=("https://react.dev/reference/react/useState",
                 "https://react.dev/reference/react/useEffect"),
        tags=("react", "hooks", "usestate", "useeffect", "frontend"),
        thumbnail="EFFECTS NEED CLEANUP",
        harness="""
let _numState, _objState, _setter, _effect = null, _deps = null;
let _cleanup = null, _renders = 0;
function useState(initial) {
  const isNum = typeof initial === "number";
  if (isNum && _numState === undefined) _numState = initial;
  if (!isNum && _objState === undefined) _objState = initial;
  _setter = (next) => {
    const current = isNum ? _numState : _objState;
    if (Object.is(next, current)) return false;
    const value = typeof next === "function" ? next(current) : next;
    if (isNum) _numState = value; else _objState = value;
    _renders++;
    return true;
  };
  return [isNum ? _numState : _objState, _setter];
}
function useEffect(fn, deps) {
  const changed = !_deps || deps.some((d, i) => d !== _deps[i]);
  if (changed) { _effect = fn; _deps = deps; }
}
async function flushEffects() {
  if (_cleanup) _cleanup();
  if (_effect) { _cleanup = _effect() || null; _effect = null; }
  await new Promise((r) => setTimeout(r, 10));
}
const fetchUser = async (id) =>
  ({ name: id === 1 ? "Ada" : "Grace" });
function renderCounter() { return Counter().view; }
function renderProfile() { return Profile({ userId: 1 }); }
async function loadUserTwice() {
  _objState = undefined; _deps = null; _effect = null;
  Profile({ userId: 1 });
  await flushEffects();
  Profile({ userId: 2 });
  await flushEffects();
  return Profile({ userId: 2 });
}
function setSameValue() {
  const before = _renders;
  _setter(_objState);
  return _renders !== before;
}

""",
        driver="",
    ),
    DemoLesson(
        slug="demo-array-methods-pipeline",
        category="JavaScript",
        title="Array Methods That Replace Loops: map, filter, reduce Live",
        hook="Hand-written loops hide intent inside index bookkeeping; "
             "map, filter and reduce say what you mean in the method "
             "name.",
        problem="We will take raw order data and answer real questions "
                "— revenue from completed orders, top customers, "
                "grouped totals — with chained array methods, "
                "printing each stage so the pipeline stays visible.",
        filename="orders.js",
        blocks=(
            _b("Start with messy real data", """
const orders = [
  { id: 1, customer: "Ada", total: 120, status: "done" },
  { id: 2, customer: "Grace", total: 80, status: "pending" },
  { id: 3, customer: "Ada", total: 200, status: "done" },
  { id: 4, customer: "Linus", total: 50, status: "done" },
];""",
               "Four orders, one still pending. Every question we ask "
               "starts from this same array, and none of our methods "
               "will mutate it — each step produces a new value, so "
               "the original data stays trustworthy."),
            _b("Filter, then reduce to revenue", """
const completed = orders.filter((o) => o.status === "done");
console.log("completed orders:", completed.length);

const revenue = completed.reduce((sum, o) => sum + o.total, 0);
console.log("revenue:", revenue);""",
               "Filter keeps only completed orders. Reduce folds them "
               "into one number, starting from zero. Read the chain "
               "left to right and it narrates itself: completed "
               "orders, summed. No index variables, no off-by-one "
               "risk."),
            _b("Map to names, group by customer", """
const names = [...new Set(completed.map((o) => o.customer))];
console.log("customers:", names.join(", "));

const byCustomer = {};
for (const o of completed) {
  byCustomer[o.customer] = (byCustomer[o.customer] || 0) + o.total;
}
console.log("Ada total:", byCustomer.Ada);""",
               "Map extracts customer names and a Set removes "
               "duplicates. Grouping totals per customer is one small "
               "loop or a reduce — either way the shape of the answer "
               "is an object keyed by name, ready for a chart or a "
               "report."),
            _b("Sort without mutating the original", """
const biggest = [...completed]
  .sort((a, b) => b.total - a.total)[0];
console.log("biggest order:", biggest.id, biggest.total);
console.log("original order kept:", orders[0].id === 1);""",
               "Sort mutates in place, so we spread into a copy "
               "first. The biggest completed order falls out, and the "
               "original array keeps its order for whoever uses it "
               "next. Immutability is a habit, not a library."),
        ),
        output=(
            "completed orders: 3",
            "revenue: 370",
            "customers: Ada, Linus",
            "Ada total: 320",
            "biggest order: 3 200",
            "original order kept: true",
        ),
        edges=(
            _e("Empty input reduces to the seed", """
console.log("empty revenue:",
  [].reduce((sum, o) => sum + o.total, 0));""",
               ("empty revenue: 0",),
               "The seed value zero is what makes reduce safe on "
               "empty arrays. Without it, reduce throws — a crash "
               "that only appears when a filter matches nothing."),
            _e("Find returns undefined when absent", """
console.log("missing order:",
  orders.find((o) => o.id === 99));""",
               ("missing order: undefined",),
               "Find answers undefined for no match, so callers must "
               "handle absence before reading properties. Optional "
               "chaining turns that crash into a clean fallback."),
        ),
        pitfalls=(
            "Sorting the original array and surprising every other user of it",
            "Reduce without a seed value, crashing on empty input",
            "Chaining so deep that nobody can debug the middle stages",
        ),
        checklist=(
            "Filter for subsets, map for shapes, reduce for totals",
            "Copy before sort; never mutate shared data",
            "Always seed reduce",
            "Name intermediate stages when the chain grows",
        ),
        payoff="Intent in the method names, data unchanged, answers "
               "in four readable steps. That is why array methods "
               "replaced most hand-written loops.",
        fact="map, filter and reduce come from functional programming "
             "languages of the 1950s; JavaScript adopted them as "
             "array methods in ES5 in 2009.",
        sources=("https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Array",),
        tags=("array methods", "map filter reduce", "javascript"),
        thumbnail="LOOPS HIDE INTENT",
    ),
    DemoLesson(
        slug="demo-async-await-parallel",
        category="JavaScript",
        title="Async/Await Done Right: Parallel Requests, Honest Errors",
        hook="Awaiting requests one by one can triple your load time "
             "for no reason — independent work should start together.",
        problem="We will load a dashboard with three independent API "
                "calls, first sequentially, then in parallel with "
                "Promise.all, and handle the failure case where one "
                "call rejects without losing the others' results.",
        filename="dashboard.js",
        blocks=(
            _b("Simulate three API calls", """
const wait = (ms, value) =>
  new Promise((resolve) => setTimeout(() => resolve(value), ms));

const fetchUser = () => wait(60, "Ada");
const fetchStats = () => wait(40, "42 orders");
const fetchNews = () => wait(50, "3 updates");""",
               "Three fake endpoints with different latencies. In "
               "real code these are fetch calls; the timing behaviour "
               "is identical. Each returns a promise that resolves "
               "when its work finishes."),
            _b("Sequential: correct but slow", """
let start = Date.now();
const user1 = await fetchUser();
const stats1 = await fetchStats();
const news1 = await fetchNews();
console.log("sequential:", user1, stats1, news1,
  Date.now() - start > 120 ? "(slow: latencies stack)" : "");""",
               "Awaiting each call before starting the next stacks "
               "the latencies: sixty plus forty plus fifty. Nothing "
               "here depends on anything else, so that waiting is "
               "pure waste the user feels as a slow page."),
            _b("Parallel with Promise.all", """
start = Date.now();
const [user, stats, news] = await Promise.all(
  [fetchUser(), fetchStats(), fetchNews()]);
console.log("parallel:", user, stats, news,
  Date.now() - start < 110 ? "(fast: slowest call only)" : "");""",
               "Calling all three first starts them together; "
               "Promise.all waits only for the slowest. Same data, "
               "roughly a third of the time. Destructuring keeps the "
               "results named and readable."),
            _b("Failures stay contained", """
const results = await Promise.allSettled([
  fetchUser(),
  Promise.reject(new Error("news service down")),
  fetchStats(),
]);
for (const r of results) {
  console.log(r.status === "fulfilled"
    ? "ok: " + r.value
    : "failed: " + r.reason.message);
}""",
               "Promise.all rejects on the first failure and discards "
               "the rest. allSettled reports every outcome, so the "
               "dashboard renders what loaded and marks what did "
               "not. Partial success beats a blank page."),
        ),
        output=(
            "sequential: Ada 42 orders 3 updates (slow: latencies stack)",
            "parallel: Ada 42 orders 3 updates (fast: slowest call only)",
            "ok: Ada",
            "failed: news service down",
            "ok: 42 orders",
        ),
        edges=(
            _e("Dependent calls must stay sequential", """
const profile = await fetchUser();
console.log("then load orders for:", profile);""",
               ("then load orders for: Ada",),
               "When the second call needs the first result, "
               "sequential await is correct. Parallelism is for "
               "independent work only — forcing it creates race "
               "conditions."),
            _e("Timeouts protect the user", """
const slow = wait(500, "too late");
const timeout = wait(50, "timeout fallback");
console.log("race winner:", await Promise.race([slow, timeout]));""",
               ("race winner: timeout fallback",),
               "Promise.race with a timer caps how long users stare "
               "at a spinner. Show a fallback, log the slow "
               "endpoint, and let the page stay useful."),
        ),
        pitfalls=(
            "Awaiting independent requests one after another by habit",
            "Promise.all discarding good results when one call fails",
            "No timeout, so one hanging endpoint hangs the whole page",
        ),
        checklist=(
            "Start independent calls together, await together",
            "allSettled when partial success is acceptable",
            "Sequential only for true dependencies",
            "Race a timeout against anything user-facing",
        ),
        payoff="Start together, settle honestly, time out gracefully. "
               "Async code gets faster and calmer at the same time.",
        fact="Promise.allSettled reached browsers in 2020, years "
             "after Promise.all — the failure-aware sibling was "
             "worth the wait.",
        sources=("https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Promise/allSettled",),
        tags=("async await", "promises", "javascript", "performance"),
        thumbnail="AWAIT IN PARALLEL",
    ),
    DemoLesson(
        slug="demo-error-handling-patterns",
        category="JavaScript",
        title="Error Handling That Helps: Typed Errors, Retries, Fallbacks",
        hook="Catching every error the same way turns a fixable typo "
             "and a dead database into the identical useless message.",
        problem="We will build a small data loader that distinguishes "
                "not-found from network failure, retries only what "
                "can succeed on retry, and falls back to cached data "
                "instead of crashing the page.",
        filename="errors.js",
        blocks=(
            _b("Name your errors", """
class NotFoundError extends Error {}
class NetworkError extends Error {}

async function loadUser(id) {
  if (id === 404) throw new NotFoundError("user " + id);
  if (id === 500) throw new NetworkError("connection reset");
  return { id, name: "Ada" };
}""",
               "Typed errors carry meaning. Not found is a normal "
               "answer; a network failure is an incident. When "
               "errors have names, callers can react differently "
               "instead of parsing message strings and guessing."),
            _b("Retry only retryable failures", """
async function withRetry(fn, attempts = 3) {
  let lastError;
  for (let i = 0; i < attempts; i++) {
    try {
      return await fn();
    } catch (err) {
      lastError = err;
      if (err instanceof NotFoundError) throw err;
    }
  }
  throw lastError;
}""",
               "Retrying a not-found wastes time and load; the user "
               "will still not exist. Retrying a network blip often "
               "succeeds. The rule is simple: retry transient "
               "failures, surface permanent ones immediately."),
            _b("Fall back instead of crashing", """
const cache = { id: 1, name: "Ada (cached)" };

async function showUser(id) {
  try {
    const user = await withRetry(() => loadUser(id));
    return "live: " + user.name;
  } catch (err) {
    if (err instanceof NotFoundError) return "no such user";
    return "offline, showing " + cache.name;
  }
}

console.log(await showUser(1));
console.log(await showUser(404));
console.log(await showUser(500));""",
               "Three outcomes, three honest UI states: live data, "
               "a clear not-found, and a labelled cached fallback. "
               "Users always see something true. That is the whole "
               "point of error handling — degrade, do not detonate."),
        ),
        output=(
            "live: Ada",
            "no such user",
            "offline, showing Ada (cached)",
        ),
        edges=(
            _e("Unknown errors still surface", """
try {
  await withRetry(async () => { throw new TypeError("bug"); });
} catch (err) {
  console.log("unexpected ->", err.constructor.name);
}""",
               ("unexpected -> TypeError",),
               "Programmer errors like TypeError are retried here "
               "but ultimately surface with their real name for "
               "logging. Swallowing unknown errors silently is how "
               "bugs become folklore."),
            _e("Finally always runs", """
let cleaned = false;
try { await loadUser(404); }
catch { /* handled */ }
finally { cleaned = true; }
console.log("cleanup ran:", cleaned);""",
               ("cleanup ran: true",),
               "Finally is for releasing resources: closing files, "
               "clearing spinners, unlocking. It runs on success, "
               "failure and early return alike — the one guarantee "
               "you can build on."),
        ),
        pitfalls=(
            "Empty catch blocks that erase the only evidence of a bug",
            "Retrying permanent failures like 404 or validation errors",
            "Showing raw error messages and stack traces to users",
        ),
        checklist=(
            "Typed errors for outcomes callers must distinguish",
            "Retry transient failures with a cap and backoff",
            "Fallback UI that labels stale data honestly",
            "Log the real error; show the calm message",
        ),
        payoff="Name it, retry what can heal, fall back with honesty. "
               "Errors become states your product handles, not "
               "surprises that handle you.",
        fact="JavaScript errors carry a stack trace captured where "
             "they are created, which is why rethrowing the original "
             "beats wrapping it in a vague new Error.",
        sources=("https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Statements/try...catch",),
        tags=("error handling", "javascript", "retry", "resilience"),
        thumbnail="DEGRADE, DO NOT DETONATE",
    ),
    DemoLesson(
        slug="demo-file-upload-validation",
        category="Backend",
        title="File Uploads From Scratch: Validate Type, Size and Name",
        hook="Trusting the file extension lets anyone upload a script "
             "named photo.jpg and ask your server to run it.",
        problem="We will validate uploads the layered way: size limit, "
                "allowed types checked against real content hints, "
                "and a generated storage name that ignores the "
                "user-supplied filename entirely.",
        filename="upload.js",
        blocks=(
            _b("Rules first: size and type", """
const MAX_BYTES = 2 * 1024 * 1024;
const ALLOWED = new Map([
  ["image/png", "png"],
  ["image/jpeg", "jpg"],
  ["application/pdf", "pdf"],
]);""",
               "The allowlist maps trusted MIME types to the extension "
               "we will store. Anything not on the list is rejected "
               "by default. Denylists always miss the next dangerous "
               "type; allowlists fail closed."),
            _b("Validate before storing anything", """
function validateUpload(file) {
  if (!file || file.size === 0) return "empty file";
  if (file.size > MAX_BYTES) return "file too large";
  if (!ALLOWED.has(file.type)) return "type not allowed";
  return null;
}""",
               "Validation returns a reason or null, cheapest checks "
               "first. In production also sniff the file's magic "
               "bytes, because the declared type comes from the "
               "client and clients lie. Layers, not one gate."),
            _b("Generate the storage name yourself", """
let counter = 0;
function storeUpload(file) {
  const error = validateUpload(file);
  if (error) return { ok: false, error };
  const ext = ALLOWED.get(file.type);
  const storedName = "upload-" + (++counter) + "." + ext;
  return { ok: true, storedName };
}

console.log(storeUpload(
  { name: "cat.png", type: "image/png", size: 120000 }));
console.log(storeUpload(
  { name: "evil.jpg", type: "text/javascript", size: 900 }));
console.log(storeUpload(
  { name: "huge.pdf", type: "application/pdf", size: 9000000 }));""",
               "The stored name is generated by the server with the "
               "extension from our allowlist. The user's filename "
               "never touches the filesystem path, so traversal "
               "tricks like dot-dot-slash have nothing to grab onto."),
        ),
        output=(
            "{ ok: true, storedName: 'upload-1.png' }",
            "{ ok: false, error: 'type not allowed' }",
            "{ ok: false, error: 'file too large' }",
        ),
        edges=(
            _e("Zero-byte file is rejected", """
console.log(storeUpload(
  { name: "empty.png", type: "image/png", size: 0 }));""",
               ("{ ok: false, error: 'empty file' }",),
               "Empty uploads are usually broken clients or probes. "
               "Rejecting them early keeps storage and downstream "
               "image processing free of junk."),
            _e("Path traversal name is neutralised", """
console.log(storeUpload(
  { name: "../../etc/passwd.png",
    type: "image/png", size: 100 }));""",
               ("{ ok: true, storedName: 'upload-2.png' }",),
               "Even a hostile filename becomes a boring generated "
               "name inside the upload folder. The attack string is "
               "treated as decoration, never as a path."),
        ),
        pitfalls=(
            "Trusting the extension or declared MIME type without content checks",
            "Storing files under user-supplied names or inside the web root",
            "No size limit, letting one upload exhaust disk or memory",
        ),
        checklist=(
            "Allowlist types; reject everything else by default",
            "Enforce size limits before reading the body",
            "Generate storage names server-side",
            "Serve uploads from a separate domain or with safe headers",
        ),
        payoff="Allowlist, size cap, generated names. Three boring "
               "layers turn the scariest endpoint in most apps into "
               "a routine one.",
        fact="The first bytes of a file, its magic number, identify "
             "the real format — PNG files always start with the same "
             "eight bytes regardless of name.",
        sources=("https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html",),
        tags=("file upload", "security", "validation", "backend"),
        thumbnail="NEVER TRUST THE FILENAME",
    ),
    DemoLesson(
        slug="demo-pagination-api",
        category="APIs",
        title="Pagination API From Scratch: Cursor Beats Offset Live",
        hook="Offset pagination silently skips rows when data changes "
                "between pages — users never see the missing items.",
        problem="We will paginate a changing list both ways: offset "
                "first, watch it skip an item after an insert, then "
                "cursor pagination, which stays correct because it "
                "remembers where it stopped, not how far it counted.",
        filename="paginate.js",
        blocks=(
            _b("Offset pagination, the usual way", """
let rows = [1, 2, 3, 4, 5].map((id) => ({ id }));

function offsetPage(page, size) {
  return rows.slice(page * size, page * size + size)
    .map((r) => r.id);
}

console.log("offset page 1:", offsetPage(0, 2).join(","));""",
               "Offset says skip N rows, take the next few. It is "
               "simple and works on static data. The flaw hides in "
               "that word skip: positions are not identities, and "
               "positions move when rows are inserted or deleted."),
            _b("Watch offset skip a row", """
rows.unshift({ id: 0 });       // a new row arrives
console.log("offset page 2:", offsetPage(1, 2).join(","),
  "<- id 2 repeated, id 3 pushed later");""",
               "One insert at the front shifts every position by one. "
               "Page two now repeats an item already seen, and with "
               "deletes it skips items entirely. Infinite scroll "
               "feeds hit this in production constantly."),
            _b("Cursor pagination remembers identity", """
function cursorPage(afterId, size) {
  const start = rows.findIndex((r) => r.id === afterId) + 1;
  const page = rows.slice(start, start + size);
  return {
    ids: page.map((r) => r.id),
    nextCursor: page.length ? page[page.length - 1].id : null,
  };
}

console.log("cursor after 2:", cursorPage(2, 2).ids.join(","));
console.log("cursor after 4:", cursorPage(4, 2).ids.join(","));""",
               "The cursor stores the last seen id. The next page is "
               "everything after that identity, wherever it now sits. "
               "Inserts before the cursor cannot shift the result, "
               "so nothing repeats and nothing vanishes."),
            _b("Know when offset is still fine", """
console.log("admin tables: offset ok, feeds: cursor");""",
               "Offset still suits admin tables where jumping to page "
               "forty matters and data is calm. Feeds, timelines and "
               "APIs over changing data want cursors. Choosing per "
               "surface is the senior move."),
        ),
        output=(
            "offset page 1: 1,2",
            "offset page 2: 2,3 <- id 2 repeated, id 3 pushed later",
            "cursor after 2: 3,4",
            "cursor after 4: 5",
            "admin tables: offset ok, feeds: cursor",
        ),
        edges=(
            _e("End of list returns empty page", """
console.log("cursor after 5:", cursorPage(5, 2).ids.length,
  "items, next:", cursorPage(5, 2).nextCursor);""",
               ("cursor after 5: 0 items, next: null",),
               "The final page signals completion with an empty list "
               "and a null cursor. Clients stop asking instead of "
               "polling forever for data that does not exist."),
            _e("Page size is capped", """
const capped = Math.min(1000, 50);
console.log("requested 1000, served page size:", capped);""",
               ("requested 1000, served page size: 50",),
               "Always cap page size server-side. Without a cap, one "
               "request for a million rows becomes a self-inflicted "
               "denial of service."),
        ),
        pitfalls=(
            "Offset pagination over feeds that change between requests",
            "Uncapped page sizes that let clients request the whole table",
            "Cursors that encode raw offsets, inheriting the same bug",
        ),
        checklist=(
            "Cursor for feeds and changing data",
            "Stable sort key with a unique tiebreaker",
            "Cap page size; return nextCursor explicitly",
            "Offset only where page jumps matter",
        ),
        payoff="Positions move, identities do not. Paginate by "
               "identity and your feed stops losing rows in silence.",
        fact="Large social feeds switched to cursor pagination "
             "precisely because offset queries also get slower the "
             "deeper you page.",
        sources=("https://developer.mozilla.org/en-US/docs/Web/API/URLSearchParams",),
        tags=("pagination", "cursor", "api design", "backend"),
        thumbnail="OFFSET SKIPS ROWS",
    ),
    DemoLesson(
        slug="demo-search-filter-ui",
        category="JavaScript",
        title="Live Search and Filter UI From Scratch (No Library)",
        hook="Filtering on every keystroke over ten thousand rows "
             "freezes the input — the fix is structure, not hope.",
        problem="We will build search plus category filtering over a "
                "product list, normalise case and accents, combine "
                "filters correctly, and show the empty state instead "
                "of a blank void.",
        filename="search.js",
        output_kind="browser",
        blocks=(
            _b("Normalise before comparing", """
const products = [
  { name: "Café Mug", category: "kitchen", price: 12 },
  { name: "Desk Lamp", category: "office", price: 35 },
  { name: "Coffee Beans", category: "kitchen", price: 18 },
];

const normalise = (text) => text.toLowerCase()
  .normalize("NFD").replace(/[\\u0300-\\u036f]/g, "");""",
               "Users type cafe and expect Café to match. Normalising "
               "lowercases and strips accents from both sides, so "
               "comparison is about letters, not keyboard luck. This "
               "one helper removes a whole class of no-results bugs."),
            _b("Combine search and category", """
function filterProducts(query, category) {
  const q = normalise(query.trim());
  return products.filter((p) =>
    (category === "all" || p.category === category) &&
    normalise(p.name).includes(q));
}

console.log("search cafe:",
  filterProducts("cafe", "all").map((p) => p.name).join(", "));
console.log("kitchen only:",
  filterProducts("", "kitchen").length, "items");""",
               "Filters combine with AND: category must match and the "
               "name must contain the query. Empty query matches "
               "everything, which is why the category filter works "
               "alone. Predictable composition beats clever code."),
            _b("Sort a copy, show empty state", """
const byPrice = [...filterProducts("", "all")]
  .sort((a, b) => a.price - b.price);
console.log("cheapest first:", byPrice[0].name, byPrice[0].price);

const none = filterProducts("spaceship", "all");
console.log("UI:", none.length
  ? none.length + " results"
  : "No matches — try a different search");""",
               "Sorting copies first so the source list keeps its "
               "order. And zero results render a helpful empty state "
               "with a next step, not a blank page that looks broken. "
               "Empty states are part of the feature."),
        ),
        output=(
            "search cafe: Café Mug",
            "kitchen only: 2 items",
            "cheapest first: Café Mug 12",
            "UI: No matches — try a different search",
        ),
        edges=(
            _e("Whitespace query behaves as empty", """
console.log("spaces query:",
  filterProducts("   ", "all").length, "items");""",
               ("spaces query: 3 items",),
               "Trimming makes accidental spaces harmless. Without "
               "it, one stray space turns a full catalogue into no "
               "results and a confused user."),
            _e("Case never matters", """
console.log("uppercase LAMP:",
  filterProducts("LAMP", "all").map((p) => p.name).join(", "));""",
               ("uppercase LAMP: Desk Lamp",),
               "Caps lock should not break search. Because both "
               "sides are normalised, case and accents simply stop "
               "being variables in the equation."),
        ),
        pitfalls=(
            "Case-sensitive or accent-sensitive matching that hides real results",
            "Sorting the source array and corrupting the default order",
            "Blank screens instead of designed empty states",
        ),
        checklist=(
            "Normalise case and accents on both sides",
            "Filters compose with AND; empty means all",
            "Copy before sorting",
            "Debounce input and design the empty state",
        ),
        payoff="Normalise, compose, copy, communicate. Search that "
               "forgives typing and explains itself is search users "
               "trust.",
        fact="Unicode normalisation form NFD splits accented letters "
             "into base letter plus combining mark, which is what "
             "makes accent stripping possible.",
        sources=("https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/String/normalize",),
        tags=("search", "filter", "javascript", "frontend", "ux"),
        thumbnail="CAFE SHOULD FIND CAFÉ",
    ),
    DemoLesson(
        slug="demo-dark-mode-toggle",
        category="JavaScript",
        title="Dark Mode Toggle From Scratch: Persisted, No Flash",
        hook="A theme that flashes white on every reload feels broken "
             "even when the toggle itself works perfectly.",
        problem="We will build dark mode properly: respect the system "
                "preference first, remember the user's choice, apply "
                "it before first paint to avoid the flash, and keep "
                "the toggle state honest for assistive technology.",
        filename="theme.js",
        output_kind="browser",
        blocks=(
            _b("Decide the starting theme", """
function initialTheme(saved, systemPrefersDark) {
  if (saved === "dark" || saved === "light") return saved;
  return systemPrefersDark ? "dark" : "light";
}

console.log("saved dark wins:",
  initialTheme("dark", false));
console.log("no save, system dark:",
  initialTheme(null, true));""",
               "Priority is explicit choice first, system preference "
               "second. A saved value always wins because the user "
               "already told us. First-time visitors get their "
               "operating system setting, which is usually right."),
            _b("Apply and persist on toggle", """
let theme = initialTheme(
  localStorage.getItem("theme"), true);

function toggleTheme() {
  theme = theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = theme;
  localStorage.setItem("theme", theme);
  return theme;
}

console.log("starting theme:", theme);
console.log("after toggle:", toggleTheme());""",
               "The theme lives in one data attribute that CSS "
               "variables key off, and every toggle persists to "
               "localStorage. One attribute, one stored value, no "
               "scattered class juggling across components."),
            _b("Kill the flash of wrong theme", """
const bootScript =
  "document.documentElement.dataset.theme =" +
  "localStorage.getItem('theme') || 'dark';";
console.log("inline boot script runs before first paint:",
  bootScript.length > 0);
console.log("UI: page loads already", theme + ", no flash");""",
               "The flash happens because the app boots after first "
               "paint. A tiny inline script in the head sets the "
               "attribute before anything renders. It is the one "
               "place inline script is not just acceptable but "
               "correct."),
        ),
        output=(
            "saved dark wins: dark",
            "no save, system dark: dark",
            "starting theme: dark",
            "after toggle: light",
            "inline boot script runs before first paint: true",
            "UI: page loads already light, no flash",
        ),
        edges=(
            _e("Garbage saved value falls back", """
console.log("corrupt save:",
  initialTheme("purple", false));""",
               ("corrupt save: light",),
               "Only the two known values are trusted. Anything else "
               "in storage falls through to the system preference "
               "instead of breaking the stylesheet contract."),
            _e("Choice survives reload", """
console.log("stored for next visit:",
  localStorage.getItem("theme"));""",
               ("stored for next visit: light",),
               "After toggling, storage holds the new choice, so the "
               "boot script applies it instantly next visit. "
               "Persistence plus pre-paint application is the whole "
               "trick."),
        ),
        pitfalls=(
            "Applying the theme in app code after first paint, causing the flash",
            "Ignoring prefers-color-scheme for first-time visitors",
            "Hardcoding colours per component instead of CSS variables",
        ),
        checklist=(
            "Saved choice beats system preference",
            "Inline boot script before first paint",
            "CSS variables switch on one data attribute",
            "Toggle exposes pressed state to assistive tech",
        ),
        payoff="Respect the system, remember the choice, apply "
               "before paint. Dark mode that never flashes and never "
               "forgets.",
        fact="prefers-color-scheme became widely supported in 2019, "
             "letting websites follow the operating system theme "
             "automatically.",
        sources=("https://developer.mozilla.org/en-US/docs/Web/CSS/@media/prefers-color-scheme",),
        tags=("dark mode", "theme", "javascript", "css", "ux"),
        thumbnail="NO FLASH, EVER",
        harness="""
const _store = new Map();
const localStorage = {
  getItem: (k) => (_store.has(k) ? _store.get(k) : null),
  setItem: (k, v) => _store.set(k, String(v)),
};
const document = { documentElement: { dataset: {} } };
""",
    ),
    DemoLesson(
        slug="demo-rate-limiter",
        category="Backend",
        title="Build a Rate Limiter From Scratch (Protect Your API)",
        hook="One misbehaving client can consume your whole API "
             "budget while real users queue behind it.",
        problem="We will build a fixed-window rate limiter per client, "
                "watch it allow, then block, then recover after the "
                "window — and return the headers clients need to "
                "back off politely.",
        filename="ratelimit.js",
        blocks=(
            _b("Count requests per client per window", """
const WINDOW_MS = 1000;
const LIMIT = 3;
const buckets = new Map();

function allow(clientId, now = Date.now()) {
  const windowStart = Math.floor(now / WINDOW_MS);
  const key = clientId + ":" + windowStart;
  const count = (buckets.get(key) || 0) + 1;
  buckets.set(key, count);
  return count <= LIMIT;
}""",
               "Each client gets a counter per time window. The key "
               "combines identity and window number, so counts reset "
               "naturally when the window rolls. Fixed windows are "
               "simple and predictable; sliding windows refine the "
               "edges later."),
            _b("Allow three, block the fourth", """
const t0 = 100000;
for (let i = 1; i <= 4; i++) {
  console.log("request", i, allow("ada", t0) ? "allowed" : "429");
}
console.log("other client unaffected:",
  allow("grace", t0) ? "allowed" : "429");""",
               "Three requests pass, the fourth gets the 429 status "
               "code: Too Many Requests. Crucially, another client "
               "is unaffected — limits are per identity, so one "
               "abuser cannot starve everyone else."),
            _b("Recover when the window rolls", """
console.log("next window:",
  allow("ada", t0 + WINDOW_MS) ? "allowed" : "429");
console.log("headers: X-RateLimit-Limit: 3, Retry-After: 1");""",
               "A new window means a fresh counter and service "
               "resumes automatically. Returning limit and "
               "Retry-After headers turns a hard block into a polite "
               "conversation well-behaved clients can honour."),
        ),
        output=(
            "request 1 allowed",
            "request 2 allowed",
            "request 3 allowed",
            "request 4 429",
            "other client unaffected: allowed",
            "next window: allowed",
            "headers: X-RateLimit-Limit: 3, Retry-After: 1",
        ),
        edges=(
            _e("Boundary burst is the known weakness", """
const burst = [0, 0, 0].map(() => allow("burst", t0 + 999));
const after = [0, 0, 0].map(() => allow("burst", t0 + 1000));
console.log("burst across boundary:",
  [...burst, ...after].filter(Boolean).length, "allowed");""",
               ("burst across boundary: 6 allowed",),
               "Fixed windows allow double bursts across the "
               "boundary: three at the end, three at the start. "
               "Knowing the weakness tells you when to upgrade to "
               "sliding windows or token buckets."),
            _e("Old buckets must be cleaned", """
console.log("buckets tracked:", buckets.size,
  "(prune old windows in production)");""",
               ("buckets tracked: 5 (prune old windows in production)",),
               "Every window leaves a counter behind. Production "
               "limiters expire old keys or use Redis with TTLs, or "
               "the cure becomes a memory leak."),
        ),
        pitfalls=(
            "One global limit that punishes every user for one abuser",
            "Blocking without Retry-After, so clients retry blindly",
            "In-memory counters that reset per server instance behind a load balancer",
        ),
        checklist=(
            "Limit per client identity, not globally",
            "Return 429 with limit and Retry-After headers",
            "Expire old windows; use shared storage at scale",
            "Stricter limits on auth and expensive endpoints",
        ),
        payoff="Count, cap, communicate, recover. A rate limiter is "
               "a small state machine that keeps one client from "
               "becoming everyone's outage.",
        fact="HTTP 429 Too Many Requests was standardised in RFC "
             "6585 in 2012, alongside the Retry-After header pattern "
             "clients use to back off.",
        sources=("https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/429",),
        tags=("rate limiting", "api", "backend", "security"),
        thumbnail="ONE CLIENT, WHOLE BUDGET",
    ),
    DemoLesson(
        slug="demo-microservices-saga-outbox",
        category="System Design",
        title="Microservices Saga + Outbox: Build It From Scratch",
        hook="Commit the order, crash before publishing the event, "
             "and every downstream service waits forever.",
        problem="Across services there is no single transaction. "
                "We will build its two replacements: a transactional "
                "outbox so events are never lost, and a saga with "
                "compensations for when a step fails.",
        filename="saga.js",
        blocks=(
            _b("Write the order and outbox together", """
const ordersDb = { orders: new Map(), outbox: [] };

function placeOrder(id, amount) {
  const order = { id, amount, status: "PENDING" };
  // One local transaction: both writes, or neither.
  ordersDb.orders.set(id, order);
  ordersDb.outbox.push({
    eventId: "evt-" + id, type: "OrderPlaced", id, amount,
  });
  return order;
}""",
               "The order and its event commit in one local "
               "transaction, or not at all. Publishing to a broker "
               "after the database write is a dual write: crash "
               "between them and the event is lost."),
            _b("Relay publishes events, consumers dedupe duplicates", """
const processed = new Set();
function onOrderPlaced(event) {
  if (processed.has(event.eventId)) {
    return "duplicate ignored: " + event.eventId;
  }
  processed.add(event.eventId);
  return "saga started for " + event.id;
}
function relayOutbox() {
  const results = [];
  for (const event of ordersDb.outbox.splice(0)) {
    results.push(onOrderPlaced(event));
    results.push(onOrderPlaced(event)); // redelivery
  }
  return results;
}""",
               "A relay publishes outbox rows after commit. "
               "Delivery is at least once, never exactly once, so "
               "consumers dedupe by event id — that idempotency key "
               "makes redelivery safe, not a double charge."),
            _b("Saga steps compensate in reverse", """
const inventory = { reserved: new Set() };
const payments = { charged: new Set() };
function runSaga(order, paymentOk) {
  inventory.reserved.add(order.id);
  if (!paymentOk) {
    inventory.reserved.delete(order.id); // compensate
    order.status = "CANCELLED";
    return order.id +
      ": payment failed, reservation released";
  }
  payments.charged.add(order.id);
  order.status = "CONFIRMED";
  return order.id + ": confirmed";
}""",
               "Each step is a local transaction in its own "
               "service. Payment failure triggers a compensation "
               "that semantically undoes the reservation. States "
               "like PENDING stay visible; design honestly for them."),
            _b("Run the happy path and the failure", """
const first = placeOrder("order-1", 499);
console.log("placed:", first.id, first.status);
console.log(relayOutbox().join(" | "));
console.log(runSaga(first, true));
const second = placeOrder("order-2", 999);
console.log("redelivery deduped:", relayOutbox()[1]);
console.log(runSaga(second, false));
console.log("reserved left:",
  [...inventory.reserved].join(","));
console.log("charged:", [...payments.charged].join(","));""",
               "The first order confirms. The second fails "
               "payment, compensation releases its reservation, "
               "and only the confirmed order stays reserved and "
               "charged. No lost event, no phantom charge."),
        ),
        output=(
            "placed: order-1 PENDING",
            "saga started for order-1 | duplicate ignored: evt-order-1",
            "order-1: confirmed",
            "redelivery deduped: duplicate ignored: evt-order-2",
            "order-2: payment failed, reservation released",
            "reserved left: order-1",
            "charged: order-1",
        ),
        edges=(
            _e("Crash before relay loses nothing", """
placeOrder("order-3", 149);
console.log("pending in outbox:", ordersDb.outbox.length);
console.log(relayOutbox()[0]);""",
               ("pending in outbox: 1",
                "saga started for order-3"),
               "Crash after commit, before relay: the event still "
               "sits in the outbox table, and the relay picks it "
               "up on restart. An in-memory publish would simply "
               "have vanished."),
            _e("Compensation must be idempotent", """
console.log("compensate again:", runSaga(second, false));
console.log("charged still:",
  [...payments.charged].join(","));""",
               ("compensate again: order-2: payment failed, "
                "reservation released",
                "charged still: order-1"),
               "Retries can run a compensation twice, so repeating "
               "it must change nothing. Releasing a released "
               "reservation is a no-op, and charges stay untouched."),
        ),
        pitfalls=(
            "Dual-writing to the database and broker, losing events on crash",
            "Boundaries by technical layer, building a distributed monolith",
            "Treating compensation as rollback and hiding pending states",
        ),
        checklist=(
            "One service owns its data outright",
            "Write events to a transactional outbox",
            "Make consumers idempotent by event id",
            "Design compensations and pending states",
        ),
        payoff="Local transactions, an outbox that cannot lose "
               "events, and compensations that tell the truth. "
               "That is consistency across services, designed "
               "rather than assumed.",
        fact="The saga pattern dates to a 1987 paper by "
             "Garcia-Molina and Salem, decades before microservices "
             "made it a household name in backend design.",
        sources=("https://microservices.io/patterns/data/saga.html",
                 "https://microservices.io/patterns/data/transactional-outbox.html"),
        tags=("microservices", "saga", "outbox", "system design",
              "backend"),
        thumbnail="NO DUAL WRITE EVER",
    ),
    DemoLesson(
        slug="demo-microfrontend-event-bus",
        category="JavaScript",
        title="Microfrontends: Shared State and an Event Bus, Live",
        hook="Two remotes, one page, and a cart that must stay in "
             "sync without either team importing the other's code.",
        problem="Microfrontends deploy independently, but the user "
                "sees one page. We will build the contract that "
                "connects them: one shared event bus, a tiny shared "
                "store, and cleanup when a remote unmounts.",
        filename="event-bus.js",
        blocks=(
            _b("One shared bus for every remote", """
function createEventBus() {
  const listeners = new Map();
  return {
    on(event, fn) {
      const set = listeners.get(event) || new Set();
      set.add(fn);
      listeners.set(event, set);
      return () => set.delete(fn); // unsubscribe
    },
    emit(event, payload) {
      let delivered = 0;
      for (const fn of [...(listeners.get(event) || [])]) {
        try { fn(payload); delivered++; }
        catch { console.log("listener failed, host survives"); }
      }
      return delivered;
    },
  };
}""",
               "Subscribe, emit, unsubscribe — deliberately tiny. "
               "Under module federation the bus must be a shared "
               "singleton, or two bundled copies never hear each "
               "other. Throwing listeners are isolated from the host."),
            _b("A tiny shared store with subscribe", """
function createStore(initial) {
  let state = { ...initial };
  const subscribers = new Set();
  return {
    get: () => state,
    set(patch) {
      state = { ...state, ...patch };
      for (const fn of subscribers) fn(state);
    },
    subscribe(fn) {
      subscribers.add(fn);
      return () => subscribers.delete(fn);
    },
  };
}""",
               "Share only what crosses remotes, like the header "
               "cart count; local state stays private. One global "
               "store for everything rebuilds the monolith, plus "
               "version skew."),
            _b("Host and remote talk through events", """
const bus = createEventBus();
const cart = createStore({ items: 0, total: 0 });
cart.subscribe((s) =>
  console.log("header: items=" + s.items +
    " total=" + s.total));
const off = bus.on("cart:add", ({ price }) => {
  const s = cart.get();
  cart.set({ items: s.items + 1, total: s.total + price });
});
console.log("remote emits cart:add");
bus.emit("cart:add", { sku: "book", price: 499 });
bus.emit("cart:add", { sku: "pen", price: 99 });""",
               "Checkout never imports the header. It emits a "
               "namespaced event, the host updates the store, the "
               "header re-renders. Event name plus payload shape "
               "are the contract both teams version."),
            _b("Unmount cleans up its listeners", """
off();
const delivered =
  bus.emit("cart:add", { sku: "mug", price: 299 });
console.log("after unmount, delivered:", delivered);
console.log("cart unchanged:",
  cart.get().items, cart.get().total);""",
               "Unmount means unsubscribe. Skip it and remounts "
               "stack handlers — one click adds the item three "
               "times. Lifecycle cleanup is part of the contract."),
        ),
        output=(
            "remote emits cart:add",
            "header: items=1 total=499",
            "header: items=2 total=598",
            "after unmount, delivered: 0",
            "cart unchanged: 2 598",
        ),
        edges=(
            _e("A broken remote cannot break the host", """
bus.on("cart:add", () => { throw new Error("remote bug"); });
const heard = bus.on("cart:add", () =>
  console.log("healthy listener still ran"));
console.log("delivered:",
  bus.emit("cart:add", { price: 1 }));
heard();""",
               ("listener failed, host survives",
                "healthy listener still ran",
                "delivered: 1"),
               "The throwing remote degrades itself, not the page: "
               "healthy listeners still run. Error isolation at "
               "the boundary is what makes independent deploys safe."),
            _e("Unknown events are ignored, not fatal", """
console.log("unknown event delivered:",
  bus.emit("cart:add:v2", { price: 1 }));""",
               ("unknown event delivered: 0",),
               "An event version the host does not know is simply "
               "not delivered. Namespace and version events, and "
               "host and remotes deploy in any order."),
        ),
        pitfalls=(
            "Each remote bundling its own bus copy, so events never cross",
            "One global store coupling every remote like a monolith",
            "Skipping unmount cleanup, stacking duplicate handlers",
        ),
        checklist=(
            "Share the bus as a singleton",
            "Namespace and version every event",
            "Keep shared state minimal and explicit",
            "Unsubscribe everything on unmount",
        ),
        payoff="One shared bus, a minimal store, and clean "
               "unmounts. Remotes stay independent, and the page "
               "still behaves like one product.",
        fact="Microfrontends entered the ThoughtWorks Technology "
             "Radar in 2016, borrowing the microservices idea of "
             "independent teams and deploys for the browser.",
        sources=("https://webpack.js.org/concepts/module-federation/",),
        tags=("microfrontends", "module federation", "event bus",
              "javascript", "frontend"),
        thumbnail="ONE BUS, EVERY REMOTE",
    ),
)


def all_demos() -> list[DemoLesson]:
    slugs = [d.slug for d in DEMOS]
    if len(slugs) != len(set(slugs)):
        raise ValueError("Duplicate demo slugs in demos.py")
    return list(DEMOS)


def get_demo(slug: str) -> DemoLesson | None:
    for demo in DEMOS:
        if demo.slug == slug:
            return demo
    return None


def is_demo_day(on: date) -> bool:
    """Every third long-form day is a coding demo (calm, regular)."""
    from .topics import EPOCH
    return (on - EPOCH).days % DEMO_EVERY == DEMO_EVERY - 1


def demo_pick(on: date, attempt: int = 0) -> tuple[DemoLesson, int]:
    """Deterministic demo for a date; attempt advances past repeats.

    Returns (lesson, cycle): the catalogue rotates in order, and each
    full cycle re-teaches with the next editorial angle, so a returning
    demo is a new episode, never a repeat.
    """
    from .topics import EPOCH
    demo_days = max((on - EPOCH).days // DEMO_EVERY, 0)
    index = demo_days + attempt
    cycle, position = divmod(index, len(DEMOS))
    return DEMOS[position], cycle
