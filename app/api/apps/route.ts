import { NextResponse } from "next/server";
import { requireAuthorizedIdentity } from "@/lib/auth/server";
import { AI_APPLICATIONS } from "@/lib/apps";
import { runGpuAgent } from "@/lib/server/gpu";

export async function GET(request: Request) {
  try {
    await requireAuthorizedIdentity(request);
  } catch (error) {
    const message = error instanceof Error ? error.message : "Unauthorized";
    return NextResponse.json({ error: message }, { status: message === "Forbidden" ? 403 : 401 });
  }

  try {
    const result = await runGpuAgent<{ applications: Array<Record<string, unknown>> }>(["status"], request.headers.get("authorization"));
    const byId = new Map(result.applications.map((app) => [app.id, app]));
    return NextResponse.json({
      applications: AI_APPLICATIONS.map((app) => ({ ...app, ...byId.get(app.id) })),
    });
  } catch (error) {
    return NextResponse.json({
      error: error instanceof Error ? error.message : "Application manager unreachable.",
      applications: AI_APPLICATIONS.map((app) => ({
        ...app, state: "unreachable", running: false, healthy: false,
        error: "GPU management service is unreachable.",
      })),
    }, { status: 503 });
  }
}
