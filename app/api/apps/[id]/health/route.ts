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
    const result = await runGpuAgent<{ applications: Array<Record<string, unknown>> }>(["status"], request.headers.get("authorization"));
    const app = result.applications.find((item) => item.id === id);
    if (!app) return NextResponse.json({ error: "Application health was not returned." }, { status: 502 });
    return NextResponse.json(app, { status: app.healthy ? 200 : 503 });
  } catch (error) {
    const message = error instanceof Error ? error.message : "Unable to check application health.";
    return NextResponse.json({ error: message }, { status: message.includes("Unknown application identifier") ? 404 : 503 });
  }
}
