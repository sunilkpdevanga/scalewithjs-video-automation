"""Curated teaching topics for the ScaleWithTech YouTube brand.

Each entry in TOPICS is a self-contained seed for a Short or a long-form
video: a hook, four learning points, a short code snippet, a common
misconception, one verifiable fact, official sources, and search tags.

How to add a topic:
    1. Copy any existing dict and keep exactly the same keys.
    2. Give it a unique kebab-case ``slug`` and one of the existing
       ``category`` values (add a new category only deliberately).
    3. Keep ``title`` at 70 characters or fewer, write one honest
       ``hook`` sentence, and exactly four technically accurate
       ``points``.
    4. Keep ``code`` to 3-8 ASCII lines. When ``language`` is
       "javascript", the snippet must be a plain script that passes
       ``node --check`` (no JSX, TypeScript types, top-level return,
       or top-level await). Use "typescript", "jsx", "bash", or "sql"
       only when the snippet genuinely needs that language.
    5. Name one real ``misconception``, one true ``fact`` with no
       invented statistics, 1-2 official documentation URLs in
       ``sources``, and 3-5 lowercase ``tags``.
    6. Re-run the import/coverage/snippet checks before publishing.
"""

TOPICS = [
    # --- JavaScript -------------------------------------------------------
    {
        "slug": "javascript-closures-capture-variables",
        "category": "JavaScript",
        "title": "Closures: Functions That Remember Their Scope",
        "hook": "A closure lets a function keep using variables long after the outer function has returned.",
        "points": [
            "A closure is a function bundled with references to variables from its lexical scope.",
            "Each call to the outer function creates a fresh set of captured variables.",
            "Captured variables are captured by reference, so later changes are visible inside.",
            "Closures power private state, callbacks, currying, and factory functions.",
        ],
        "code": """function makeCounter() {
  let count = 0;
  return function () {
    count += 1;
    return count;
  };
}
console.log(makeCounter()());""",
        "language": "javascript",
        "misconception": "Closures do not copy variable values; they keep live references to the variables themselves.",
        "fact": "Closures are a core JavaScript feature documented by MDN as part of lexical scoping.",
        "sources": ["https://developer.mozilla.org/en-US/docs/Web/JavaScript/Closures"],
        "tags": ["javascript", "closures", "scope", "functions"],
    },
    {
        "slug": "javascript-event-loop-microtasks",
        "category": "JavaScript",
        "title": "The Event Loop: Why Promises Beat setTimeout",
        "hook": "Promise callbacks jump the queue ahead of timers, and the event loop explains why.",
        "points": [
            "JavaScript runs one piece of code at a time on a single call stack.",
            "When the stack empties, the engine drains the microtask queue before the next task.",
            "Promise reactions and queueMicrotask callbacks are microtasks.",
            "setTimeout callbacks are tasks, so they run after pending microtasks finish.",
        ],
        "code": """console.log("start");
setTimeout(() => console.log("timer"), 0);
Promise.resolve().then(() => console.log("promise"));
console.log("end");""",
        "language": "javascript",
        "misconception": "setTimeout with 0 ms does not run immediately; it waits for the stack and microtasks to clear.",
        "fact": "The HTML standard defines the event loop model that browsers implement for tasks and microtasks.",
        "sources": ["https://developer.mozilla.org/en-US/docs/Web/JavaScript/Event_loop"],
        "tags": ["javascript", "event loop", "microtasks", "async"],
    },
    {
        "slug": "javascript-promises-async-await-errors",
        "category": "JavaScript",
        "title": "Async/Await Error Handling Without Surprises",
        "hook": "Await unwraps a promise, but a rejection still needs a catch or it becomes an unhandled rejection.",
        "points": [
            "An async function always returns a promise, even when it returns a plain value.",
            "Await pauses only that async function, not the whole thread.",
            "A rejected awaited promise throws at the await point, so try/catch handles it.",
            "Promise.all rejects as soon as any input promise rejects.",
        ],
        "code": """async function loadUser(id) {
  try {
    const res = await fetch("/api/users/" + id);
    if (!res.ok) throw new Error("HTTP " + res.status);
    return await res.json();
  } catch (err) { console.error("load failed", err.message); }
}""",
        "language": "javascript",
        "misconception": "Await does not block the browser or Node.js thread; other code keeps running meanwhile.",
        "fact": "Promises were standardized in ECMAScript 2015, and async functions followed in ECMAScript 2017.",
        "sources": ["https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Promise", "https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Statements/async_function"],
        "tags": ["javascript", "async await", "promises", "error handling"],
    },
    {
        "slug": "javascript-this-binding-arrow-functions",
        "category": "JavaScript",
        "title": "this in JavaScript: Arrow vs Regular Functions",
        "hook": "Arrow functions borrow this from their surroundings, while regular functions get it from the caller.",
        "points": [
            "For regular functions, this depends on how the function is called, not where it is defined.",
            "Method calls set this to the object before the dot.",
            "Arrow functions have no own this and capture it lexically from the enclosing scope.",
            "Call, apply, and bind can set this explicitly for regular functions only.",
        ],
        "code": """const team = {
  name: "ScaleWithTech",
  regular() { return this.name; },
  arrow: () => typeof this,
};
console.log(team.regular());
console.log(team.arrow());""",
        "language": "javascript",
        "misconception": "Arrow functions are not a drop-in replacement for methods that need their own this.",
        "fact": "Arrow functions were introduced in ECMAScript 2015 along with classes and template literals.",
        "sources": ["https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Functions/Arrow_functions", "https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Operators/this"],
        "tags": ["javascript", "this keyword", "arrow functions", "binding"],
    },
    {
        "slug": "javascript-destructuring-spread-rest",
        "category": "JavaScript",
        "title": "Destructuring, Spread, and Rest in One Lesson",
        "hook": "Three dots can copy, merge, or collect values depending on where you place them.",
        "points": [
            "Destructuring unpacks object properties or array items into variables in one statement.",
            "Defaults apply when a destructured value is undefined, and renaming uses a colon.",
            "Spread expands an iterable or object into a new array, call, or object literal.",
            "Rest collects remaining arguments or properties into a real array or object.",
        ],
        "code": """const user = { name: "Ada", role: "admin", city: "Pune" };
const { name, role = "viewer", ...rest } = user;
const tags = ["js", ...Object.keys(rest)];
console.log(name, role, tags);""",
        "language": "javascript",
        "misconception": "Spread makes a shallow copy, so nested objects are still shared by reference.",
        "fact": "Object spread and rest properties were standardized in ECMAScript 2018.",
        "sources": ["https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Operators/Destructuring", "https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Operators/Spread_syntax"],
        "tags": ["javascript", "destructuring", "spread", "rest parameters"],
    },
    # --- TypeScript -------------------------------------------------------
    {
        "slug": "typescript-structural-typing",
        "category": "TypeScript",
        "title": "Structural Typing: Shape Matters, Not Names",
        "hook": "In TypeScript, two types match when their shapes match, even if their names differ.",
        "points": [
            "TypeScript checks compatibility by structure rather than by declared type name.",
            "An object with extra properties can still satisfy a smaller expected shape.",
            "Fresh object literals get excess property checks to catch likely typos.",
            "Interfaces and type aliases are mostly interchangeable for object shapes.",
        ],
        "code": """interface Point { x: number; y: number; }
function length(p: Point): number {
  return Math.hypot(p.x, p.y);
}
const spot = { x: 3, y: 4, label: "home" };
console.log(length(spot));""",
        "language": "typescript",
        "misconception": "TypeScript types do not exist at runtime, so they cannot validate data arriving from an API.",
        "fact": "TypeScript is a superset of JavaScript that compiles down to plain JavaScript.",
        "sources": ["https://www.typescriptlang.org/docs/handbook/type-compatibility.html"],
        "tags": ["typescript", "structural typing", "interfaces", "type safety"],
    },
    {
        "slug": "typescript-discriminated-unions",
        "category": "TypeScript",
        "title": "Discriminated Unions for Impossible States",
        "hook": "A shared literal tag lets TypeScript narrow a union so invalid state combinations cannot compile.",
        "points": [
            "Each union member carries a common property with a distinct literal type.",
            "Checking that tag in a switch or if narrows the value to one member.",
            "Modeling loading, success, and error as a union removes contradictory boolean flags.",
            "Assigning the leftover value to never catches unhandled cases at compile time.",
        ],
        "code": """type Result =
  | { status: "loading" }
  | { status: "ok"; data: string[] }
  | { status: "error"; message: string };
function label(r: Result): string {
  return r.status === "ok" ? r.data.join(",") : r.status;
}""",
        "language": "typescript",
        "misconception": "Optional fields on one big interface allow impossible combinations that a union prevents.",
        "fact": "Discriminated unions are also called tagged unions in many functional languages.",
        "sources": ["https://www.typescriptlang.org/docs/handbook/2/narrowing.html"],
        "tags": ["typescript", "discriminated unions", "narrowing", "state modeling"],
    },
    {
        "slug": "typescript-generics-with-constraints",
        "category": "TypeScript",
        "title": "Generics With Constraints, Explained Simply",
        "hook": "A generic keeps the caller's exact type, and a constraint sets the minimum shape it must have.",
        "points": [
            "Type parameters act as placeholders filled in from the arguments at each call site.",
            "Constraints using extends guarantee the properties your function relies on.",
            "Generics preserve precise return types where any would erase them.",
            "Inference usually fills type arguments automatically, so explicit ones are rarely needed.",
        ],
        "code": """function first<T extends { id: number }>(items: T[]): T | undefined {
  return items[0];
}
const user = first([{ id: 1, name: "Ada" }]);
console.log(user?.name);""",
        "language": "typescript",
        "misconception": "Generics are not runtime values; they are erased when TypeScript compiles to JavaScript.",
        "fact": "The keyof operator lets generics reference the keys of another type in a type-safe way.",
        "sources": ["https://www.typescriptlang.org/docs/handbook/2/generics.html"],
        "tags": ["typescript", "generics", "constraints", "inference"],
    },
    {
        "slug": "typescript-unknown-vs-any",
        "category": "TypeScript",
        "title": "unknown vs any: The Safe Way to Say Anything",
        "hook": "unknown accepts every value but forces you to check it before use, unlike any.",
        "points": [
            "any disables type checking for that value and spreads silently through expressions.",
            "unknown is the top type: everything is assignable to it, but it is assignable to almost nothing.",
            "Type guards and typeof checks narrow unknown into a usable type.",
            "Use unknown for JSON, catch variables, and other untrusted input boundaries.",
        ],
        "code": """function parseCount(input: unknown): number {
  if (typeof input === "number") return input;
  if (typeof input === "string") return Number(input) || 0;
  return 0;
}
console.log(parseCount("42"));""",
        "language": "typescript",
        "misconception": "Casting unknown straight to a type with as skips the runtime check that makes it safe.",
        "fact": "Since TypeScript 4.4, catch clause variables are unknown by default under strict settings.",
        "sources": ["https://www.typescriptlang.org/docs/handbook/2/functions.html", "https://www.typescriptlang.org/docs/handbook/2/everyday-types.html"],
        "tags": ["typescript", "unknown", "any", "type guards"],
    },
    {
        "slug": "typescript-utility-types-pick-omit",
        "category": "TypeScript",
        "title": "Pick, Omit, Partial: Derive Types, Don't Repeat",
        "hook": "Utility types build new types from one source of truth, so a field change updates everywhere.",
        "points": [
            "Partial makes every property optional, which suits update payloads.",
            "Pick keeps only the listed keys, while Omit removes the listed keys.",
            "Record builds an object type from a key union and a value type.",
            "Readonly prevents reassignment of properties at compile time, not deep freezing at runtime.",
        ],
        "code": """interface User { id: number; name: string; email: string; }
type UserCard = Pick<User, "id" | "name">;
type UserPatch = Partial<Omit<User, "id">>;
const card: UserCard = { id: 1, name: "Ada" };
const patch: UserPatch = { email: "a@example.com" };""",
        "language": "typescript",
        "misconception": "Utility types transform types only; they never copy or filter actual runtime objects.",
        "fact": "TypeScript ships utility types such as Partial and Record in its standard library definitions.",
        "sources": ["https://www.typescriptlang.org/docs/handbook/utility-types.html"],
        "tags": ["typescript", "utility types", "pick", "partial"],
    },
    # --- React ------------------------------------------------------------
    {
        "slug": "react-state-immutability-updates",
        "category": "React",
        "title": "Why React State Must Be Updated Immutably",
        "hook": "Mutating state in place can leave your UI stale because React compares references to decide on re-rendering.",
        "points": [
            "React state should be treated as read-only between renders.",
            "Creating a new array or object gives React a changed reference to detect.",
            "Spread syntax copies the top level, so nested updates need copies along the path.",
            "Updater functions receive the latest state and avoid stale-closure bugs.",
        ],
        "code": """function addTodo(todos, text) {
  return [...todos, { id: Date.now(), text, done: false }];
}
function toggle(todos, id) {
  return todos.map(t => t.id === id ? { ...t, done: !t.done } : t);
}""",
        "language": "javascript",
        "misconception": "Pushing into a state array and calling the setter with the same array may not trigger a re-render.",
        "fact": "React's official docs describe state as a snapshot that does not change during a render.",
        "sources": ["https://react.dev/learn/updating-objects-in-state", "https://react.dev/learn/updating-arrays-in-state"],
        "tags": ["react", "state", "immutability", "usestate"],
    },
    {
        "slug": "react-useeffect-dependencies-cleanup",
        "category": "React",
        "title": "useEffect Dependencies and Cleanup, Done Right",
        "hook": "An effect is for synchronizing with something outside React, and its cleanup undoes that synchronization.",
        "points": [
            "Effects run after render, so they suit subscriptions, timers, and external systems.",
            "Every reactive value the effect reads belongs in the dependency array.",
            "The returned cleanup runs before the effect re-runs and when the component unmounts.",
            "Data fetching in effects needs a guard or abort signal to ignore stale responses.",
        ],
        "code": """useEffect(() => {
  const controller = new AbortController();
  fetch("/api/items", { signal: controller.signal })
    .then(r => r.json())
    .then(setItems)
    .catch(() => {});
  return () => controller.abort();
}, []);""",
        "language": "jsx",
        "misconception": "Effects are not for transforming data for rendering; compute derived values during render instead.",
        "fact": "React may run an effect, then its cleanup, then the effect again in development Strict Mode to surface bugs.",
        "sources": ["https://react.dev/learn/synchronizing-with-effects", "https://react.dev/reference/react/useEffect"],
        "tags": ["react", "useeffect", "cleanup", "hooks"],
    },
    {
        "slug": "react-keys-in-lists",
        "category": "React",
        "title": "React Keys: Identity for List Items",
        "hook": "Keys tell React which list item is which across renders, so state follows the right row.",
        "points": [
            "Keys must be unique among siblings, not across the whole app.",
            "Stable database IDs make the best keys for data that can reorder.",
            "Index keys break when items are inserted, removed, or sorted.",
            "Changing a key forces React to discard the old component state and remount.",
        ],
        "code": """function TodoList({ todos }) {
  return (
    <ul>
      {todos.map(todo => <li key={todo.id}>{todo.text}</li>)}
    </ul>
  );
}""",
        "language": "jsx",
        "misconception": "Keys are not passed to the component as a prop; React consumes them for reconciliation.",
        "fact": "React uses keys together with element type to match children between renders.",
        "sources": ["https://react.dev/learn/rendering-lists"],
        "tags": ["react", "keys", "lists", "reconciliation"],
    },
    {
        "slug": "react-controlled-inputs-forms",
        "category": "React",
        "title": "Controlled Inputs: State Drives the Form",
        "hook": "When React state owns the input value, validation and formatting become simple functions of that state.",
        "points": [
            "A controlled input receives its value from state and updates it via onChange.",
            "The displayed value always matches state, so there is a single source of truth.",
            "Uncontrolled inputs keep their value in the DOM and are read through refs or form data.",
            "Switching between undefined and a string value triggers a React warning.",
        ],
        "code": """function SearchBox() {
  const [query, setQuery] = useState("");
  return (
    <input value={query} placeholder="Search topics"
      onChange={e => setQuery(e.target.value)} />
  );
}""",
        "language": "jsx",
        "misconception": "Setting value without onChange makes the input read-only, which React warns about.",
        "fact": "React normalizes onChange so it fires on every keystroke, unlike the native change event.",
        "sources": ["https://react.dev/reference/react-dom/components/input", "https://react.dev/learn/reacting-to-input-with-state"],
        "tags": ["react", "forms", "controlled inputs", "state"],
    },
    {
        "slug": "react-memo-and-rerenders",
        "category": "React",
        "title": "React.memo and Why Components Re-render",
        "hook": "A parent re-render re-renders its children by default, and memo only helps when props stay referentially equal.",
        "points": [
            "State changes re-render the component and, by default, its whole subtree.",
            "React.memo skips re-rendering when props are shallowly equal to last time.",
            "Inline objects and functions are new references each render and defeat memo.",
            "Measure first with the profiler before adding memoization everywhere.",
        ],
        "code": """const Row = memo(function Row({ item, onSelect }) {
  return <li onClick={() => onSelect(item.id)}>{item.name}</li>;
});
function List({ items }) {
  const onSelect = useCallback(id => console.log(id), []);
  return items.map(i => <Row key={i.id} item={i} onSelect={onSelect} />);
}""",
        "language": "jsx",
        "misconception": "Memoization is not free; comparing props and caching values also costs time and memory.",
        "fact": "React re-renders are cheap when the resulting DOM diff is small, because React updates only changed DOM nodes.",
        "sources": ["https://react.dev/reference/react/memo", "https://react.dev/learn/render-and-commit"],
        "tags": ["react", "memo", "performance", "re-render"],
    },
    # --- Next.js ----------------------------------------------------------
    {
        "slug": "nextjs-server-vs-client-components",
        "category": "Next.js",
        "title": "Server vs Client Components in Next.js",
        "hook": "Server Components render on the server and ship no JavaScript, while Client Components handle interactivity.",
        "points": [
            "Components are Server Components by default in the Next.js App Router.",
            "Adding the use client directive marks the boundary where browser code begins.",
            "Server Components can read databases and secrets directly because they never reach the browser.",
            "Pass serializable props across the boundary, and pass Server Components as children to keep them server-rendered.",
        ],
        "code": """// app/page.js - a Server Component by default
export default async function Page() {
  const res = await fetch("https://api.example.com/posts");
  const posts = await res.json();
  return <main>{posts.length} posts loaded</main>;
}""",
        "language": "jsx",
        "misconception": "Use client does not mean client-only rendering; those components are still pre-rendered on the server.",
        "fact": "React Server Components let part of the component tree render exclusively on the server.",
        "sources": ["https://nextjs.org/docs/app/getting-started/server-and-client-components"],
        "tags": ["nextjs", "server components", "app router", "react"],
    },
    {
        "slug": "nextjs-app-router-routing-layouts",
        "category": "Next.js",
        "title": "File-Based Routing and Layouts in Next.js",
        "hook": "In the App Router, folders become URL segments and layout files wrap every page beneath them.",
        "points": [
            "A page.js file makes its folder a publicly reachable route.",
            "A layout.js file persists across navigation and wraps child routes.",
            "Bracket folders such as [id] create dynamic route segments.",
            "loading.js and error.js files provide instant loading and error boundaries per route.",
        ],
        "code": """// app/blog/[slug]/page.js
export default async function BlogPost({ params }) {
  const { slug } = await params;
  return <article>Post: {slug}</article>;
}""",
        "language": "jsx",
        "misconception": "Layouts do not re-render on navigation between pages that share them, so they cannot read search params the same way pages do.",
        "fact": "Next.js uses the file system as its routing API in both the App Router and the older Pages Router.",
        "sources": ["https://nextjs.org/docs/app/getting-started/layouts-and-pages"],
        "tags": ["nextjs", "routing", "layouts", "app router"],
    },
    {
        "slug": "nextjs-data-fetching-and-caching",
        "category": "Next.js",
        "title": "Next.js Data Fetching and Cache Revalidation",
        "hook": "Fetching on the server removes client waterfalls, and revalidation controls how fresh the cached result stays.",
        "points": [
            "Server Components can await fetch directly instead of using effects in the browser.",
            "Parallel fetching with Promise.all avoids sequential request waterfalls.",
            "Time-based revalidation regenerates cached data after a chosen interval.",
            "On-demand revalidation refreshes specific paths or tags after a mutation.",
        ],
        "code": """async function getPosts() {
  const res = await fetch("https://api.example.com/posts", {
    next: { revalidate: 60, tags: ["posts"] },
  });
  if (!res.ok) throw new Error("fetch failed");
  return res.json();
}""",
        "language": "javascript",
        "misconception": "Caching is not all-or-nothing; each fetch can choose its own revalidation behavior.",
        "fact": "Next.js extends the standard fetch API with caching and revalidation options on the server.",
        "sources": ["https://nextjs.org/docs/app/getting-started/fetching-data", "https://nextjs.org/docs/app/guides/caching"],
        "tags": ["nextjs", "data fetching", "caching", "revalidation"],
    },
    {
        "slug": "nextjs-server-actions-mutations",
        "category": "Next.js",
        "title": "Server Actions: Mutations Without API Routes",
        "hook": "A Server Action is a server function your form can call directly, with progressive enhancement built in.",
        "points": [
            "Marking a function with use server makes it callable from forms and client components.",
            "Actions receive FormData, so inputs work even before JavaScript loads.",
            "Always authenticate and authorize inside the action, because it is a public endpoint.",
            "Revalidate paths or tags after a mutation so cached pages show fresh data.",
        ],
        "code": """// app/actions.js
"use server";
export async function createPost(formData) {
  const title = String(formData.get("title") || "").trim();
  if (!title) return;
  console.log("creating", title);
}""",
        "language": "javascript",
        "misconception": "Server Actions remove boilerplate, not the need for input validation and authorization checks.",
        "fact": "Server Actions are built on top of React's server functions feature.",
        "sources": ["https://nextjs.org/docs/app/getting-started/updating-data"],
        "tags": ["nextjs", "server actions", "forms", "mutations"],
    },
    {
        "slug": "nextjs-metadata-and-seo",
        "category": "Next.js",
        "title": "Metadata and SEO Basics in Next.js",
        "hook": "Exporting a metadata object gives crawlers and social cards the title and description they need.",
        "points": [
            "Static metadata can be exported from any layout or page file.",
            "generateMetadata builds metadata dynamically from route parameters and fetched data.",
            "Open Graph fields control how links preview on social platforms.",
            "Semantic HTML and fast pages matter as much as meta tags for search visibility.",
        ],
        "code": """export const metadata = {
  title: "ScaleWithTech - JavaScript Tutorials",
  description: "Practical JavaScript and web development lessons.",
  openGraph: { title: "ScaleWithTech", type: "website" },
};""",
        "language": "javascript",
        "misconception": "Meta keywords carry no meaningful ranking weight with major search engines today.",
        "fact": "The Open Graph protocol was introduced by Facebook to standardize link previews.",
        "sources": ["https://nextjs.org/docs/app/getting-started/metadata-and-og-images"],
        "tags": ["nextjs", "seo", "metadata", "open graph"],
    },
    {
        "slug": "nextjs-server-actions-validation-optimistic-ui",
        "category": "Next.js",
        "title": "Server Actions: Validation and Optimistic UI",
        "hook": "Treat a Server Action like a public API endpoint: validate on the server, return errors as state, and update the UI optimistically.",
        "points": [
            "Client-side validation is only a convenience; the action must re-check every field because anyone can POST to it directly.",
            "Returning an errors object lets useActionState show field messages without throwing away the user's input.",
            "useOptimistic renders the expected result immediately and rolls back automatically if the action fails.",
            "Authenticate and authorize inside the action, then revalidate the affected path or tag after a successful mutation.",
        ],
        "code": """"use server";
import { revalidateTag } from "next/cache";
export async function addComment(prev, formData) {
  const text = String(formData.get("text") || "").trim();
  if (text.length < 2) return { error: "Comment is too short" };
  await saveComment(text); revalidateTag("comments");
  return { error: null };
}""",
        "language": "javascript",
        "misconception": "Hiding a form from logged-out users does not protect the action; the endpoint is still reachable by direct requests.",
        "fact": "Server Actions support progressive enhancement, so forms can submit before client JavaScript finishes loading.",
        "sources": ["https://nextjs.org/docs/app/getting-started/updating-data", "https://react.dev/reference/react/useOptimistic"],
        "tags": ["nextjs", "server actions", "validation", "optimistic ui"],
    },
    {
        "slug": "nextjs-middleware-edge-runtime",
        "category": "Next.js",
        "title": "Next.js Middleware and the Edge Runtime",
        "hook": "Middleware runs before a route renders, close to the user, making it ideal for redirects and cheap request checks.",
        "points": [
            "Middleware intercepts matching requests before rendering, so it can redirect, rewrite, or set headers early.",
            "A matcher limits middleware to relevant paths so static assets and images skip the extra work.",
            "The edge runtime is a restricted environment without full Node.js APIs or direct database access.",
            "Use middleware for optimistic session-cookie checks and redirects, then verify authorization again in server code.",
        ],
        "code": """import { NextResponse } from "next/server";
export function middleware(request) {
  if (!request.cookies.get("session")) {
    return NextResponse.redirect(new URL("/login", request.url));
  }
  return NextResponse.next();
}
export const config = { matcher: ["/dashboard/:path*"] };""",
        "language": "javascript",
        "misconception": "Middleware is not a security boundary by itself; a cookie's presence proves nothing about who owns it.",
        "fact": "Next.js middleware is built on standard web APIs such as Request, Response, and fetch.",
        "sources": ["https://nextjs.org/docs/app/api-reference/file-conventions/middleware"],
        "tags": ["nextjs", "middleware", "edge runtime", "redirects"],
    },
    {
        "slug": "nextjs-isr-streaming-suspense",
        "category": "Next.js",
        "title": "ISR and Streaming: Fast Shell, Fresh Content",
        "hook": "Incremental Static Regeneration serves a cached page instantly and refreshes it in the background, while streaming fills in slow sections as they finish.",
        "points": [
            "ISR caches a statically generated page and regenerates it after a revalidation interval or on demand.",
            "The first visitor after expiry may still see the stale page while regeneration happens behind the scenes.",
            "Suspense boundaries stream a static shell first, then swap in sections as their data resolves.",
            "Combine both: cache the stable layout with ISR and stream personalized or slow parts per request.",
        ],
        "code": """import { Suspense } from "react";
export const revalidate = 3600;
export default function Page() {
  return <main><h1>Latest lessons</h1>
    <Suspense fallback={<p>Loading...</p>}><Recommendations /></Suspense>
  </main>;
}""",
        "language": "jsx",
        "misconception": "ISR does not make content real-time; it bounds staleness to the revalidation window you choose.",
        "fact": "Streaming uses chunked transfer encoding so one HTTP response can deliver HTML in pieces over time.",
        "sources": ["https://nextjs.org/docs/app/getting-started/fetching-data", "https://nextjs.org/docs/app/api-reference/file-conventions/loading"],
        "tags": ["nextjs", "isr", "streaming", "suspense"],
    },
    # --- Node.js ----------------------------------------------------------
    {
        "slug": "nodejs-non-blocking-io-model",
        "category": "Node.js",
        "title": "How Node.js Handles Thousands of Connections",
        "hook": "Node.js stays responsive by never waiting on I/O, handing slow work to the operating system instead.",
        "points": [
            "JavaScript in Node.js runs on a single main thread with an event loop.",
            "Non-blocking I/O lets one process juggle many sockets and file operations.",
            "CPU-heavy synchronous work blocks the loop and stalls every request.",
            "A small thread pool handles some filesystem and crypto operations behind the scenes.",
        ],
        "code": """const fs = require("node:fs");
fs.readFile("data.txt", "utf8", (err, text) => {
  if (err) throw err;
  console.log(text.length);
});
console.log("this logs first");""",
        "language": "javascript",
        "misconception": "Single-threaded does not mean Node.js uses one thread total; its internals use a thread pool.",
        "fact": "Node.js is built on Chrome's V8 JavaScript engine and the libuv event loop library.",
        "sources": ["https://nodejs.org/en/learn/asynchronous-work/event-loop-timers-and-nexttick"],
        "tags": ["nodejs", "event loop", "non-blocking io", "backend"],
    },
    {
        "slug": "nodejs-streams-and-backpressure",
        "category": "Node.js",
        "title": "Node.js Streams and Backpressure Explained",
        "hook": "Streams process data in chunks, and backpressure stops a fast producer from drowning a slow consumer.",
        "points": [
            "Readable, writable, duplex, and transform streams cover most data flow patterns.",
            "Piping connects streams and forwards errors and end signals with pipeline.",
            "When write returns false, the producer should pause until the drain event fires.",
            "Streaming keeps memory flat for large files instead of loading them whole.",
        ],
        "code": """const fs = require("node:fs");
const { pipeline } = require("node:stream/promises");
async function copy() {
  await pipeline(
    fs.createReadStream("in.log"),
    fs.createWriteStream("out.log")
  );
}""",
        "language": "javascript",
        "misconception": "Reading a whole file into memory is fine until the file is bigger than available RAM.",
        "fact": "HTTP request and response objects in Node.js are streams.",
        "sources": ["https://nodejs.org/api/stream.html"],
        "tags": ["nodejs", "streams", "backpressure", "performance"],
    },
    {
        "slug": "nodejs-commonjs-vs-es-modules",
        "category": "Node.js",
        "title": "CommonJS vs ES Modules in Node.js",
        "hook": "require and import look similar but load modules with different timing and rules.",
        "points": [
            "CommonJS uses require and module.exports and loads synchronously.",
            "ES modules use import and export and are statically analyzable.",
            "The type field in package.json decides how .js files are interpreted.",
            "ES modules support top-level await, while CommonJS does not.",
        ],
        "code": """const path = require("node:path");
const file = path.join(__dirname, "data.json");
console.log(path.basename(file));
module.exports = { file };""",
        "language": "javascript",
        "misconception": "Renaming a file to .mjs is not required when package.json already sets the module type.",
        "fact": "ES modules are the standard module system defined by the ECMAScript specification.",
        "sources": ["https://nodejs.org/api/esm.html", "https://nodejs.org/api/modules.html"],
        "tags": ["nodejs", "esm", "commonjs", "modules"],
    },
    {
        "slug": "nodejs-worker-threads-cpu-work",
        "category": "Node.js",
        "title": "Worker Threads for CPU-Heavy Node.js Work",
        "hook": "When computation blocks the event loop, worker threads move it onto another core.",
        "points": [
            "Each worker runs JavaScript in its own thread with its own event loop.",
            "Workers communicate with the main thread by passing messages.",
            "Use workers for parsing, compression, or image work, not for ordinary I/O.",
            "A pool of workers avoids paying thread startup cost on every task.",
        ],
        "code": """const { Worker, isMainThread, parentPort } = require("node:worker_threads");
if (isMainThread) {
  const worker = new Worker(__filename);
  worker.on("message", msg => console.log("result", msg));
} else {
  parentPort.postMessage(21 * 2);
}""",
        "language": "javascript",
        "misconception": "Worker threads are not the same as child processes; they share memory only through explicit buffers.",
        "fact": "Node.js worker threads can share memory through SharedArrayBuffer.",
        "sources": ["https://nodejs.org/api/worker_threads.html"],
        "tags": ["nodejs", "worker threads", "cpu", "parallelism"],
    },
    {
        "slug": "nodejs-environment-config-secrets",
        "category": "Node.js",
        "title": "Configuration and Secrets in Node.js Apps",
        "hook": "Config belongs in the environment, not in code, so the same build can run anywhere safely.",
        "points": [
            "Read settings from process.env and validate them once at startup.",
            "Fail fast with a clear message when a required variable is missing.",
            "Never commit secrets to version control or ship them to the browser.",
            "Different environments should differ only in configuration, not in code.",
        ],
        "code": """const port = Number(process.env.PORT || 3000);
if (!process.env.DATABASE_URL) {
  throw new Error("DATABASE_URL is required");
}
console.log("listening on", port);""",
        "language": "javascript",
        "misconception": "A .env file is a local convenience, not a secrets manager for production systems.",
        "fact": "Node.js has built-in support for loading .env files with the --env-file flag.",
        "sources": ["https://nodejs.org/api/process.html", "https://nodejs.org/api/cli.html"],
        "tags": ["nodejs", "configuration", "environment variables", "secrets"],
    },
    {
        "slug": "nodejs-express-middleware-error-handling",
        "category": "Node.js",
        "title": "Express.js Middleware and Error Handling",
        "hook": "In Express.js, middleware is a pipeline: each function can act, pass control with next, or hand an error to the error handler.",
        "points": [
            "Middleware runs in registration order, so body parsers and auth checks must come before the routes that need them.",
            "Calling next passes control onward, while sending a response ends the request cycle.",
            "Passing an error to next, or throwing in an async handler, skips ahead to error-handling middleware.",
            "Express.js recognizes error handlers by their four arguments: err, req, res, and next, even when next is unused.",
        ],
        "code": """const express = require("express");
const app = express();
app.use(express.json());
app.get("/users/:id", async (req, res, next) => {
  try { res.json(await findUser(req.params.id)); } catch (err) { next(err); }
});
app.use((err, req, res, next) => res.status(500).json({ error: "server error" }));""",
        "language": "javascript",
        "misconception": "An error handler with three arguments is just regular middleware; Express.js only treats four-argument functions as error handlers.",
        "fact": "Express.js is a minimal web framework for Node.js built around routing and middleware.",
        "sources": ["https://expressjs.com/en/guide/using-middleware.html", "https://expressjs.com/en/guide/error-handling.html"],
        "tags": ["nodejs", "express.js", "middleware", "error handling"],
    },
    {
        "slug": "nodejs-express-routing-validation",
        "category": "Node.js",
        "title": "Express.js Routing and Request Validation",
        "hook": "Routers keep an Express.js app organized, and validating input at the route boundary keeps bad data out of your business logic.",
        "points": [
            "express.Router groups related routes into modules you mount with app.use at a path prefix.",
            "Route parameters such as :id arrive as strings, so convert and validate them before querying.",
            "Validate body, query, and params against a schema and return 400 with field errors when input is invalid.",
            "Order matters: register specific routes before catch-all patterns that would swallow them.",
        ],
        "code": """const express = require("express");
const router = express.Router();
router.post("/posts", (req, res) => {
  const { title } = req.body || {};
  if (typeof title !== "string" || !title.trim())
    return res.status(400).json({ error: "title is required" });
  return res.status(201).json({ title: title.trim() });
});""",
        "language": "javascript",
        "misconception": "TypeScript types do not validate Express.js requests at runtime; req.body is whatever JSON the client sent.",
        "fact": "Express.js routing matches paths with a pattern syntax that supports parameters, wildcards, and regular expressions.",
        "sources": ["https://expressjs.com/en/guide/routing.html"],
        "tags": ["nodejs", "express.js", "routing", "validation"],
    },
    {
        "slug": "nodejs-express-auth-sessions",
        "category": "Node.js",
        "title": "Express.js Auth: Secure Session Cookies",
        "hook": "Server-side sessions with hardened cookies remain a simple, revocable way to authenticate an Express.js app.",
        "points": [
            "Store session data on the server and send only an opaque, signed session ID in the cookie.",
            "Set httpOnly so JavaScript cannot read the cookie, and sameSite to blunt cross-site request forgery.",
            "Regenerate the session ID after login so a fixated pre-login ID cannot be reused by an attacker.",
            "Use a production session store such as Redis, because the default in-memory store leaks and loses sessions on restart.",
        ],
        "code": """const session = require("express-session");
app.use(session({
  secret: process.env.SESSION_SECRET,
  resave: false, saveUninitialized: false,
  cookie: { httpOnly: true, sameSite: "lax",
    secure: process.env.NODE_ENV === "production", maxAge: 86400000 },
}));""",
        "language": "javascript",
        "misconception": "Signing a session cookie does not encrypt it; never store secrets or personal data inside the cookie itself.",
        "fact": "The express-session middleware is maintained by the Express.js team as part of its middleware collection.",
        "sources": ["https://expressjs.com/en/resources/middleware/session.html", "https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html"],
        "tags": ["nodejs", "express.js", "authentication", "sessions"],
    },
    # --- Backend ----------------------------------------------------------
    {
        "slug": "backend-idempotency-safe-retries",
        "category": "Backend",
        "title": "Idempotency: Making Retries Safe",
        "hook": "Networks fail after servers succeed, so idempotent operations let clients retry without double-charging.",
        "points": [
            "An idempotent operation has the same effect whether it runs once or many times.",
            "GET, PUT, and DELETE are idempotent by HTTP semantics, while POST usually is not.",
            "Idempotency keys let a server deduplicate retried POST requests safely.",
            "Store the key with the result so a retry returns the original response.",
        ],
        "code": """const seen = new Map();
function charge(key, amount) {
  if (seen.has(key)) return seen.get(key);
  const result = { id: "ch_" + key, amount, status: "paid" };
  seen.set(key, result);
  return result;
}""",
        "language": "javascript",
        "misconception": "Disabling the submit button does not make an operation idempotent; retries happen below the UI too.",
        "fact": "The Idempotency-Key header is described in an IETF draft for HTTP APIs.",
        "sources": ["https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Methods", "https://developer.mozilla.org/en-US/docs/Glossary/Idempotent"],
        "tags": ["backend", "idempotency", "http", "retries"],
    },
    {
        "slug": "backend-cursor-pagination",
        "category": "Backend",
        "title": "Cursor Pagination Beats OFFSET at Scale",
        "hook": "OFFSET pagination gets slower and skips rows as data changes, while cursors stay fast and stable.",
        "points": [
            "Offset pagination forces the database to scan and discard skipped rows.",
            "A cursor encodes the last seen sort key and resumes directly after it.",
            "Cursor pages stay consistent when rows are inserted between requests.",
            "Always sort by a unique, indexed column combination for stable cursors.",
        ],
        "code": """SELECT id, title, created_at
FROM posts
WHERE (created_at, id) < ($1, $2)
ORDER BY created_at DESC, id DESC
LIMIT 20;""",
        "language": "sql",
        "misconception": "Page numbers feel simple but hide the cost of counting and skipping ever-larger offsets.",
        "fact": "Many large public APIs use cursor-based pagination for feeds and timelines.",
        "sources": ["https://www.postgresql.org/docs/current/queries-limit.html"],
        "tags": ["backend", "pagination", "cursors", "databases"],
    },
    {
        "slug": "backend-rate-limiting-strategies",
        "category": "Backend",
        "title": "Rate Limiting: Protecting Your API",
        "hook": "Rate limits keep one noisy client from starving everyone else and blunt brute-force attacks.",
        "points": [
            "Fixed-window counters are simple but allow bursts at window boundaries.",
            "Token bucket algorithms smooth traffic while permitting short bursts.",
            "Limit by API key or user where possible, not only by IP address.",
            "Return 429 with a Retry-After header so clients can back off politely.",
        ],
        "code": """const buckets = new Map();
function allow(key, limit) {
  const now = Date.now();
  const hits = (buckets.get(key) || []).filter(t => now - t < 60000);
  if (hits.length >= limit) return false;
  hits.push(now); buckets.set(key, hits);
  return true;
}""",
        "language": "javascript",
        "misconception": "Rate limiting is not a substitute for authentication or input validation.",
        "fact": "HTTP status 429 means Too Many Requests and is defined in RFC 6585.",
        "sources": ["https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Status/429"],
        "tags": ["backend", "rate limiting", "api security", "http"],
    },
    {
        "slug": "backend-caching-strategies",
        "category": "Backend",
        "title": "Caching Strategies: Cache-Aside and TTLs",
        "hook": "A cache trades freshness for speed, and the strategy you pick decides who keeps it up to date.",
        "points": [
            "Cache-aside loads from the database on a miss and stores the result for next time.",
            "A time-to-live bounds how stale a cached value can become.",
            "Invalidation on write prevents serving data you know has changed.",
            "Cache keys must include every input that changes the response, including permissions.",
        ],
        "code": """const cache = new Map();
async function getUser(id, loadFromDb) {
  if (cache.has(id)) return cache.get(id);
  const user = await loadFromDb(id);
  cache.set(id, user);
  return user;
}""",
        "language": "javascript",
        "misconception": "Caching private per-user responses under a shared key leaks one user's data to another.",
        "fact": "HTTP itself defines caching rules through headers such as Cache-Control and ETag.",
        "sources": ["https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Caching"],
        "tags": ["backend", "caching", "redis", "performance"],
    },
    {
        "slug": "backend-background-jobs-queues",
        "category": "Backend",
        "title": "Background Jobs: Move Slow Work Off the Request",
        "hook": "Emails, exports, and image processing belong in a queue so requests return in milliseconds.",
        "points": [
            "Enqueue a job description and let separate workers execute it asynchronously.",
            "Jobs must be idempotent because queues typically deliver at least once.",
            "Retries with exponential backoff handle transient failures gracefully.",
            "A dead-letter queue parks jobs that keep failing for later inspection.",
        ],
        "code": """async function sendWelcome(queue, user) {
  await queue.add("welcome-email", {
    userId: user.id,
    email: user.email,
  });
  return { status: "queued" };
}""",
        "language": "javascript",
        "misconception": "setTimeout inside a web process is not a job queue; jobs vanish when the process restarts.",
        "fact": "At-least-once delivery is the common guarantee offered by mainstream message queues.",
        "sources": ["https://www.rabbitmq.com/docs/reliability", "https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/welcome.html"],
        "tags": ["backend", "queues", "background jobs", "async processing"],
    },
    # --- Databases --------------------------------------------------------
    {
        "slug": "databases-indexes-btree-lookups",
        "category": "Databases",
        "title": "Database Indexes: Why Queries Get Fast",
        "hook": "An index turns a full table scan into a quick lookup, at the cost of slower writes and extra storage.",
        "points": [
            "Most relational indexes are B-trees that keep keys sorted for fast searching.",
            "Indexes help equality and range filters and can also satisfy ORDER BY.",
            "Every index must be updated on insert and update, so index deliberately.",
            "EXPLAIN shows whether the planner uses an index or scans the table.",
        ],
        "code": """CREATE INDEX idx_posts_author_created
  ON posts (author_id, created_at DESC);
EXPLAIN SELECT * FROM posts
WHERE author_id = 42
ORDER BY created_at DESC
LIMIT 10;""",
        "language": "sql",
        "misconception": "Adding an index on every column slows writes and rarely helps read performance.",
        "fact": "PostgreSQL supports several index types, including B-tree, hash, GiST, and GIN.",
        "sources": ["https://www.postgresql.org/docs/current/indexes.html"],
        "tags": ["databases", "indexes", "postgresql", "query performance"],
    },
    {
        "slug": "databases-transactions-acid",
        "category": "Databases",
        "title": "Transactions and ACID, With a Bank Example",
        "hook": "A transaction makes several writes succeed or fail together, so money never vanishes mid-transfer.",
        "points": [
            "Atomicity means all statements in a transaction commit or none do.",
            "Consistency keeps database constraints valid before and after the transaction.",
            "Isolation controls how concurrent transactions see each other's changes.",
            "Durability means committed data survives a crash once the database confirms it.",
        ],
        "code": """BEGIN;
UPDATE accounts SET balance = balance - 100 WHERE id = 1;
UPDATE accounts SET balance = balance + 100 WHERE id = 2;
COMMIT;""",
        "language": "sql",
        "misconception": "Wrapping code in try/catch is not a transaction; only the database can roll back writes.",
        "fact": "PostgreSQL implements isolation levels including Read Committed and Serializable.",
        "sources": ["https://www.postgresql.org/docs/current/tutorial-transactions.html"],
        "tags": ["databases", "transactions", "acid", "postgresql"],
    },
    {
        "slug": "databases-normalization-and-joins",
        "category": "Databases",
        "title": "Normalization: Store Each Fact Once",
        "hook": "Splitting data into related tables removes duplication, and joins reassemble it when you read.",
        "points": [
            "First normal form requires atomic values instead of lists inside a column.",
            "Foreign keys enforce that references point at rows that actually exist.",
            "Joins combine tables at query time, trading a little read cost for clean writes.",
            "Denormalize deliberately for measured read patterns, not by default.",
        ],
        "code": """SELECT p.title, u.name AS author
FROM posts AS p
JOIN users AS u ON u.id = p.author_id
WHERE p.published = true
ORDER BY p.created_at DESC;""",
        "language": "sql",
        "misconception": "NoSQL does not remove the need to model relationships; it just moves the work into application code.",
        "fact": "Edgar F. Codd introduced the relational model in a 1970 paper while at IBM.",
        "sources": ["https://www.postgresql.org/docs/current/ddl-constraints.html", "https://www.postgresql.org/docs/current/queries-table-expressions.html"],
        "tags": ["databases", "normalization", "joins", "sql"],
    },
    {
        "slug": "databases-n-plus-one-queries",
        "category": "Databases",
        "title": "The N+1 Query Problem and How to Fix It",
        "hook": "One query for a list plus one per item quietly turns a fast page into hundreds of round trips.",
        "points": [
            "N+1 happens when code loads related rows inside a loop over a result set.",
            "ORMs make it easy to trigger accidentally through lazy-loaded relations.",
            "Eager loading or a single JOIN fetches the related data in one query.",
            "Batching loaders such as DataLoader coalesce per-item loads into one request.",
        ],
        "code": """async function postsWithAuthors(db) {
  const posts = await db.query("SELECT * FROM posts LIMIT 20");
  const ids = [...new Set(posts.map(p => p.author_id))];
  const authors = await db.query(
    "SELECT * FROM users WHERE id = ANY($1)", [ids]);
  return { posts, authors };
}""",
        "language": "javascript",
        "misconception": "The fix is not caching everything; it is fetching related data in bulk in the first place.",
        "fact": "DataLoader was created at Facebook to batch and cache per-request data loading.",
        "sources": ["https://www.postgresql.org/docs/current/functions-array.html"],
        "tags": ["databases", "n+1 queries", "orm", "performance"],
    },
    {
        "slug": "databases-connection-pooling",
        "category": "Databases",
        "title": "Connection Pooling: Reuse, Don't Reconnect",
        "hook": "Opening a database connection is expensive, so pools keep a small set ready to share.",
        "points": [
            "Each connection costs memory and setup time on both client and server.",
            "A pool bounds concurrency so the database is not overwhelmed by clients.",
            "Always release connections, even on errors, or the pool will drain.",
            "Serverless functions often need an external pooler because instances multiply quickly.",
        ],
        "code": """async function withClient(pool, fn) {
  const client = await pool.connect();
  try {
    return await fn(client);
  } finally {
    client.release();
  }
}""",
        "language": "javascript",
        "misconception": "A bigger pool is not always faster; too many connections cause contention inside the database.",
        "fact": "PgBouncer is a widely used external connection pooler for PostgreSQL.",
        "sources": ["https://www.postgresql.org/docs/current/runtime-config-connection.html"],
        "tags": ["databases", "connection pooling", "postgresql", "scaling"],
    },
    # --- APIs -------------------------------------------------------------
    {
        "slug": "apis-http-status-codes-that-matter",
        "category": "APIs",
        "title": "HTTP Status Codes Every Developer Must Know",
        "hook": "Status codes are a contract: clients decide whether to retry, fix input, or log in based on them.",
        "points": [
            "2xx means success, with 201 for creation and 204 for no content.",
            "400 means bad input, 401 means unauthenticated, and 403 means unauthorized.",
            "404 hides whether a resource exists when revealing it would leak information.",
            "5xx means the server failed, so clients may retry with backoff.",
        ],
        "code": """function respond(res, user) {
  if (!user) {
    return res.status(404).json({ error: "user not found" });
  }
  return res.status(200).json(user);
}""",
        "language": "javascript",
        "misconception": "Returning 200 with an error object in the body breaks clients, caches, and monitoring.",
        "fact": "HTTP status codes are grouped into five classes by their first digit.",
        "sources": ["https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Status"],
        "tags": ["apis", "http", "status codes", "rest"],
    },
    {
        "slug": "apis-versioning-without-breaking-clients",
        "category": "APIs",
        "title": "API Versioning Without Breaking Clients",
        "hook": "Adding fields is safe, removing them is not, and versioning strategy decides how you evolve.",
        "points": [
            "Additive changes such as new optional fields rarely break existing clients.",
            "Removing or renaming fields and changing types are breaking changes.",
            "URL versioning is explicit and easy to route, while header versioning keeps URLs clean.",
            "Deprecate with notice and usage metrics before removing an old version.",
        ],
        "code": """function serializeUserV2(user) {
  return {
    id: user.id,
    displayName: user.name,
    email: user.email,
    createdAt: user.createdAt.toISOString(),
  };
}""",
        "language": "javascript",
        "misconception": "Versioning does not excuse breaking changes inside a version clients already depend on.",
        "fact": "Semantic versioning communicates breaking changes through the major version number.",
        "sources": ["https://semver.org/", "https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Overview"],
        "tags": ["apis", "versioning", "rest", "backward compatibility"],
    },
    {
        "slug": "apis-graphql-vs-rest-tradeoffs",
        "category": "APIs",
        "title": "GraphQL vs REST: Choosing With Trade-offs",
        "hook": "REST models resources over HTTP, while GraphQL lets clients ask for exactly the fields they need.",
        "points": [
            "REST leans on HTTP caching, status codes, and simple tooling.",
            "GraphQL avoids over-fetching and under-fetching with a single typed schema.",
            "GraphQL shifts complexity to resolvers, query cost limits, and caching layers.",
            "Either style still needs authentication, authorization, and rate limiting.",
        ],
        "code": """const query = `query {
  user(id: 42) {
    name
    posts(first: 5) { title }
  }
}`;
console.log(query.includes("posts"));""",
        "language": "javascript",
        "misconception": "GraphQL does not automatically solve N+1 queries; resolvers still need batching.",
        "fact": "GraphQL was developed at Facebook and released as an open specification in 2015.",
        "sources": ["https://graphql.org/learn/", "https://developer.mozilla.org/en-US/docs/Glossary/REST"],
        "tags": ["apis", "graphql", "rest", "api design"],
    },
    {
        "slug": "apis-webhooks-signatures-retries",
        "category": "APIs",
        "title": "Webhooks: Verify, Acknowledge, Process Async",
        "hook": "A webhook is an untrusted HTTP request until you verify its signature and handle retries idempotently.",
        "points": [
            "Providers sign payloads so receivers can verify authenticity and integrity.",
            "Respond quickly with a 2xx status and process the event in a background job.",
            "Expect duplicate deliveries and deduplicate using the event ID.",
            "Events can arrive out of order, so fetch current state when order matters.",
        ],
        "code": """const crypto = require("node:crypto");
function isValid(secret, body, signature) {
  const expected = crypto.createHmac("sha256", secret)
    .update(body).digest("hex");
  const given = Buffer.from(signature), wanted = Buffer.from(expected);
  return given.length === wanted.length &&
    crypto.timingSafeEqual(given, wanted);
}""",
        "language": "javascript",
        "misconception": "Checking that a webhook came from a familiar IP range is not a substitute for signature verification.",
        "fact": "HMAC signatures let a receiver verify a message without the sender sharing a private key.",
        "sources": ["https://developer.mozilla.org/en-US/docs/Web/API/Webhooks_API"],
        "tags": ["apis", "webhooks", "signatures", "integrations"],
    },
    {
        "slug": "apis-openapi-contracts",
        "category": "APIs",
        "title": "OpenAPI: A Contract for Your HTTP API",
        "hook": "An OpenAPI document describes endpoints and schemas once, then generates docs, clients, and tests.",
        "points": [
            "Paths, operations, parameters, and responses are declared in one machine-readable file.",
            "Schemas define request and response shapes, including required fields and types.",
            "Generated clients stay in sync with the contract instead of drifting by hand.",
            "Contract tests catch when the implementation stops matching the document.",
        ],
        "code": """const openApiDoc = {
  openapi: "3.1.0",
  info: { title: "ScaleWithTech API", version: "1.0.0" },
  paths: { "/users/{id}": { get: {
    summary: "Get a user",
    responses: { 200: { description: "OK" } },
  } } },
};""",
        "language": "javascript",
        "misconception": "Writing docs after the API ships usually means they describe what you meant, not what you built.",
        "fact": "The OpenAPI Specification grew out of the Swagger project and is maintained by the OpenAPI Initiative.",
        "sources": ["https://spec.openapis.org/oas/latest.html"],
        "tags": ["apis", "openapi", "documentation", "contracts"],
    },
    # --- Security ---------------------------------------------------------
    {
        "slug": "security-xss-output-encoding",
        "category": "Security",
        "title": "XSS: Never Trust User Input in HTML",
        "hook": "Cross-site scripting happens when user data is rendered as code instead of text.",
        "points": [
            "Stored, reflected, and DOM-based XSS differ in where the payload lives and executes.",
            "Context-appropriate output encoding turns markup characters into harmless text.",
            "Frameworks like React escape interpolated values by default, but raw HTML APIs bypass that.",
            "A Content Security Policy adds defense in depth by restricting script sources.",
        ],
        "code": """function escapeHtml(text) {
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}
console.log(escapeHtml("<b>hi</b>"));""",
        "language": "javascript",
        "misconception": "Filtering the word script does not stop XSS; encoding output for its context does.",
        "fact": "OWASP maintains a cheat sheet dedicated to preventing cross-site scripting.",
        "sources": ["https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html", "https://developer.mozilla.org/en-US/docs/Web/Security/Attacks/XSS"],
        "tags": ["security", "xss", "owasp", "web security"],
    },
    {
        "slug": "security-sql-injection-parameterized-queries",
        "category": "Security",
        "title": "SQL Injection and Parameterized Queries",
        "hook": "Concatenating input into SQL lets attackers rewrite your query, while parameters keep data as data.",
        "points": [
            "Injection works when user input is parsed as SQL syntax instead of a value.",
            "Parameterized queries send the statement and values separately to the database.",
            "ORMs protect you only when you avoid raw string interpolation in queries.",
            "Least-privilege database accounts limit damage if an injection slips through.",
        ],
        "code": """async function findUser(db, email) {
  const result = await db.query(
    "SELECT id, name FROM users WHERE email = $1",
    [email]
  );
  return result.rows[0];
}""",
        "language": "javascript",
        "misconception": "Escaping quotes by hand is fragile compared with real parameter binding.",
        "fact": "Injection flaws have appeared in the OWASP Top 10 list of web application risks.",
        "sources": ["https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html"],
        "tags": ["security", "sql injection", "owasp", "databases"],
    },
    {
        "slug": "security-password-hashing-bcrypt-argon2",
        "category": "Security",
        "title": "Password Hashing: Slow on Purpose",
        "hook": "Passwords must be hashed with a slow, salted algorithm so a leaked database is hard to crack.",
        "points": [
            "Never store passwords in plain text or with reversible encryption.",
            "Argon2id and bcrypt are designed to be computationally expensive for attackers.",
            "A unique random salt per password defeats precomputed rainbow tables.",
            "Fast hashes such as SHA-256 are built for speed and are wrong for passwords.",
        ],
        "code": """const crypto = require("node:crypto");
function hashWithScrypt(password) {
  const salt = crypto.randomBytes(16);
  const hash = crypto.scryptSync(password, salt, 64);
  return salt.toString("hex") + ":" + hash.toString("hex");
}""",
        "language": "javascript",
        "misconception": "Hashing is not encryption; there is no key that turns a good password hash back into the password.",
        "fact": "Argon2 won the Password Hashing Competition and is recommended by OWASP for password storage.",
        "sources": ["https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html"],
        "tags": ["security", "password hashing", "argon2", "authentication"],
    },
    {
        "slug": "security-cors-explained",
        "category": "Security",
        "title": "CORS Explained Without the Confusion",
        "hook": "CORS is the browser asking a server which other origins may read its responses.",
        "points": [
            "The same-origin policy blocks pages from reading cross-origin responses by default.",
            "Servers opt in with Access-Control-Allow-Origin and related headers.",
            "Non-simple requests trigger a preflight OPTIONS request first.",
            "CORS is enforced by browsers, so it does not protect an API from non-browser clients.",
        ],
        "code": """function corsHeaders(origin) {
  const allowed = ["https://scalewithtech.example"];
  if (!allowed.includes(origin)) return {};
  return {
    "Access-Control-Allow-Origin": origin,
    "Vary": "Origin",
  };
}""",
        "language": "javascript",
        "misconception": "Allowing every origin with a wildcard is unsafe for credentialed requests and often unnecessary.",
        "fact": "CORS stands for Cross-Origin Resource Sharing and is defined in the Fetch standard.",
        "sources": ["https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/CORS"],
        "tags": ["security", "cors", "browsers", "http"],
    },
    {
        "slug": "security-jwt-vs-session-cookies",
        "category": "Security",
        "title": "JWTs vs Session Cookies: Pick Deliberately",
        "hook": "A JWT carries its claims with it, while a session cookie points at state the server controls.",
        "points": [
            "A signed JWT can be verified without a database lookup, which suits distributed systems.",
            "Revoking a JWT before expiry is hard without a denylist or short lifetimes.",
            "Server-side sessions are easy to revoke and keep sensitive data off the client.",
            "HttpOnly, Secure, and SameSite cookie flags reduce token theft and CSRF risk.",
        ],
        "code": """function sessionCookie(id) {
  return ["session=" + id, "HttpOnly", "Secure",
    "SameSite=Lax", "Path=/"].join("; ");
}""",
        "language": "javascript",
        "misconception": "A JWT payload is base64-encoded, not encrypted, so anyone can read its contents.",
        "fact": "JWT is defined by RFC 7519 and uses compact dot-separated encoded parts.",
        "sources": ["https://cheatsheetseries.owasp.org/cheatsheets/JSON_Web_Token_for_Java_Cheat_Sheet.html", "https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Cookies"],
        "tags": ["security", "jwt", "sessions", "cookies", "authentication"],
    },
    # --- Testing ----------------------------------------------------------
    {
        "slug": "testing-unit-integration-e2e-pyramid",
        "category": "Testing",
        "title": "Unit, Integration, and E2E Tests Compared",
        "hook": "Fast unit tests catch logic bugs, while a few end-to-end tests prove the whole flow works.",
        "points": [
            "Unit tests exercise one function or module in isolation and run in milliseconds.",
            "Integration tests verify that components work together, including real databases.",
            "End-to-end tests drive the app like a user and catch wiring failures.",
            "A healthy suite has many fast tests and few slow, brittle ones.",
        ],
        "code": """function add(a, b) { return a + b; }
console.assert(add(2, 3) === 5, "2 + 3 should be 5");
console.assert(add(-1, 1) === 0, "negatives should cancel");
console.log("unit checks passed");""",
        "language": "javascript",
        "misconception": "Only testing through the UI makes suites slow and failures hard to localize.",
        "fact": "The test pyramid metaphor was popularized in Mike Cohn's book Succeeding with Agile.",
        "sources": ["https://playwright.dev/docs/intro", "https://vitest.dev/guide/"],
        "tags": ["testing", "unit tests", "integration tests", "e2e"],
    },
    {
        "slug": "testing-mocks-stubs-and-fakes",
        "category": "Testing",
        "title": "Mocks, Stubs, and Fakes: Know the Difference",
        "hook": "Test doubles replace dependencies, but each kind answers a different question about behavior.",
        "points": [
            "A stub returns canned answers so the code under test can proceed.",
            "A mock also verifies that expected calls happened with expected arguments.",
            "A fake is a lightweight working implementation, such as an in-memory repository.",
            "Over-mocking couples tests to implementation details and makes refactoring painful.",
        ],
        "code": """function makeFakeMailer() {
  const sent = [];
  return {
    sent,
    async send(to, subject) { sent.push({ to, subject }); },
  };
}
const mailer = makeFakeMailer();""",
        "language": "javascript",
        "misconception": "Mocking everything proves the mocks agree with each other, not that the system works.",
        "fact": "The term test double comes from the idea of a stunt double standing in for a real dependency.",
        "sources": ["https://jestjs.io/docs/mock-functions", "https://vitest.dev/guide/mocking.html"],
        "tags": ["testing", "mocks", "stubs", "test doubles"],
    },
    {
        "slug": "testing-flaky-tests-causes",
        "category": "Testing",
        "title": "Why Tests Flake and How to Fix Them",
        "hook": "A flaky test passes and fails on the same code, usually because of time, order, or shared state.",
        "points": [
            "Real clocks, randomness, and network calls make outcomes nondeterministic.",
            "Tests that share mutable state fail depending on execution order.",
            "Waiting a fixed number of milliseconds races against slow machines.",
            "Quarantine flakes visibly and fix the root cause instead of retrying forever.",
        ],
        "code": """async function waitFor(check, timeoutMs) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    if (check()) return true;
    await new Promise(r => setTimeout(r, 25));
  }
  return false;
}""",
        "language": "javascript",
        "misconception": "Retrying a flaky test until it passes hides real race conditions in production code.",
        "fact": "Playwright's web-first assertions retry automatically until a condition holds or times out.",
        "sources": ["https://playwright.dev/docs/test-assertions", "https://playwright.dev/docs/best-practices"],
        "tags": ["testing", "flaky tests", "reliability", "ci"],
    },
    {
        "slug": "testing-test-driven-development-cycle",
        "category": "Testing",
        "title": "TDD: Red, Green, Refactor in Practice",
        "hook": "Writing the failing test first forces you to design the API before the implementation.",
        "points": [
            "Red means writing a small test that fails for the right reason.",
            "Green means writing the simplest code that makes the test pass.",
            "Refactor improves the design while the tests guard behavior.",
            "TDD works best for logic-heavy code with clear inputs and outputs.",
        ],
        "code": """function slugify(text) {
  return text.toLowerCase().trim().replace(/[^a-z0-9]+/g, "-");
}
console.assert(slugify("Hello World") === "hello-world");
console.log("slugify behaves as specified");""",
        "language": "javascript",
        "misconception": "TDD does not mean testing every line first; it means driving design with small examples.",
        "fact": "Kent Beck popularized test-driven development as part of Extreme Programming.",
        "sources": ["https://vitest.dev/guide/", "https://jestjs.io/docs/getting-started"],
        "tags": ["testing", "tdd", "refactoring", "design"],
    },
    {
        "slug": "testing-code-coverage-meaning",
        "category": "Testing",
        "title": "What Code Coverage Actually Tells You",
        "hook": "Coverage shows which lines ran during tests, not whether the assertions were any good.",
        "points": [
            "Line coverage counts executed lines, while branch coverage counts decision paths.",
            "Uncovered code is a useful signal for missing tests and dead code.",
            "High coverage with weak assertions can still miss real bugs.",
            "Chasing a percentage encourages trivial tests instead of valuable ones.",
        ],
        "code": """function discount(price, isMember) {
  if (isMember) return price * 0.9;
  return price;
}
console.assert(discount(100, true) === 90);
console.assert(discount(100, false) === 100);""",
        "language": "javascript",
        "misconception": "One hundred percent coverage does not mean the software is correct.",
        "fact": "Branch coverage is stricter than line coverage because both sides of a condition must run.",
        "sources": ["https://vitest.dev/guide/coverage.html", "https://jestjs.io/docs/configuration"],
        "tags": ["testing", "code coverage", "quality", "branches"],
    },
    # --- Browser & Performance ---------------------------------------------
    {
        "slug": "browser-rendering-pipeline-reflow",
        "category": "Browser & Performance",
        "title": "The Browser Rendering Pipeline, Step by Step",
        "hook": "Style, layout, paint, and composite decide whether your animation runs at a smooth frame rate.",
        "points": [
            "The browser parses HTML and CSS into the DOM and CSSOM trees.",
            "Layout computes geometry, paint fills pixels, and compositing assembles layers.",
            "Reading layout properties after writing styles can force synchronous reflow.",
            "Animating transform and opacity usually avoids layout and paint work.",
        ],
        "code": """const box = document.querySelector(".box");
requestAnimationFrame(() => {
  box.style.transform = "translateX(120px)";
  box.style.opacity = "1";
});""",
        "language": "javascript",
        "misconception": "Changing top and left in an animation is as cheap as transform; it usually triggers layout instead.",
        "fact": "Browsers typically aim to produce a new frame about every 16.7 milliseconds on a 60 Hz display.",
        "sources": ["https://developer.mozilla.org/en-US/docs/Web/Performance/Guides/How_browsers_work", "https://web.dev/articles/rendering-performance"],
        "tags": ["browser", "rendering", "performance", "reflow"],
    },
    {
        "slug": "browser-core-web-vitals-lcp-cls-inp",
        "category": "Browser & Performance",
        "title": "Core Web Vitals: LCP, CLS, and INP",
        "hook": "Google measures loading, visual stability, and responsiveness with three field metrics.",
        "points": [
            "Largest Contentful Paint tracks when the main content becomes visible.",
            "Cumulative Layout Shift penalizes content that jumps around while loading.",
            "Interaction to Next Paint measures how quickly the page responds to input.",
            "Reserving space for images and embeds prevents most layout shift.",
        ],
        "code": """const img = document.createElement("img");
img.src = "/hero.jpg";
img.width = 1200;
img.height = 630;
img.alt = "ScaleWithTech banner";
document.body.append(img);""",
        "language": "javascript",
        "misconception": "Lab scores on your fast laptop do not replace real-user field measurements.",
        "fact": "INP replaced First Input Delay as a Core Web Vital in March 2024.",
        "sources": ["https://web.dev/articles/vitals", "https://developer.mozilla.org/en-US/docs/Web/Performance/Guides/Performance_metrics"],
        "tags": ["browser", "core web vitals", "performance", "seo"],
    },
    {
        "slug": "browser-lazy-loading-images",
        "category": "Browser & Performance",
        "title": "Lazy Loading Images the Right Way",
        "hook": "Deferring off-screen images saves bandwidth, but lazy-loading the hero image hurts your LCP.",
        "points": [
            "The loading lazy attribute defers off-screen images until they near the viewport.",
            "Above-the-fold images should load eagerly because they often define LCP.",
            "Width and height attributes reserve space and prevent layout shift.",
            "Responsive srcset lets browsers download an appropriately sized image.",
        ],
        "code": """const gallery = document.querySelectorAll("img[data-src]");
const io = new IntersectionObserver(entries => {
  for (const entry of entries) {
    if (entry.isIntersecting) entry.target.src = entry.target.dataset.src;
  }
});
gallery.forEach(img => io.observe(img));""",
        "language": "javascript",
        "misconception": "Lazy-loading every image, including the largest one, delays the content users came for.",
        "fact": "Native lazy loading for images and iframes is supported across modern browsers.",
        "sources": ["https://developer.mozilla.org/en-US/docs/Web/Performance/Guides/Lazy_loading"],
        "tags": ["browser", "lazy loading", "images", "performance"],
    },
    {
        "slug": "browser-code-splitting-bundle-size",
        "category": "Browser & Performance",
        "title": "Code Splitting: Ship Less JavaScript Up Front",
        "hook": "Every kilobyte of JavaScript must be downloaded, parsed, and executed before it can help the user.",
        "points": [
            "Dynamic import splits code into chunks loaded only when needed.",
            "Route-based splitting matches chunks to pages users actually visit.",
            "Tree shaking removes unused exports when modules are statically analyzable.",
            "Bundle analyzers reveal which dependencies dominate your payload.",
        ],
        "code": """async function openEditor() {
  const { createEditor } = await import("./editor.js");
  return createEditor(document.querySelector("#editor"));
}
document.querySelector("#edit")
  .addEventListener("click", openEditor);""",
        "language": "javascript",
        "misconception": "Minification alone does not fix shipping an entire app to render one page.",
        "fact": "Dynamic import is part of the ECMAScript standard and returns a promise for the module.",
        "sources": ["https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Operators/import", "https://web.dev/articles/reduce-javascript-payloads-with-code-splitting"],
        "tags": ["browser", "code splitting", "bundles", "performance"],
    },
    {
        "slug": "browser-debounce-vs-throttle",
        "category": "Browser & Performance",
        "title": "Debounce vs Throttle, Finally Clear",
        "hook": "Debounce waits for quiet, throttle enforces a steady rate, and picking wrong feels broken.",
        "points": [
            "Debouncing delays execution until calls stop for a chosen interval.",
            "Throttling runs a function at most once per interval during continuous calls.",
            "Search inputs usually want debounce so only the final query is sent.",
            "Scroll and resize handlers usually want throttle or requestAnimationFrame.",
        ],
        "code": """function debounce(fn, wait) {
  let timer;
  return function (...args) {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), wait);
  };
}
const onSearch = debounce(q => console.log(q), 300);""",
        "language": "javascript",
        "misconception": "Debounce and throttle are interchangeable; they produce very different timing behavior.",
        "fact": "Both patterns exist to limit how often expensive handlers run during rapid events.",
        "sources": ["https://developer.mozilla.org/en-US/docs/Web/API/Window/setTimeout"],
        "tags": ["browser", "debounce", "throttle", "events"],
    },
    # --- DevOps & Cloud -----------------------------------------------------
    {
        "slug": "devops-ci-cd-pipelines",
        "category": "DevOps & Cloud",
        "title": "CI/CD Pipelines: Automate the Path to Production",
        "hook": "Continuous integration checks every change, and continuous delivery makes releasing a non-event.",
        "points": [
            "CI builds and tests each commit so integration problems surface early.",
            "Pipelines should fail fast, running cheap checks before expensive ones.",
            "Artifacts built once are promoted through environments unchanged.",
            "Automated rollback and health checks limit the blast radius of a bad deploy.",
        ],
        "code": """name: ci
on: [push]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: npm ci && npm test""",
        "language": "bash",
        "misconception": "CI is not just running tests in the cloud; it is integrating changes frequently in small batches.",
        "fact": "GitHub Actions workflows are defined in YAML files inside the .github/workflows directory.",
        "sources": ["https://docs.github.com/en/actions/get-started/understand-github-actions"],
        "tags": ["devops", "ci cd", "github actions", "automation"],
    },
    {
        "slug": "devops-docker-images-containers",
        "category": "DevOps & Cloud",
        "title": "Docker Images vs Containers, Explained",
        "hook": "An image is the recipe and a container is the running instance, isolated but sharing the host kernel.",
        "points": [
            "Images are built in layers, and unchanged layers are reused from cache.",
            "Containers isolate processes, filesystems, and networking without a full virtual machine.",
            "Small base images and multi-stage builds shrink size and attack surface.",
            "Containers are ephemeral, so persistent data belongs in volumes or external services.",
        ],
        "code": """FROM node:22-alpine
WORKDIR /app
COPY package*.json ./
RUN npm ci --omit=dev
COPY . .
CMD ["node", "server.js"]""",
        "language": "bash",
        "misconception": "A container is not a virtual machine; it shares the host operating system kernel.",
        "fact": "Docker images are made of stacked read-only layers with a writable layer on top at runtime.",
        "sources": ["https://docs.docker.com/get-started/docker-concepts/the-basics/what-is-a-container/"],
        "tags": ["devops", "docker", "containers", "deployment"],
    },
    {
        "slug": "devops-kubernetes-pods-services",
        "category": "DevOps & Cloud",
        "title": "Kubernetes Pods, Deployments, and Services",
        "hook": "Pods run containers, Deployments keep the right number alive, and Services give them a stable address.",
        "points": [
            "A pod is the smallest deployable unit and groups containers that share networking.",
            "Deployments manage replicas and rolling updates with automatic rollback support.",
            "Services load-balance traffic across healthy pods behind one DNS name.",
            "Readiness probes decide when a pod should start receiving traffic.",
        ],
        "code": """kubectl get pods
kubectl describe deployment web
kubectl rollout status deployment/web
kubectl logs deployment/web --tail=50""",
        "language": "bash",
        "misconception": "Kubernetes does not make a badly designed app scalable; it orchestrates containers you provide.",
        "fact": "Kubernetes was originally developed at Google and is now maintained by the CNCF.",
        "sources": ["https://kubernetes.io/docs/concepts/workloads/pods/", "https://kubernetes.io/docs/concepts/services-networking/service/"],
        "tags": ["devops", "kubernetes", "containers", "cloud"],
    },
    {
        "slug": "devops-observability-logs-metrics-traces",
        "category": "DevOps & Cloud",
        "title": "Observability: Logs, Metrics, and Traces",
        "hook": "When production breaks at 3 a.m., logs, metrics, and traces tell you what, how much, and where.",
        "points": [
            "Structured logs record discrete events with searchable fields and request IDs.",
            "Metrics aggregate numbers over time for dashboards and alerts.",
            "Distributed traces follow one request across services and show where time went.",
            "Alert on user-facing symptoms such as error rate and latency, not every internal blip.",
        ],
        "code": """function logEvent(level, message, fields) {
  console.log(JSON.stringify({
    level, message, time: new Date().toISOString(), ...fields,
  }));
}
logEvent("info", "request done", { status: 200 });""",
        "language": "javascript",
        "misconception": "Monitoring tells you a system is broken, while observability helps you ask why.",
        "fact": "OpenTelemetry provides vendor-neutral APIs and SDKs for traces, metrics, and logs.",
        "sources": ["https://opentelemetry.io/docs/concepts/observability-primer/"],
        "tags": ["devops", "observability", "logging", "tracing"],
    },
    {
        "slug": "devops-infrastructure-as-code",
        "category": "DevOps & Cloud",
        "title": "Infrastructure as Code: Servers From Git",
        "hook": "Declaring infrastructure in version-controlled files makes environments reproducible and reviewable.",
        "points": [
            "Declarative tools compare desired state with reality and plan the difference.",
            "Code review applies to network and database changes, not just application code.",
            "State files track what exists, so protect and lock them carefully.",
            "Idempotent applies mean running the same plan twice changes nothing the second time.",
        ],
        "code": """terraform init
terraform plan -out=tfplan
terraform apply tfplan
terraform output""",
        "language": "bash",
        "misconception": "Clicking through a cloud console leaves no record of why infrastructure looks the way it does.",
        "fact": "Terraform uses a declarative configuration language and providers for many cloud platforms.",
        "sources": ["https://developer.hashicorp.com/terraform/intro"],
        "tags": ["devops", "terraform", "infrastructure as code", "cloud"],
    },
    # --- System Design ------------------------------------------------------
    {
        "slug": "system-design-load-balancing",
        "category": "System Design",
        "title": "Load Balancing: Spreading Traffic Fairly",
        "hook": "A load balancer turns many servers into one reliable endpoint and routes around failures.",
        "points": [
            "Round-robin, least-connections, and weighted algorithms suit different workloads.",
            "Health checks remove failing instances from rotation automatically.",
            "Stateless servers balance easily because any instance can serve any request.",
            "Layer 4 balancers route connections, while Layer 7 balancers inspect HTTP content.",
        ],
        "code": """const servers = ["a:3000", "b:3000", "c:3000"];
let next = 0;
function pickServer() {
  const server = servers[next % servers.length];
  next += 1;
  return server;
}""",
        "language": "javascript",
        "misconception": "A load balancer does not fix a slow database; it only distributes requests across app servers.",
        "fact": "DNS can also spread traffic, but resolvers cache answers, so it reacts slowly to failures.",
        "sources": ["https://docs.aws.amazon.com/elasticloadbalancing/latest/userguide/what-is-load-balancing.html"],
        "tags": ["system design", "load balancing", "scaling", "availability"],
    },
    {
        "slug": "system-design-cdn-edge-caching",
        "category": "System Design",
        "title": "CDNs: Serve Content From the Edge",
        "hook": "A CDN caches content near users, cutting latency and shielding your origin from traffic spikes.",
        "points": [
            "Edge locations store copies of static assets close to each user.",
            "Cache headers from the origin control how long edge copies stay fresh.",
            "Cache invalidation and versioned file names handle updated assets.",
            "Dynamic, personalized responses usually bypass the cache or use short TTLs.",
        ],
        "code": """function assetHeaders() {
  return {
    "Cache-Control": "public, max-age=31536000, immutable",
    "Content-Type": "text/javascript",
  };
}
console.log(assetHeaders()["Cache-Control"]);""",
        "language": "javascript",
        "misconception": "A CDN does not make uncacheable dynamic pages fast by magic; caching rules still decide.",
        "fact": "Content delivery networks place servers in many geographic locations called points of presence.",
        "sources": ["https://developer.mozilla.org/en-US/docs/Glossary/CDN", "https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Caching"],
        "tags": ["system design", "cdn", "caching", "latency"],
    },
    {
        "slug": "system-design-sharding-partitioning",
        "category": "System Design",
        "title": "Sharding: Splitting Data Across Databases",
        "hook": "When one database cannot hold or serve your data, sharding splits it by a key across many.",
        "points": [
            "The shard key decides which node stores each row and how evenly load spreads.",
            "A poor shard key creates hot partitions that overload a single node.",
            "Cross-shard joins and transactions become expensive or impossible.",
            "Partitioning within one database is a simpler first step than full sharding.",
        ],
        "code": """function shardFor(userId, shardCount) {
  let hash = 0;
  for (const ch of String(userId)) {
    hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;
  }
  return hash % shardCount;
}""",
        "language": "javascript",
        "misconception": "Sharding is a last resort after indexing, caching, and vertical scaling stop being enough.",
        "fact": "PostgreSQL supports declarative table partitioning by range, list, and hash.",
        "sources": ["https://www.postgresql.org/docs/current/ddl-partitioning.html"],
        "tags": ["system design", "sharding", "partitioning", "databases"],
    },
    {
        "slug": "system-design-cap-theorem-tradeoffs",
        "category": "System Design",
        "title": "CAP Theorem: Consistency vs Availability",
        "hook": "During a network partition, a distributed system must choose between consistent answers and always answering.",
        "points": [
            "CAP applies when a network partition prevents nodes from communicating.",
            "Consistency in CAP means every read sees the latest write or an error.",
            "Availability means every request gets a non-error response, possibly stale.",
            "Most systems tune this per operation rather than choosing once globally.",
        ],
        "code": """function readPolicy(operation) {
  if (operation === "bank-balance") return "strong-consistency";
  if (operation === "like-count") return "eventual-consistency";
  return "read-your-writes";
}
console.log(readPolicy("like-count"));""",
        "language": "javascript",
        "misconception": "CAP does not say you must permanently give up one property; the choice bites during partitions.",
        "fact": "Eric Brewer presented the CAP conjecture in 2000, and it was later proved formally.",
        "sources": ["https://www.postgresql.org/docs/current/high-availability.html"],
        "tags": ["system design", "cap theorem", "consistency", "distributed systems"],
    },
    {
        "slug": "system-design-designing-url-shortener",
        "category": "System Design",
        "title": "Design a URL Shortener, Step by Step",
        "hook": "A URL shortener is a small system that teaches hashing, storage, redirects, and scale.",
        "points": [
            "Generate a short unique code, then map it to the original URL in a database.",
            "Redirects can use 301 for permanence or 302 when you want click analytics.",
            "Reads vastly outnumber writes, so caching hot links pays off quickly.",
            "Guard against abuse with rate limits, expiry, and malicious-link checks.",
        ],
        "code": """const ALPHABET = "abcdefghijklmnopqrstuvwxyz0123456789";
function encode(id) {
  let code = "", n = id;
  do {
    code = ALPHABET[n % 36] + code;
    n = Math.floor(n / 36);
  } while (n > 0); return code;
}""",
        "language": "javascript",
        "misconception": "Random short codes collide eventually, so uniqueness must be enforced by the database.",
        "fact": "Base62 encoding uses digits and both letter cases to keep codes short and URL-safe.",
        "sources": ["https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Status/301", "https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Status/302"],
        "tags": ["system design", "url shortener", "interviews", "caching"],
    },
    {
        "slug": "system-design-consistent-hashing",
        "category": "System Design",
        "title": "Consistent Hashing: Scaling Without Remapping All",
        "hook": "Consistent hashing places nodes and keys on a ring, so adding a server moves only a small slice of keys.",
        "points": [
            "Hash each node and each key onto the same ring, and assign a key to the next node clockwise.",
            "Adding or removing a node remaps only the keys in its arc, not the whole keyspace like modulo hashing.",
            "Virtual nodes give each physical server many ring positions, smoothing load across uneven hardware.",
            "Replication walks further around the ring to place copies on distinct physical nodes.",
        ],
        "code": """function owner(ring, keyHash) {
  const sorted = [...ring].sort((a, b) => a.token - b.token);
  const hit = sorted.find(node => node.token >= keyHash);
  return (hit || sorted[0]).id;
}
console.log(owner([{ token: 10, id: "a" }, { token: 80, id: "b" }], 42));""",
        "language": "javascript",
        "misconception": "Consistent hashing does not eliminate data movement; it minimizes it when cluster membership changes.",
        "fact": "Amazon's Dynamo paper popularized consistent hashing with virtual nodes for partitioned storage.",
        "sources": ["https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf"],
        "tags": ["system design", "consistent hashing", "sharding", "distributed systems"],
    },
    {
        "slug": "system-design-saga-outbox-pattern",
        "category": "System Design",
        "title": "Saga and Outbox: Transactions Across Services",
        "hook": "When one business operation spans services, sagas coordinate local transactions and the outbox guarantees events are not lost.",
        "points": [
            "A saga breaks a distributed transaction into local steps, each with a compensating action to undo it.",
            "Choreographed sagas react to events, while orchestrated sagas use a coordinator to direct each step.",
            "The transactional outbox writes the event in the same database transaction as the state change.",
            "A relay publishes outbox rows at least once, so consumers must deduplicate with idempotency keys.",
        ],
        "code": """async function createOrder(db, order) {
  await db.transaction(async tx => {
    await tx.insert("orders", order);
    await tx.insert("outbox", { type: "OrderCreated", orderId: order.id });
  });
}""",
        "language": "javascript",
        "misconception": "Publishing an event after committing the database change is not atomic; a crash between them loses the event.",
        "fact": "Sagas were described in a 1987 paper as a way to manage long-lived transactions without holding locks.",
        "sources": ["https://microservices.io/patterns/data/saga.html", "https://microservices.io/patterns/data/transactional-outbox.html"],
        "tags": ["system design", "saga pattern", "outbox pattern", "microservices"],
    },
    {
        "slug": "system-design-rate-limiting-load-balancing",
        "category": "System Design",
        "title": "Rate Limiting and Load Balancing at Scale",
        "hook": "Load balancers spread traffic across healthy servers, and rate limiters decide how much traffic each client may send at all.",
        "points": [
            "Load balancers route by round robin, least connections, or hashing, and eject servers that fail health checks.",
            "Layer 4 balancing forwards connections fast, while layer 7 can route by path, header, or cookie.",
            "Distributed rate limits need shared state, typically counters in Redis updated atomically per client key.",
            "Token bucket limits allow short bursts while enforcing a steady average rate, returning 429 when empty.",
        ],
        "code": """function takeToken(bucket, now, ratePerSec, capacity) {
  const refill = ((now - bucket.updated) / 1000) * ratePerSec;
  bucket.tokens = Math.min(capacity, bucket.tokens + refill);
  bucket.updated = now;
  if (bucket.tokens < 1) return false;
  bucket.tokens -= 1;
  return true;
}""",
        "language": "javascript",
        "misconception": "Rate limiting per server instance multiplies the real limit by the instance count unless counters are shared.",
        "fact": "HTTP 429 responses can carry a Retry-After header telling clients when to try again.",
        "sources": ["https://docs.nginx.com/nginx/admin-guide/load-balancer/http-load-balancer/", "https://developers.cloudflare.com/waf/rate-limiting-rules/"],
        "tags": ["system design", "rate limiting", "load balancing", "scaling"],
    },
    # --- AI Engineering -----------------------------------------------------
    {
        "slug": "ai-llm-tokens-context-window",
        "category": "AI Engineering",
        "title": "Tokens and Context Windows, Explained",
        "hook": "Language models read tokens, not words, and the context window caps how many they can consider at once.",
        "points": [
            "Tokenizers split text into sub-word pieces, so rare words use more tokens.",
            "Input and output tokens share the model's context window budget.",
            "Longer contexts cost more and can dilute attention on the key details.",
            "Counting tokens before a request prevents truncation and surprise bills.",
        ],
        "code": """function roughTokenEstimate(text) {
  // A rough heuristic only; real tokenizers split sub-words.
  return Math.ceil(text.length / 4);
}
console.log(roughTokenEstimate("ScaleWithTech teaches JavaScript"));""",
        "language": "javascript",
        "misconception": "One token is not one word, and token counts differ between models and languages.",
        "fact": "Modern LLM tokenizers commonly use byte-pair encoding to build their vocabularies.",
        "sources": ["https://platform.openai.com/docs/concepts/tokens"],
        "tags": ["ai engineering", "llm", "tokens", "context window"],
    },
    {
        "slug": "ai-rag-retrieval-augmented-generation",
        "category": "AI Engineering",
        "title": "RAG: Grounding LLMs in Your Own Data",
        "hook": "Retrieval-augmented generation fetches relevant documents first, then asks the model to answer from them.",
        "points": [
            "Documents are chunked, embedded, and stored in a searchable index.",
            "At query time, the most relevant chunks are retrieved and added to the prompt.",
            "Grounding answers in retrieved text reduces made-up facts and enables citations.",
            "Chunk size, overlap, and retrieval quality matter as much as the model choice.",
        ],
        "code": """async function answerWithContext(question, search, llm) {
  const chunks = await search(question, { topK: 5 });
  const context = chunks.map(c => c.text).join("\\n\\n");
  return llm("Answer using only this context:\\n" + context +
    "\\n\\nQuestion: " + question);
}""",
        "language": "javascript",
        "misconception": "RAG does not fine-tune the model; it supplies knowledge at inference time through the prompt.",
        "fact": "The term retrieval-augmented generation comes from a 2020 research paper by Meta AI researchers.",
        "sources": ["https://platform.openai.com/docs/guides/embeddings", "https://huggingface.co/docs/transformers/model_doc/rag"],
        "tags": ["ai engineering", "rag", "embeddings", "llm"],
    },
    {
        "slug": "ai-embeddings-vector-search",
        "category": "AI Engineering",
        "title": "Embeddings: Search by Meaning, Not Keywords",
        "hook": "Embeddings turn text into vectors where similar meanings sit close together in space.",
        "points": [
            "An embedding model maps text to a list of numbers capturing semantic features.",
            "Cosine similarity measures the angle between two vectors to rank relevance.",
            "Vector indexes make nearest-neighbor search fast over millions of items.",
            "Embeddings power semantic search, recommendations, clustering, and RAG retrieval.",
        ],
        "code": """function cosineSimilarity(a, b) {
  let dot = 0, normA = 0, normB = 0;
  for (let i = 0; i < a.length; i++) {
    dot += a[i] * b[i];
    normA += a[i] * a[i]; normB += b[i] * b[i];
  }
  return dot / (Math.sqrt(normA) * Math.sqrt(normB));
}""",
        "language": "javascript",
        "misconception": "Embeddings capture similarity, not truth, so retrieved text can still be wrong.",
        "fact": "PostgreSQL can store and search vectors with the open-source pgvector extension.",
        "sources": ["https://platform.openai.com/docs/guides/embeddings"],
        "tags": ["ai engineering", "embeddings", "vector search", "semantic search"],
    },
    {
        "slug": "ai-structured-output-json-schema",
        "category": "AI Engineering",
        "title": "Structured Outputs: Reliable JSON From LLMs",
        "hook": "Asking nicely for JSON fails sometimes; constraining output with a schema makes it dependable.",
        "points": [
            "A JSON schema describes required fields, types, and allowed values.",
            "Structured output modes constrain generation to match the schema.",
            "Validate the result anyway before trusting it in business logic.",
            "Keep schemas small and explicit so the model can fill them accurately.",
        ],
        "code": """const schema = {
  type: "object",
  properties: { title: { type: "string" },
    difficulty: { enum: ["beginner", "intermediate", "advanced"] } },
  required: ["title", "difficulty"],
};
console.log(schema.required.length);""",
        "language": "javascript",
        "misconception": "Valid JSON shape does not guarantee the values inside are factually correct.",
        "fact": "JSON Schema is an open specification for describing and validating JSON documents.",
        "sources": ["https://platform.openai.com/docs/guides/structured-outputs", "https://json-schema.org/overview/what-is-jsonschema"],
        "tags": ["ai engineering", "structured output", "json schema", "llm"],
    },
    {
        "slug": "ai-evaluating-llm-applications",
        "category": "AI Engineering",
        "title": "Evaluating LLM Apps Beyond Vibes",
        "hook": "Without an eval set, every prompt change is a gamble on whether quality went up or down.",
        "points": [
            "Build a dataset of representative inputs with expected behavior.",
            "Score outputs with exact checks, rubrics, or a judge model where suitable.",
            "Track quality, latency, and cost together before shipping a change.",
            "Add every production failure to the eval set so it cannot regress silently.",
        ],
        "code": """function passRate(results) {
  const passed = results.filter(r => r.pass).length;
  return results.length ? passed / results.length : 0;
}
console.log(passRate([{ pass: true }, { pass: false }]));""",
        "language": "javascript",
        "misconception": "Trying three prompts by hand is not evaluation; small samples hide regressions.",
        "fact": "OpenAI provides an evals framework and datasets for testing model behavior systematically.",
        "sources": ["https://platform.openai.com/docs/guides/evals"],
        "tags": ["ai engineering", "evals", "llm", "quality"],
    },
    # --- Career -------------------------------------------------------------
    {
        "slug": "career-giving-code-review-feedback",
        "category": "Career",
        "title": "Code Reviews That Help Instead of Hurt",
        "hook": "Great reviews catch bugs and teach, without turning every pull request into a battle.",
        "points": [
            "Comment on the code, not the person, and explain the why behind requests.",
            "Separate blocking issues from optional suggestions with clear labels.",
            "Small pull requests get faster, deeper reviews than giant ones.",
            "Approve when the change is good enough, not when it matches your personal style.",
        ],
        "code": """const reviewChecklist = [
  "correctness",
  "tests",
  "readability",
  "security",
  "performance",
];
console.log(reviewChecklist.join(" -> "));""",
        "language": "javascript",
        "misconception": "A review full of style nitpicks teaches authors to dread reviews, not to write better code.",
        "fact": "GitHub pull requests support suggested changes that authors can apply in one click.",
        "sources": ["https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/reviewing-changes-in-pull-requests/about-pull-request-reviews"],
        "tags": ["career", "code review", "teamwork", "communication"],
    },
    {
        "slug": "career-technical-communication-writing",
        "category": "Career",
        "title": "Technical Writing That Gets Decisions Made",
        "hook": "Clear writing scales your influence further than any meeting you can attend.",
        "points": [
            "Lead with the conclusion, then give the evidence and trade-offs.",
            "Name the audience and the decision you need from them up front.",
            "Short paragraphs, headings, and examples beat walls of text.",
            "Design docs record context so future teammates understand why, not just what.",
        ],
        "code": """const docOutline = {
  problem: "What is broken and for whom?",
  options: ["Option A with trade-offs", "Option B with trade-offs"],
  decision: "What we chose and why",
  risks: "What could still go wrong",
};
console.log(Object.keys(docOutline));""",
        "language": "javascript",
        "misconception": "Writing more is not communicating better; busy readers reward brevity and structure.",
        "fact": "Amazon is well known for using written narratives instead of slide decks in some meetings.",
        "sources": ["https://docs.github.com/en/get-started/writing-on-github/getting-started-with-writing-and-formatting-on-github/about-writing-and-formatting-on-github"],
        "tags": ["career", "technical writing", "communication", "design docs"],
    },
    {
        "slug": "career-portfolio-projects-that-stand-out",
        "category": "Career",
        "title": "Portfolio Projects That Actually Stand Out",
        "hook": "One finished, deployed project with a great README beats ten half-built tutorial clones.",
        "points": [
            "Solve a real problem you understand instead of cloning a famous app.",
            "Deploy it, write a clear README, and show screenshots or a short demo.",
            "Explain your technical decisions and trade-offs in the repository.",
            "Tests, CI, and clean commit history signal professional habits.",
        ],
        "code": """const project = {
  problem: "Track study streaks for coding practice",
  stack: ["JavaScript", "Node.js", "PostgreSQL"],
  deployed: true,
  hasTests: true,
};
console.log(project.problem);""",
        "language": "javascript",
        "misconception": "Recruiters rarely read every line of code; presentation and clarity carry the first impression.",
        "fact": "GitHub profile READMEs let developers introduce themselves directly on their profile page.",
        "sources": ["https://docs.github.com/en/account-and-profile/how-tos/profile-customization/managing-your-profile-readme"],
        "tags": ["career", "portfolio", "projects", "github"],
    },
    {
        "slug": "career-debugging-methodically",
        "category": "Career",
        "title": "Debugging Methodically Instead of Guessing",
        "hook": "Reproduce, isolate, hypothesize, and verify beats randomly changing code until the bug hides.",
        "points": [
            "Reproduce the bug reliably before changing anything.",
            "Shrink the failing case until only the essential trigger remains.",
            "Form one hypothesis at a time and test it with logs or a debugger.",
            "Add a regression test so the same bug cannot quietly return.",
        ],
        "code": """function binarySearch(items, target) {
  let lo = 0, hi = items.length - 1;
  while (lo <= hi) {
    const mid = Math.floor((lo + hi) / 2);
    if (items[mid] === target) return mid;
    if (items[mid] < target) lo = mid + 1; else hi = mid - 1;
  } return -1;
}""",
        "language": "javascript",
        "misconception": "Adding console logs everywhere is not a strategy; targeted questions find bugs faster.",
        "fact": "The term debugging predates computers, but Grace Hopper's team famously logged a real moth in 1947.",
        "sources": ["https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Statements/debugger"],
        "tags": ["career", "debugging", "problem solving", "developer skills"],
    },
    {
        "slug": "career-learning-in-public",
        "category": "Career",
        "title": "Learning in Public as a Developer",
        "hook": "Sharing what you learn builds proof of work, sharpens understanding, and attracts opportunities.",
        "points": [
            "Teach one small concept at a time instead of waiting to feel like an expert.",
            "Write for your past self, who needed exactly this explanation.",
            "Consistency over months matters more than one viral post.",
            "Link your posts, code, and demos so people can verify your skills.",
        ],
        "code": """const weeklyPlan = [
  "learn one concept",
  "build a tiny demo",
  "publish a short explanation",
  "review what confused readers",
];
console.log(weeklyPlan.length + " steps, repeated weekly");""",
        "language": "javascript",
        "misconception": "You do not need to be an expert to teach; being one step ahead is often the clearest viewpoint.",
        "fact": "Explaining a topic to others is a well-known study technique sometimes called the Feynman technique.",
        "sources": ["https://docs.github.com/en/get-started/start-your-journey/hello-world"],
        "tags": ["career", "learning in public", "content creation", "growth"],
    },
    # --- Tech Facts -----------------------------------------------------------
    {
        "slug": "tech-facts-javascript-created-1995",
        "category": "Tech Facts",
        "title": "JavaScript Was Created in About Ten Days",
        "hook": "Brendan Eich built the first version of JavaScript in roughly ten days in 1995, and it now runs everywhere.",
        "points": [
            "JavaScript was created at Netscape in 1995 for adding interactivity to web pages.",
            "JavaScript was first called Mocha, then LiveScript, before its final name.",
            "Despite the name, JavaScript is a different language from Java.",
            "ECMAScript is the standard that defines the language JavaScript implements.",
        ],
        "code": """const language = {
  name: "JavaScript",
  created: 1995,
  creator: "Brendan Eich",
  standard: "ECMAScript",
};
console.log(language.name + " since " + language.created);""",
        "language": "javascript",
        "misconception": "JavaScript and Java are related languages; they mainly share part of a name for marketing reasons.",
        "fact": "JavaScript was created in 1995 at Netscape Communications.",
        "sources": ["https://developer.mozilla.org/en-US/docs/Web/JavaScript", "https://ecma-international.org/publications-and-standards/standards/ecma-262/"],
        "tags": ["tech facts", "javascript", "history", "ecmascript"],
    },
    {
        "slug": "tech-facts-http-versions-evolution",
        "category": "Tech Facts",
        "title": "HTTP/1.1, HTTP/2, and HTTP/3 Compared",
        "hook": "Each HTTP version attacked the same enemy, latency, with multiplexing and finally a new transport.",
        "points": [
            "HTTP/1.1 reuses connections but still processes requests largely in order per connection.",
            "HTTP/2 multiplexes many streams over one TCP connection with header compression.",
            "HTTP/3 runs over QUIC on UDP, so one lost packet stalls only its own stream.",
            "The semantics of methods and status codes stay the same across versions.",
        ],
        "code": """const versions = [
  { name: "HTTP/1.1", transport: "TCP" },
  { name: "HTTP/2", transport: "TCP" },
  { name: "HTTP/3", transport: "QUIC over UDP" },
];
console.log(versions.map(v => v.name).join(", "));""",
        "language": "javascript",
        "misconception": "HTTP/3 is not just HTTP/2 with encryption; it replaces TCP with the QUIC transport.",
        "fact": "HTTP was invented by Tim Berners-Lee at CERN alongside the World Wide Web.",
        "sources": ["https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Evolution_of_HTTP"],
        "tags": ["tech facts", "http", "http3", "web history"],
    },
    {
        "slug": "tech-facts-how-dns-works",
        "category": "Tech Facts",
        "title": "How DNS Turns Names Into Addresses",
        "hook": "Every visit to a website starts with DNS translating a human name into a machine address.",
        "points": [
            "Resolvers query root, top-level domain, and authoritative servers in sequence.",
            "A records map names to IPv4 addresses and AAAA records to IPv6 addresses.",
            "TTL values tell caches how long they may reuse an answer.",
            "CNAME records alias one name to another, which is common for hosted services.",
        ],
        "code": """const dns = require("node:dns").promises;
async function lookup(host) {
  const records = await dns.lookup(host, { all: true });
  return records.map(r => r.address);
}
lookup("example.com").then(console.log);""",
        "language": "javascript",
        "misconception": "DNS is not a single server; it is a distributed hierarchy of servers worldwide.",
        "fact": "The Domain Name System was designed by Paul Mockapetris in the early 1980s.",
        "sources": ["https://developer.mozilla.org/en-US/docs/Web/Performance/Guides/How_browsers_work", "https://nodejs.org/api/dns.html"],
        "tags": ["tech facts", "dns", "internet", "networking"],
    },
    {
        "slug": "tech-facts-git-distributed-version-control",
        "category": "Tech Facts",
        "title": "Git Is Distributed: Every Clone Is a Backup",
        "hook": "Unlike older central systems, every Git clone carries the full history of the project.",
        "points": [
            "Each clone contains the complete commit history, not just the latest files.",
            "Commits are identified by content hashes, so tampering is detectable.",
            "Branches are lightweight pointers, which makes branching and merging cheap.",
            "Git works offline for commits, history, and diffs until you push or pull.",
        ],
        "code": """git clone https://github.com/example/project.git
git switch -c feature/login
git add .
git commit -m "Add login form"
git push -u origin feature/login""",
        "language": "bash",
        "misconception": "Git and GitHub are the same thing; Git is the tool and GitHub is a hosting platform.",
        "fact": "Linus Torvalds created Git in 2005 to manage development of the Linux kernel.",
        "sources": ["https://git-scm.com/doc", "https://git-scm.com/book/en/v2/Getting-Started-About-Version-Control"],
        "tags": ["tech facts", "git", "version control", "history"],
    },
    {
        "slug": "tech-facts-unicode-and-utf8",
        "category": "Tech Facts",
        "title": "Unicode and UTF-8: How Text Is Encoded",
        "hook": "Unicode gives every character a number, and UTF-8 encodes those numbers in one to four bytes.",
        "points": [
            "Unicode assigns a code point to characters from the world's writing systems.",
            "UTF-8 encodes ASCII in one byte, keeping old ASCII text valid UTF-8.",
            "JavaScript strings are sequences of UTF-16 code units, so some emoji count as two.",
            "Grapheme clusters, not code units, match what users perceive as one character.",
        ],
        "code": """const text = "Hi";
console.log(text.length);
console.log(new TextEncoder().encode(text).length);
console.log("A".codePointAt(0));""",
        "language": "javascript",
        "misconception": "String length does not always equal the number of visible characters, especially with emoji.",
        "fact": "UTF-8 was designed by Ken Thompson and Rob Pike in 1992.",
        "sources": ["https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/String", "https://www.unicode.org/standard/standard.html"],
        "tags": ["tech facts", "unicode", "utf-8", "encoding"],
    },
    # --- Microfrontends -------------------------------------------------------
    {
        "slug": "microfrontends-architecture-team-boundaries",
        "category": "Microfrontends",
        "title": "Microfrontends: Split by Domain, Not by Component",
        "hook": "Microfrontends split a frontend by business domain so independent teams can build, test, and deploy their slice without waiting on each other.",
        "points": [
            "Each microfrontend owns a vertical slice of the product, such as checkout or search, end to end.",
            "A lightweight shell or container app composes the slices and owns global concerns like navigation.",
            "Boundaries should follow team and domain lines, not technical layers like shared buttons everywhere.",
            "Independent deployment is the payoff, so slices must not require lockstep releases to work together.",
        ],
        "code": """const routes = [
  { path: "/checkout", app: "checkout", entry: "https://cdn.example.com/checkout.js" },
  { path: "/search", app: "search", entry: "https://cdn.example.com/search.js" },
];
function appFor(path) {
  return routes.find(r => path.startsWith(r.path));
}""",
        "language": "javascript",
        "misconception": "Microfrontends are not just components in a monorepo; without independent deployment they add cost without the benefit.",
        "fact": "The term microfrontends extends microservices ideas to browser applications and was popularized by Thoughtworks' technology radar.",
        "sources": ["https://martinfowler.com/articles/micro-frontends.html"],
        "tags": ["microfrontends", "architecture", "frontend", "team boundaries"],
    },
    {
        "slug": "microfrontends-module-federation-shared-deps",
        "category": "Microfrontends",
        "title": "Module Federation: Sharing Code at Runtime",
        "hook": "Module Federation lets separately built apps load each other's modules in the browser and share one copy of React.",
        "points": [
            "A remote app exposes modules, and the host loads them at runtime from the remote's entry file.",
            "Shared dependencies such as React are negotiated so a single compatible copy loads for all apps.",
            "Marking a shared dependency as a singleton prevents duplicate framework instances breaking hooks and context.",
            "Version ranges must be compatible, or federation falls back to loading separate copies with warnings.",
        ],
        "code": """const { ModuleFederationPlugin } = require("webpack").container;
module.exports = {
  plugins: [new ModuleFederationPlugin({
    name: "checkout", filename: "remoteEntry.js",
    exposes: { "./CheckoutApp": "./src/CheckoutApp" },
    shared: { react: { singleton: true, requiredVersion: "^18.0.0" } },
  })],
};""",
        "language": "javascript",
        "misconception": "Module Federation is not an iframe; remotes run in the same page and share the DOM, globals, and CSS cascade.",
        "fact": "Module Federation was introduced with webpack 5 to enable runtime code sharing between builds.",
        "sources": ["https://webpack.js.org/concepts/module-federation/", "https://module-federation.io/"],
        "tags": ["microfrontends", "module federation", "webpack", "shared dependencies"],
    },
    {
        "slug": "microfrontends-runtime-composition-routing",
        "category": "Microfrontends",
        "title": "Composing Microfrontends: Mount, Route, Unmount",
        "hook": "Runtime composition mounts the right microfrontend for the current route and cleanly unmounts it when the user navigates away.",
        "points": [
            "Client-side composition loads a slice's JavaScript when its route becomes active, keeping the initial bundle small.",
            "Every slice needs mount and unmount lifecycle hooks so listeners, timers, and subscriptions are cleaned up.",
            "The shell owns top-level routing and passes the active path down; slices manage their internal routes.",
            "Server-side or edge composition can stitch HTML fragments together for faster first paint and SEO.",
        ],
        "code": """const apps = new Map();
async function activate(name, container) {
  const mod = await import(apps.get(name).entry);
  await mod.mount(container);
  return () => mod.unmount(container);
}
apps.set("search", { entry: "https://cdn.example.com/search.js" });""",
        "language": "javascript",
        "misconception": "Forgetting unmount cleanup leaks event listeners and intervals every time a user revisits a route.",
        "fact": "single-spa is a popular framework that orchestrates microfrontend lifecycles based on the current URL.",
        "sources": ["https://single-spa.js.org/docs/getting-started-overview", "https://martinfowler.com/articles/micro-frontends.html"],
        "tags": ["microfrontends", "composition", "routing", "single-spa"],
    },
    {
        "slug": "microfrontends-shared-state-communication",
        "category": "Microfrontends",
        "title": "Microfrontend Communication Without a Shared Store",
        "hook": "Microfrontends should talk through URLs, props, and events, not by reaching into one giant shared state tree.",
        "points": [
            "The URL is the most robust shared state: deep-linkable, bookmarkable, and owned by the shell router.",
            "Custom DOM events let one slice announce facts, such as cart updated, without importing another slice.",
            "Pass data down through mount props or attributes instead of sharing mutable global objects.",
            "A shared store couples release cycles, quietly turning independent slices back into a monolith.",
        ],
        "code": """function announceCartUpdated(count) {
  window.dispatchEvent(new CustomEvent("cart:updated", {
    detail: { count },
  }));
}
window.addEventListener("cart:updated", e => {
  document.querySelector("#cart-badge").textContent = e.detail.count;
});""",
        "language": "javascript",
        "misconception": "Sharing a Redux store across microfrontends feels convenient but couples every team to one state shape and release train.",
        "fact": "CustomEvent is a standard browser API for dispatching events with arbitrary detail payloads.",
        "sources": ["https://developer.mozilla.org/en-US/docs/Web/API/CustomEvent", "https://martinfowler.com/articles/micro-frontends.html"],
        "tags": ["microfrontends", "communication", "custom events", "state"],
    },
    {
        "slug": "microfrontends-design-system-versioning-contracts",
        "category": "Microfrontends",
        "title": "Design Systems and Contracts for Microfrontends",
        "hook": "A versioned design system plus contract tests keep independently deployed microfrontends looking and behaving like one product.",
        "points": [
            "Publish design system components as versioned packages so teams upgrade on their own schedule.",
            "Scope CSS with prefixes, shadow DOM, or CSS modules so one slice cannot restyle another by accident.",
            "Contract tests verify each slice still honors the mount props and events the shell expects.",
            "Treat breaking changes like API changes: version them, announce them, and support old versions during migration.",
        ],
        "code": """class PriceTag extends HTMLElement {
  connectedCallback() {
    const root = this.attachShadow({ mode: "open" });
    root.innerHTML = "<style>:host{font-weight:700}</style><slot></slot>";
  }
}
customElements.define("price-tag", PriceTag);""",
        "language": "javascript",
        "misconception": "Forcing every team onto the latest design system version immediately destroys the independence microfrontends promise.",
        "fact": "Web components, built on custom elements and shadow DOM, are framework-agnostic and natively supported by modern browsers.",
        "sources": ["https://developer.mozilla.org/en-US/docs/Web/API/Web_components", "https://martinfowler.com/articles/micro-frontends.html"],
        "tags": ["microfrontends", "design system", "web components", "contract testing"],
    },
    # --- Microservices --------------------------------------------------------
    {
        "slug": "microservices-service-boundaries-bounded-contexts",
        "category": "Microservices",
        "title": "Microservices: Draw Boundaries Around Domains",
        "hook": "Good microservice boundaries follow business capabilities, so one team can change and deploy a service without coordinating with everyone else.",
        "points": [
            "Domain-driven design's bounded contexts give each service a model and vocabulary it fully owns.",
            "Split by business capability such as billing or shipping, not by technical layer like controllers.",
            "Services should be independently deployable, with their own data, scaling, and release cadence.",
            "Start with a modular monolith when boundaries are unclear; extracting services later beats guessing wrong early.",
        ],
        "code": """const services = [
  { name: "orders", owns: ["order", "order_items"], team: "commerce" },
  { name: "billing", owns: ["invoice", "payment"], team: "payments" },
  { name: "shipping", owns: ["shipment", "label"], team: "logistics" },
];
console.log(services.map(s => s.name).join(", "));""",
        "language": "javascript",
        "misconception": "More services is not more scalable; every boundary adds network calls, failure modes, and operational overhead.",
        "fact": "The microservices style was popularized by a 2014 article by Martin Fowler and James Lewis.",
        "sources": ["https://martinfowler.com/articles/microservices.html", "https://learn.microsoft.com/en-us/azure/architecture/guide/architecture-styles/microservices"],
        "tags": ["microservices", "bounded contexts", "domain driven design", "architecture"],
    },
    {
        "slug": "microservices-database-per-service",
        "category": "Microservices",
        "title": "Database per Service: Own Your Data",
        "hook": "When services share one database, they share one fate; database per service keeps schemas and scaling independent.",
        "points": [
            "Each service owns its tables and exposes data only through its API or published events.",
            "Private schemas let a team refactor storage without breaking other services' queries.",
            "Cross-service joins disappear, replaced by API composition or read models fed by events.",
            "Polyglot persistence becomes possible: relational for orders, search indexes for catalog, cache for sessions.",
        ],
        "code": """async function orderSummary(orderId, clients) {
  const order = await clients.orders.getOrder(orderId);
  const [payment, shipment] = await Promise.all([
    clients.billing.getPayment(orderId),
    clients.shipping.getShipment(orderId),
  ]);
  return { order, payment, shipment };
}""",
        "language": "javascript",
        "misconception": "Sharing a database for convenience creates a distributed monolith that cannot deploy or scale independently.",
        "fact": "Database per service is a core pattern in microservices architecture because data ownership defines service autonomy.",
        "sources": ["https://microservices.io/patterns/data/database-per-service.html", "https://learn.microsoft.com/en-us/azure/architecture/guide/architecture-styles/microservices"],
        "tags": ["microservices", "database per service", "data ownership", "api composition"],
    },
    {
        "slug": "microservices-sync-vs-async-communication",
        "category": "Microservices",
        "title": "Sync vs Async Communication Between Services",
        "hook": "Synchronous calls are simple but couple availability; asynchronous events decouple services at the cost of eventual consistency.",
        "points": [
            "REST and gRPC request-response suits queries that need an immediate answer.",
            "Long synchronous call chains multiply latency and make every service's uptime your uptime.",
            "Publishing events to a broker lets consumers process at their own pace and survive producer outages.",
            "An API gateway gives clients one entry point for routing, authentication, and rate limiting.",
        ],
        "code": """async function placeOrder(broker, order) {
  await saveOrder(order);
  await broker.publish("orders", {
    type: "OrderPlaced", orderId: order.id, total: order.total,
  });
  return { orderId: order.id, status: "accepted" };
}""",
        "language": "javascript",
        "misconception": "Asynchronous messaging is not automatically reliable; without retries, deduplication, and dead-letter handling, events still get lost or doubled.",
        "fact": "gRPC uses Protocol Buffers and HTTP/2 for strongly typed, high-performance service-to-service calls.",
        "sources": ["https://grpc.io/docs/what-is-grpc/introduction/", "https://microservices.io/patterns/apigateway.html"],
        "tags": ["microservices", "event driven", "api gateway", "grpc"],
    },
    {
        "slug": "microservices-resilience-timeouts-circuit-breakers",
        "category": "Microservices",
        "title": "Microservice Resilience: Timeouts and Breakers",
        "hook": "In a distributed system, failures are normal, so every call needs a timeout, bounded retries, and a circuit breaker.",
        "points": [
            "Set a timeout on every network call; waiting forever turns one slow service into a system-wide outage.",
            "Retry only idempotent operations, with exponential backoff and jitter to avoid retry storms.",
            "A circuit breaker stops calling a failing dependency and fails fast until it recovers.",
            "Bulkheads isolate thread pools and connection pools so one dependency cannot exhaust all resources.",
        ],
        "code": """async function fetchWithTimeout(url, ms) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), ms);
  try {
    const res = await fetch(url, { signal: controller.signal });
    if (!res.ok) throw new Error("HTTP " + res.status);
    return await res.json();
  } finally { clearTimeout(timer); } }""",
        "language": "javascript",
        "misconception": "Retrying every failure immediately makes overload worse; retries are extra load aimed at a struggling service.",
        "fact": "The circuit breaker pattern for software was popularized by Michael Nygard's book Release It!",
        "sources": ["https://learn.microsoft.com/en-us/azure/architecture/patterns/circuit-breaker", "https://developer.mozilla.org/en-US/docs/Web/API/AbortController"],
        "tags": ["microservices", "resilience", "circuit breaker", "timeouts"],
    },
    {
        "slug": "microservices-observability-distributed-tracing",
        "category": "Microservices",
        "title": "Observability: Tracing Requests Across Services",
        "hook": "When one request crosses ten services, distributed tracing stitches its journey back into a single timeline.",
        "points": [
            "Propagate a correlation or trace ID through every hop, including queues and background jobs.",
            "Structured logs with service name, trace ID, and severity make cross-service search possible.",
            "Metrics track the golden signals: latency, traffic, errors, and saturation per service.",
            "OpenTelemetry standardizes traces, metrics, and logs so instrumentation survives vendor changes.",
        ],
        "code": """function logEvent(service, traceId, message) {
  console.log(JSON.stringify({
    ts: new Date().toISOString(),
    service, traceId, message,
  }));
}
logEvent("orders", "req-42", "order placed");""",
        "language": "javascript",
        "misconception": "Logging into each service separately is not observability if you cannot follow one request across all of them.",
        "fact": "OpenTelemetry is a CNCF project that provides vendor-neutral APIs and SDKs for telemetry data.",
        "sources": ["https://opentelemetry.io/docs/", "https://learn.microsoft.com/en-us/azure/architecture/guide/architecture-styles/microservices"],
        "tags": ["microservices", "observability", "distributed tracing", "opentelemetry"],
    },
]
