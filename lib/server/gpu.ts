import "server-only";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { isAppId } from "@/lib/apps";

const execFileAsync = promisify(execFile);

export function isApplicationId(value: string) {
  return isAppId(value);
}

export async function runGpuAgent<T>(args: string[]): Promise<T> {
  const key = process.env.GPU_SSH_KEY_PATH;
  const host = process.env.GPU_SSH_HOST;
  if (!key || !host) throw new Error("GPU SSH configuration is missing on this server.");
  if (!args.length || args.some((arg) => !/^[a-z0-9-]+$/.test(arg))) {
    throw new Error("Invalid GPU management operation.");
  }
  const remoteCommand = `/home/ubuntu/ComfyUI/venv/bin/python /home/ubuntu/fynlop-agent.py ${args.join(" ")}`;
  try {
    const { stdout } = await execFileAsync("ssh", [
      "-o", "BatchMode=yes",
      "-o", "StrictHostKeyChecking=accept-new",
      "-o", "ConnectTimeout=8",
      "-i", key,
      `ubuntu@${host}`,
      remoteCommand,
    ], { timeout: 95000, maxBuffer: 1024 * 1024 });
    return JSON.parse(stdout) as T;
  } catch (cause) {
    const processError = cause as NodeJS.ErrnoException & { stdout?: string; stderr?: string };
    if (processError.stdout) {
      try {
        return JSON.parse(processError.stdout) as T;
      } catch {
        throw new Error(processError.stderr?.trim() || processError.message);
      }
    }
    throw new Error(processError.stderr?.trim() || processError.message);
  }
}

export function assertApplicationId(id: string) {
  if (!isApplicationId(id)) throw new Error("Unknown application identifier.");
}
