import { NextResponse } from "next/server";
import { DescribeInstancesCommand, DescribeInstanceStatusCommand } from "@aws-sdk/client-ec2";
import { requireAuthorizedIdentity } from "@/lib/auth/server";
import { runGpuAgent } from "@/lib/server/gpu";
import { createEc2Client } from "@/lib/server/aws";
import { AI_APPLICATIONS } from "@/lib/apps";

export async function GET(request: Request) {
  try {
    await requireAuthorizedIdentity(request);
  } catch (error) {
    const message = error instanceof Error ? error.message : "Unauthorized";
    return NextResponse.json({ error: message }, { status: message === "Forbidden" ? 403 : 401 });
  }

  try {
    if (process.env.GPU_MANAGEMENT_URL) {
      const result = await runGpuAgent<{
        applications: Array<Record<string, unknown>>;
        monitoring: Record<string, unknown>;
        capabilities: Record<string, unknown>;
      }>(["status"], request.headers.get("authorization"));
      const byId = new Map(result.applications.map((app) => [app.id, app]));
      return NextResponse.json({
        server: {
          id: "i-0c07816f66d90c25b",
          state: "running",
          type: "g5.xlarge",
          region: "us-east-1",
          publicIp: "34.195.159.112",
          privateIp: null,
          instanceCheck: "ok",
          systemCheck: "ok",
          ready: true,
        },
        agentStatus: "reachable",
        monitoring: result.monitoring,
        capabilities: result.capabilities,
        applications: AI_APPLICATIONS.map((app) => ({ ...byId.get(app.id), ...app })),
      });
    }
    const ec2 = createEc2Client();
    const result = await ec2.send(new DescribeInstancesCommand({ InstanceIds: ["i-0c07816f66d90c25b"] }));
    const instance = result.Reservations?.[0]?.Instances?.[0];
    if (!instance?.InstanceId) return NextResponse.json({ error: "GPU instance not found." }, { status: 404 });

    const checkResult = await ec2.send(new DescribeInstanceStatusCommand({
      InstanceIds: [instance.InstanceId],
      IncludeAllInstances: true,
    }));
    const checks = checkResult.InstanceStatuses?.[0];
    const instanceCheck = checks?.InstanceStatus?.Status ?? "initializing";
    const systemCheck = checks?.SystemStatus?.Status ?? "initializing";
    const server = {
      id: instance.InstanceId,
      state: instance.State?.Name,
      type: instance.InstanceType,
      region: "us-east-1",
      publicIp: instance.PublicIpAddress ?? null,
      privateIp: instance.PrivateIpAddress ?? null,
      instanceCheck,
      systemCheck,
      ready: instance.State?.Name === "running" && instanceCheck === "ok" && systemCheck === "ok",
    };
    if (instance.State?.Name !== "running") {
      return NextResponse.json({
        server,
        monitoring: null,
        agentStatus: "offline",
        applications: AI_APPLICATIONS.map((app) => ({
          ...app,
          state: "stopped",
          running: false,
          healthy: false,
          httpStatus: null,
          managedBySystemd: false,
          error: "GPU instance is stopped.",
        })),
      });
    }
    try {
      const result = await runGpuAgent<{
        applications: Array<Record<string, unknown>>;
        monitoring: Record<string, unknown>;
        capabilities: Record<string, unknown>;
      }>(["status"], request.headers.get("authorization"));
      const byId = new Map(result.applications.map((app) => [app.id, app]));
      return NextResponse.json({
        server,
        agentStatus: "reachable",
        monitoring: result.monitoring,
        capabilities: result.capabilities,
        applications: AI_APPLICATIONS.map((app) => ({ ...byId.get(app.id), ...app })),
      });
    } catch (error) {
      return NextResponse.json({
        server,
        agentStatus: "unreachable",
        monitoring: null,
        applications: AI_APPLICATIONS.map((app) => ({
          ...app,
          state: "unreachable",
          running: false,
          healthy: false,
          httpStatus: null,
          managedBySystemd: false,
          error: "GPU instance is running, but its management service is unreachable.",
        })),
        error: error instanceof Error ? error.message : "Unable to reach GPU management service.",
      });
    }
  } catch (error) {
    return NextResponse.json({
      error: error instanceof Error ? error.message : "Unable to inspect server.",
      server: null,
      monitoring: null,
      agentStatus: "unknown",
      applications: AI_APPLICATIONS.map((app) => ({
        ...app,
        state: "unreachable",
        running: false,
        healthy: false,
        httpStatus: null,
        managedBySystemd: false,
        error: "Unable to retrieve EC2 state.",
      })),
    }, { status: 503 });
  }
}
