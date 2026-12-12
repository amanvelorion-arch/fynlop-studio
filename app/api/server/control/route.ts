import { NextResponse } from "next/server";
import {
  EC2Client,
  RebootInstancesCommand,
  StartInstancesCommand,
  StopInstancesCommand,
} from "@aws-sdk/client-ec2";
import { requireAuthorizedIdentity } from "@/lib/auth/server";

const instanceId = "i-0c07816f66d90c25b";

export async function POST(request: Request) {
  let actorEmail: string;
  try {
    actorEmail = (await requireAuthorizedIdentity(request)).email;
  } catch (error) {
    const message = error instanceof Error ? error.message : "Unauthorized";
    return NextResponse.json({ error: message }, { status: message === "Forbidden" ? 403 : 401 });
  }

  let action: "start" | "stop" | "reboot" | undefined;
  let confirmed = false;
  try {
    const body = await request.json();
    action = body.action;
    confirmed = body.confirmed === true;
  } catch {
    return NextResponse.json({ error: "Invalid request body." }, { status: 400 });
  }
  if (!["start", "stop", "reboot"].includes(action ?? "")) {
    return NextResponse.json({ error: "Unsupported action." }, { status: 400 });
  }
  if ((action === "stop" || action === "reboot") && !confirmed) {
    return NextResponse.json({ error: "Confirmation required." }, { status: 400 });
  }

  try {
    const ec2 = new EC2Client({
      region: "us-east-1",
      credentials: process.env.AWS_ACCESS_KEY_ID && process.env.AWS_SECRET_ACCESS_KEY
        ? undefined
        : process.env.Access_Key && process.env.Secret_Access_Key
          ? { accessKeyId: process.env.Access_Key, secretAccessKey: process.env.Secret_Access_Key }
          : undefined,
    });
    if (action === "start") await ec2.send(new StartInstancesCommand({ InstanceIds: [instanceId] }));
    if (action === "stop") await ec2.send(new StopInstancesCommand({ InstanceIds: [instanceId] }));
    if (action === "reboot") await ec2.send(new RebootInstancesCommand({ InstanceIds: [instanceId] }));
    console.info(JSON.stringify({
      event: "ec2_control",
      actor: actorEmail,
      action,
      instanceId,
      timestamp: new Date().toISOString(),
    }));
    return NextResponse.json({ ok: true, action, instanceId });
  } catch (error) {
    return NextResponse.json({ error: error instanceof Error ? error.message : "AWS operation failed." }, { status: 500 });
  }
}
