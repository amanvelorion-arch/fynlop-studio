import { NextResponse } from "next/server";
import { requireAuthorizedIdentity } from "@/lib/auth/server";

export async function GET(request: Request) {
  try {
    const identity = await requireAuthorizedIdentity(request);
    return NextResponse.json(identity);
  } catch (error) {
    const message = error instanceof Error ? error.message : "Unauthorized";
    return NextResponse.json({ error: message }, { status: message === "Forbidden" ? 403 : 401 });
  }
}
