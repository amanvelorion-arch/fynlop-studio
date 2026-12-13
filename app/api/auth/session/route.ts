import { NextResponse } from "next/server";
import { verifyAuthorizedToken } from "@/lib/auth/server";

const cookieName = "fynlop_id_token";

export async function POST(request: Request) {
  const header = request.headers.get("authorization");
  const token = header?.startsWith("Bearer ") ? header.slice(7) : null;
  if (!token) return NextResponse.json({ error: "Unauthorized" }, { status: 401 });

  try {
    const identity = await verifyAuthorizedToken(token);
    const response = NextResponse.json({ email: identity.email });
    response.cookies.set(cookieName, token, {
      httpOnly: true,
      secure: process.env.NODE_ENV === "production",
      sameSite: "lax",
      domain: process.env.NODE_ENV === "production" ? ".fynlop.com" : undefined,
      path: "/",
      maxAge: 3600,
    });
    return response;
  } catch (error) {
    const message = error instanceof Error ? error.message : "Unauthorized";
    return NextResponse.json({ error: message }, { status: message === "Forbidden" ? 403 : 401 });
  }
}

export async function DELETE() {
  const response = NextResponse.json({ ok: true });
  response.cookies.set(cookieName, "", {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    domain: process.env.NODE_ENV === "production" ? ".fynlop.com" : undefined,
    path: "/",
    maxAge: 0,
  });
  return response;
}
