import { NextResponse } from "next/server";
import { requireAuthorizedIdentity } from "@/lib/auth/server";
import { runGpuAgent } from "@/lib/server/gpu";

export async function GET(request: Request) {
  try {
    await requireAuthorizedIdentity(request);
  } catch (error) {
    const message = error instanceof Error ? error.message : "Unauthorized";
    return NextResponse.json({ error: message }, { status: message === "Forbidden" ? 403 : 401 });
  }

  try {
    const result = await runGpuAgent<{ monitoring: Record<string, unknown> }>(["status"], request.headers.get("authorization"));
    return NextResponse.json(result.monitoring);
  } catch (error) {
    return NextResponse.json(
      { error: error instanceof Error ? error.message : "GPU monitoring unavailable." },
      { status: 503 },
    );
  }
}
