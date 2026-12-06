// Streams the agent's Server-Sent Events from the backend to the browser without buffering.
// Rewrites may buffer a streamed body; a route handler that pipes the body does not, and the
// browser still only talks to this origin, so the session cookie stays first-party (D-30).
const backend = process.env.BACKEND_URL ?? "http://localhost:8000";

// An agent turn with several tool calls can stream for over a minute. 300 s is the Vercel Hobby maximum.
export const maxDuration = 300;

export async function POST(req: Request): Promise<Response> {
  const upstream = await fetch(`${backend}/api/chat`, {
    method: "POST",
    headers: {
      "content-type": "application/json",
      cookie: req.headers.get("cookie") ?? "",
      "x-forwarded-for": req.headers.get("x-forwarded-for") ?? "",
    },
    body: await req.text(),
    signal: req.signal,
  });
  return new Response(upstream.body, {
    status: upstream.status,
    headers: {
      "content-type": upstream.headers.get("content-type") ?? "text/event-stream",
      "cache-control": "no-cache, no-transform",
      "x-accel-buffering": "no",
    },
  });
}
