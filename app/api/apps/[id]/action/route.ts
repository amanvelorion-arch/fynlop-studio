import { NextResponse } from "next/server";
import { requireAuthorizedIdentity } from "@/lib/auth/server";
import { assertApplicationId, runGpuAgent } from "@/lib/server/gpu";

type RouteContext = { params: Promise<{ id: string }> };

export async function POST(request: Request, context: RouteContext) {
  let actorEmail: string;
  try {
    actorEmail = (await requireAuthorizedIdentity(request)).email;
  } catch (error) {
    const message = error instanceof Error ? error.message : "Unauthorized";
    return NextResponse.json({ error: message }, { status: message === "Forbidden" ? 403 : 401 });
  }

  const { id } = await context.params;
  try {
    assertApplicationId(id);
    let body: { action?: string; confirmed?: boolean };
    try {
      body = await request.json() as { action?: string; confirmed?: boolean };
    } catch {
      return NextResponse.json({ error: "Invalid request body." }, { status: 400 });
    }
    const action = body.action;
    if (action !== "start" && action !== "stop" && action !== "restart") {
      return NextResponse.json({ error: "Unsupported application action." }, { status: 400 });
    }
    if ((action === "stop" || action === "restart") && body.confirmed !== true) {
      return NextResponse.json({ error: "Confirmation required." }, { status: 400 });
    }
    const result = await runGpuAgent<{ ok: boolean; message?: string; error?: string }>(
      ["action", action, id],
      request.headers.get("authorization"),
    );
    console.info(JSON.stringify({
      event: "gpu_application_control",
      actor: actorEmail,
      application: id,
      action,
      ok: result.ok,
      timestamp: new Date().toISOString(),
    }));
    return NextResponse.json(result, { status: result.ok ? 200 : 409 });
  } catch (error) {
    const message = error instanceof Error ? error.message : "Application control failed.";
    const clientError = message.includes("Unknown application identifier");
    return NextResponse.json({ error: message }, { status: clientError ? 404 : 503 });
  }
}
