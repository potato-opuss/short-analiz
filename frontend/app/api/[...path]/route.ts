import type { NextRequest } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

/**
 * Tarayıcıdan gelen `/api/*` isteklerini FastAPI arka ucuna aktarır.
 *
 * Güvenlik notları:
 * - Yalnızca gerekli başlıklar iletilir (içerik türü, kabul, sağlayıcı anahtarı).
 * - Sağlayıcı anahtarı (`X-Provider-Key`) asla loglanmaz; istek gövdesi de loglanmaz.
 * - Gövde akış olarak aktarılır; büyük video yüklemeleri belleğe tamamen alınmaz.
 */

const FORWARDED_REQUEST_HEADERS = [
  "content-type",
  "accept",
  "x-provider-key",
] as const;

const FORWARDED_RESPONSE_HEADERS = [
  "content-type",
  "cache-control",
  "retry-after",
] as const;

function backendBaseUrl(): string {
  const raw = process.env.BACKEND_URL ?? "http://localhost:8000";
  return raw.replace(/\/+$/, "");
}

function buildUpstreamHeaders(request: NextRequest): Headers {
  const headers = new Headers();
  for (const name of FORWARDED_REQUEST_HEADERS) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  // Tarayıcıdan gelen çerezler veya yetkilendirme başlıkları arka uca gitmez.
  headers.set("accept-encoding", "identity");
  return headers;
}

function buildClientResponseHeaders(upstream: Response): Headers {
  const headers = new Headers();
  for (const name of FORWARDED_RESPONSE_HEADERS) {
    const value = upstream.headers.get(name);
    if (value) headers.set(name, value);
  }
  return headers;
}

function backendUnreachable(): Response {
  return Response.json(
    {
      error: {
        code: "backend_unreachable",
        title: "Analiz servisi çalışmıyor",
        message: "Arka uç servisine bağlanılamadı. Servislerin ayakta olduğundan emin ol.",
        hint: "Terminalde `docker compose up` komutunun çalıştığını kontrol edip tekrar dene.",
      },
    },
    { status: 502 },
  );
}

async function proxy(request: NextRequest, context: { params: Promise<{ path: string[] }> }): Promise<Response> {
  const { path } = await context.params;
  const upstreamUrl = `${backendBaseUrl()}/api/${path.map(encodeURIComponent).join("/")}${request.nextUrl.search}`;

  const method = request.method.toUpperCase();
  const hasBody = method !== "GET" && method !== "HEAD";

  const headers = buildUpstreamHeaders(request);

  let body: BodyInit | undefined;
  if (hasBody && request.body) {
    // Node fetch akış gövdesi için `duplex: "half"` ister.
    body = request.body as unknown as BodyInit;
  }

  const init: RequestInit & { duplex?: "half" } = {
    method,
    headers,
    body,
    cache: "no-store",
    redirect: "manual",
    signal: request.signal,
  };
  if (hasBody && request.body) {
    // Node fetch akış gövdesi için `duplex: "half"` ister.
    init.duplex = "half";
  }

  let upstream: Response;
  try {
    upstream = await fetch(upstreamUrl, init);
  } catch {
    return backendUnreachable();
  }

  const responseHeaders = buildClientResponseHeaders(upstream);
  if (upstream.headers.get("content-length")) {
    responseHeaders.set("content-length", upstream.headers.get("content-length") as string);
  }

  return new Response(upstream.body, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers: responseHeaders,
  });
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
export const OPTIONS = proxy;
