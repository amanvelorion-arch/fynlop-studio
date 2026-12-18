import { NextResponse } from "next/server";
import { requireAuthorizedIdentity } from "@/lib/auth/server";
import { assertApplicationId, runGpuAgent } from "@/lib/server/gpu";

type RouteContext = { params: Promise<{ id: string }> };

export async function GET(request: Request, context: RouteContext) {
  try {
    await requireAuthorizedIdentity(request);
  } catch (error) {
    const message = error instanceof Error ? error.message : "Unauthorized";
    return NextResponse.json({ error: message }, { status: message === "Forbidden" ? 403 : 401 });
  }

  const { id } = await context.params;
  try {
    assertApplicationId(id);
    const requested = Number(new URL(request.url).searchParams.get("lines") ?? "100");
    const count = Number.isFinite(requested) ? Math.min(300, Math.max(1, Math.floor(requested))) : 100;
    return NextResponse.json(await runGpuAgent(["logs", id, String(count)], request.headers.get("authorization")));
  } catch (error) {
    const message = error instanceof Error ? error.message : "Unable to retrieve application logs.";
    return NextResponse.json({ error: message }, { status: message.includes("Unknown application identifier") ? 404 : 503 });
  }
}
