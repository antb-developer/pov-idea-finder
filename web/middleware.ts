import { createServerClient } from "@supabase/ssr";
import { type NextRequest, NextResponse } from "next/server";

// Refreshes the sign-in session on every request and sends signed-out visitors to /login.
// The admin-email check happens on the server in every page and action (lib/auth.ts).
export async function middleware(request: NextRequest) {
  let response = NextResponse.next({ request });
  const supabase = createServerClient(
    process.env.SUPABASE_URL!,
    process.env.SUPABASE_PUBLISHABLE_KEY!,
    {
      cookies: {
        getAll: () => request.cookies.getAll(),
        setAll: (list) => {
          for (const { name, value } of list) request.cookies.set(name, value);
          response = NextResponse.next({ request });
          for (const { name, value, options } of list) response.cookies.set(name, value, options);
        },
      },
    },
  );
  const { data } = await supabase.auth.getUser();
  if (!data.user && !request.nextUrl.pathname.startsWith("/login")) {
    return NextResponse.redirect(publicUrl(request, "/login"));
  }
  return response;
}

/** The address the visitor used. Behind nginx, request.url is the internal 127.0.0.1:3100 / localhost:3100, so
 * use the forwarded host and scheme that nginx sets (the portal only listens on 127.0.0.1, so only nginx can
 * set them). */
export function publicUrl(request: NextRequest, path: string): URL {
  const host = request.headers.get("x-forwarded-host") ?? request.headers.get("host");
  const proto = request.headers.get("x-forwarded-proto") ?? request.nextUrl.protocol.replace(":", "");
  return new URL(path, host ? `${proto}://${host}` : request.url);
}

export const config = {
  // Node runtime: reads environment variables when the server starts, not when the app is built.
  runtime: "nodejs",
  matcher: ["/((?!_next/static|_next/image|favicon.ico|icon.png|apple-icon.png|robots.txt).*)"],
};
