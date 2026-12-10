import { NextRequest } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const MAX_REQUEST_BYTES = 12 * 1024 * 1024;

async function relay(
  request: NextRequest,
  context: RouteContext<"/api/[[...path]]">,
) {
  const { path = [] } = await context.params;
  if (path.some((part) => !/^[a-zA-Z0-9_-]+$/.test(part))) {
    return Response.json({ detail: "Unknown API resource." }, { status: 404 });
  }

  const backend = process.env.FRONTEND_BACKEND_URL ?? "http://127.0.0.1:8000";
  const suffix =
    path.length === 1 && path[0] === "health"
      ? "/health"
      : "/api/" + path.join("/");
  const target = new URL(suffix, backend);
  target.search = request.nextUrl.search;
  const headers = new Headers();
  for (const name of [
    "authorization",
    "content-type",
    "accept",
    "idempotency-key",
  ]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }

  const limit = Number(request.headers.get("content-length"));
  if (limit > MAX_REQUEST_BYTES) {
    return Response.json(
      { detail: "The request exceeds the upload size limit." },
      { status: 413 },
    );
  }

  try {
    if (
      request.method !== "GET" &&
      request.method !== "HEAD" &&
      request.body &&
      limit <= 0
    ) {
      return Response.json(
        { detail: "A content length is required." },
        { status: 411 },
      );
    }
    const body =
      request.method === "GET" || request.method === "HEAD"
        ? undefined
        : await request.arrayBuffer();
    if (body && body.byteLength > MAX_REQUEST_BYTES) {
      return Response.json(
        { detail: "The request exceeds the upload size limit." },
        { status: 413 },
      );
    }
    const upstream = await fetch(target, {
      method: request.method,
      headers,
      body,
      cache: "no-store",
      redirect: "manual",
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(30000)]),
    });
    const responseHeaders = new Headers({ "Cache-Control": "no-store" });
    for (const name of [
      "content-type",
      "content-disposition",
      "retry-after",
      "x-request-id",
    ]) {
      const value = upstream.headers.get(name);
      if (value) responseHeaders.set(name, value);
    }
    return new Response(upstream.body, {
      status: upstream.status,
      headers: responseHeaders,
    });
  } catch {
    return Response.json(
      { detail: "The operations API is unavailable." },
      { status: 502 },
    );
  }
}

export { relay as GET, relay as POST, relay as PATCH, relay as DELETE };
