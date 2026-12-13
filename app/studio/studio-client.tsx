"use client";

import Image from "next/image";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { AnimatePresence, motion } from "motion/react";
import {
  Activity, AudioLines, Box, Cpu, Gauge, Grid2X2, HardDrive, ImageIcon,
  LayoutDashboard, LogOut, Menu, Mic2, Music2, PanelLeftClose,
  Settings, Server, SlidersHorizontal, TextCursorInput, Video, X,
} from "lucide-react";
import { getIdToken, signOut } from "@/lib/auth/cognito";
import { AI_APPLICATIONS, type AppState } from "@/lib/apps";

type Application = (typeof AI_APPLICATIONS)[number] & {
  state: AppState;
  running: boolean;
  healthy: boolean;
  httpStatus: number | null;
  managedBySystemd: boolean;
  error: string | null;
};
type Status = {
  server: null | { id: string; state: string; type: string; region: string; publicIp: string | null; privateIp: string | null; instanceCheck: string; systemCheck: string; ready: boolean };
  agentStatus: string;
  capabilities?: { wan22VideoModelInstalled: boolean; wan22VideoModelName: string | null };
  monitoring: null | {
    gpu: null | { model: string; utilizationPercent: number; memoryUsedMiB: number; memoryTotalMiB: number; memoryFreeMiB: number; temperatureC: number };
    gpuProcesses: Array<{ pid: number; process: string; memoryMiB: number }>;
    cpuPercent: number;
    ramUsedMiB: number;
    ramTotalMiB: number;
    ramAvailableMiB: number;
    diskUsedGiB: number;
    diskTotalGiB: number;
    diskFreeGiB: number;
    uptimeSeconds: number;
  };
  applications: Application[];
};

const nav = [
  { label: "Overview", icon: LayoutDashboard },
  { label: "Image Studio", icon: ImageIcon },
  { label: "Video Studio", icon: Video },
  { label: "Music Studio", icon: Music2 },
  { label: "Audio Studio", icon: AudioLines },
  { label: "Voice Studio", icon: Mic2 },
  { label: "Text & Writing", icon: TextCursorInput },
  { label: "Model Manager", icon: Box },
  { label: "GPU Monitor", icon: Gauge },
  { label: "Server Controls", icon: Server },
  { label: "Settings", icon: Settings },
];

const workspaceApps: Record<string, string[]> = {
  "Image Studio": ["comfyui"],
  "Video Studio": ["comfyui"],
  "Music Studio": ["music", "musicgen"],
  "Audio Studio": ["audiogen"],
  "Voice Studio": ["voice", "tts", "separate"],
  "Text & Writing": ["write"],
};

function Metric({ icon: Icon, label, value, detail }: { icon: typeof Cpu; label: string; value: string; detail: string }) {
  return (
    <motion.article className="metric-card" whileHover={{ y: -4 }} transition={{ duration: 0.16 }}>
      <div className="metric-icon"><Icon size={18} /></div>
      <div><span>{label}</span><strong>{value}</strong><small>{detail}</small></div>
    </motion.article>
  );
}

function stateLabel(state: AppState) {
  return state.charAt(0).toUpperCase() + state.slice(1);
}

export default function StudioPage() {
  const router = useRouter();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [active, setActive] = useState("Overview");
  const [status, setStatus] = useState<Status | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState("");
  const [logTarget, setLogTarget] = useState<Application | null>(null);
  const [logText, setLogText] = useState("");

  const refresh = useCallback(async () => {
    setError("");
    try {
      const token = await getIdToken();
      if (!token) {
        router.replace("/login");
        return;
      }
      const response = await fetch("/api/server/status", { headers: { Authorization: `Bearer ${token}` }, cache: "no-store" });
      if (response.status === 401 || response.status === 403) {
        void signOut();
        router.replace("/login");
        return;
      }
      const body = await response.json() as Status & { error?: string };
      setStatus(body);
      if (body.error) setError(body.error);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Unable to load server status.");
    } finally {
      setLoading(false);
    }
  }, [router]);

  useEffect(() => {
    const firstLoad = window.setTimeout(() => void refresh(), 0);
    const timer = window.setInterval(() => void refresh(), 15000);
    return () => {
      window.clearTimeout(firstLoad);
      window.clearInterval(timer);
    };
  }, [refresh]);

  const apps = useMemo(() => status?.applications ?? AI_APPLICATIONS.map((app) => ({
    ...app,
    state: "unreachable" as const,
    running: false,
    healthy: false,
    httpStatus: null,
    managedBySystemd: false,
    error: "Waiting for verified server status.",
  })), [status]);
  const running = apps.filter((app) => app.state === "running").length;
  const stopped = apps.filter((app) => app.state === "stopped").length;
  const serverOnline = status?.server?.state === "running";
  const canManageApps = serverOnline && status?.server?.ready === true && status.agentStatus === "reachable";

  async function logout() {
    try {
      await signOut();
    } finally {
      router.replace("/login");
    }
  }

  async function appAction(app: Application, action: "start" | "stop" | "restart") {
    if ((action === "stop" || action === "restart") && !window.confirm(`${action === "stop" ? "Stop" : "Restart"} ${app.name}? This may interrupt an active generation.`)) return;
    setBusy(`${app.id}:${action}`);
    setNotice("");
    try {
      const token = await getIdToken();
      const response = await fetch(`/api/apps/${app.id}/action`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        body: JSON.stringify({ action, confirmed: action !== "start" }),
      });
      const result = await response.json() as { message?: string; error?: string };
      if (!response.ok) throw new Error(result.error ?? `Unable to ${action} ${app.name}.`);
      setNotice(result.message ?? `${app.name}: ${action} requested.`);
      await refresh();
    } catch (cause) {
      setNotice(cause instanceof Error ? cause.message : `Unable to ${action} ${app.name}.`);
    } finally {
      setBusy("");
    }
  }

  async function showLogs(app: Application) {
    setLogTarget(app);
    setLogText("Loading service logs...");
    try {
      const token = await getIdToken();
      const response = await fetch(`/api/apps/${app.id}/logs?lines=120`, { headers: { Authorization: `Bearer ${token}` } });
      const result = await response.json() as { lines?: string[]; managedLogsAvailable?: boolean; error?: string };
      if (!response.ok) throw new Error(result.error ?? "Unable to load service logs.");
      setLogText(result.managedLogsAvailable ? result.lines?.join("\n") ?? "" : "No systemd-managed logs are available yet. Start the application from this dashboard to capture its service output.");
    } catch (cause) {
      setLogText(cause instanceof Error ? cause.message : "Unable to load service logs.");
    }
  }

  async function serverAction(action: "start" | "stop" | "reboot") {
    if ((action === "stop" || action === "reboot") && !window.confirm(`${action === "stop" ? "Stop" : "Restart"} the GPU server? This may interrupt active AI workloads.`)) return;
    setBusy(`server:${action}`);
    setNotice("");
    try {
      const token = await getIdToken();
      const response = await fetch("/api/server/control", {
        method: "POST",
        headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        body: JSON.stringify({ action, confirmed: action !== "start" }),
      });
      const result = await response.json() as { error?: string };
      if (!response.ok) throw new Error(result.error ?? "EC2 operation failed.");
      setNotice(`GPU server ${action} request accepted.`);
      await refresh();
    } catch (cause) {
      setNotice(cause instanceof Error ? cause.message : "EC2 operation failed.");
    } finally {
      setBusy("");
    }
  }

  function renderAppCard(app: Application) {
    const appBusy = busy.startsWith(`${app.id}:`);
    const openDisabled = app.state !== "running" || !serverOnline;
    return (
      <motion.article className="app-card" key={app.id} whileHover={{ y: -4 }}>
        <div className="app-card-top">
          <div className={`app-glyph app-${app.id}`}><Box size={20} /></div>
          <span className={`status state-${app.state}`}><i />{stateLabel(app.state)}</span>
        </div>
        <h3>{app.name}</h3>
        <p>Port {app.port} · {app.description}</p>
        {app.error && <p className="app-error">{app.error}</p>}
        <div className="app-actions">
          {app.state !== "running" && <button disabled={!canManageApps || appBusy || app.state === "starting" || app.state === "stopping"} onClick={() => void appAction(app, "start")}>{appBusy ? "Working..." : "Start"}</button>}
          {(app.state === "running" || app.state === "starting") && <button disabled={!canManageApps || appBusy} onClick={() => void appAction(app, "stop")}>{appBusy ? "Working..." : "Stop"}</button>}
          {app.state === "running" && <button disabled={!canManageApps || appBusy} onClick={() => void appAction(app, "restart")}>Restart</button>}
          <a className="open-button" href={openDisabled ? undefined : app.route} target="_blank" rel="noreferrer" aria-disabled={openDisabled}>Open</a>
          <button disabled={!canManageApps || appBusy} onClick={() => void showLogs(app)}>Logs</button>
        </div>
      </motion.article>
    );
  }

  const selectedIds = workspaceApps[active] ?? [];
  const selectedApps = apps.filter((app) => selectedIds.includes(app.id));
  const monitoring = status?.monitoring;
  const gpu = monitoring?.gpu;

  return (
    <main className="studio-shell">
      <AnimatePresence>
        {mobileOpen && <motion.div className="mobile-backdrop" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setMobileOpen(false)} />}
      </AnimatePresence>
      <aside className={`${collapsed ? "sidebar collapsed" : "sidebar"} ${mobileOpen ? "mobile-open" : ""}`}>
        <div className="brand-row">
          <Image src="/fynlop-logo.png" alt="Fynlop" width={180} height={96} priority className="sidebar-logo" />
          <button className="icon-button collapse-button" onClick={() => setCollapsed((value) => !value)} aria-label="Collapse sidebar"><PanelLeftClose size={18} /></button>
          <button className="icon-button mobile-close" onClick={() => setMobileOpen(false)} aria-label="Close menu"><X size={18} /></button>
        </div>
        <nav>
          {nav.map(({ label, icon: Icon }) => (
            <button key={label} className={active === label ? "nav-item active" : "nav-item"} onClick={() => { setActive(label); setMobileOpen(false); }}>
              <Icon size={18} /><span>{label}</span>
            </button>
          ))}
        </nav>
        <button className="nav-item logout" onClick={logout}><LogOut size={18} /><span>Sign out</span></button>
      </aside>

      <section className="studio-main">
        <header className="topbar">
          <button className="icon-button menu-button" onClick={() => setMobileOpen(true)} aria-label="Open menu"><Menu size={20} /></button>
          <div><span className="eyebrow">FYNLOP // PRIVATE WORKSTATION</span><h1>{active}</h1></div>
          <div className="top-actions">
            <div className={`live-status ${serverOnline ? "online" : ""}`}><i />{serverOnline ? "GPU ONLINE" : status?.server ? "GPU OFFLINE" : "SERVER UNKNOWN"}</div>
            <button className="avatar" aria-label="Account">A</button>
          </div>
        </header>

        <div className="content">
          {loading && <div className="loading-panel"><span className="loader" /> Loading live workstation data</div>}
          {error && <div className="error-panel">{error}<button onClick={() => void refresh()}><SlidersHorizontal size={16} /> Retry</button></div>}
          {notice && <div className="notice-panel" role="status">{notice}<button onClick={() => setNotice("")}>Dismiss</button></div>}

          {(active === "Overview" || active === "Model Manager") && (
            <>
              {active === "Overview" && status?.server && (
                <>
                  <section className="hero-strip">
                    <div><span className="eyebrow">SYSTEM OVERVIEW</span><h2>{serverOnline ? "Creative systems ready." : "GPU server offline."}</h2><p>{status.server.type} · {status.server.region} · {status.server.id}</p></div>
                    <div className="hero-orb"><Grid2X2 size={26} /><span>{running}/{apps.length}</span><small>HEALTHY</small></div>
                  </section>
                  {gpu && monitoring && (
                    <section className="metric-grid">
                      <Metric icon={Activity} label="GPU load" value={`${gpu.utilizationPercent}%`} detail={`${gpu.model} · ${gpu.temperatureC}°C`} />
                      <Metric icon={Cpu} label="VRAM" value={`${(gpu.memoryUsedMiB / 1024).toFixed(1)} GiB`} detail={`${(gpu.memoryFreeMiB / 1024).toFixed(1)} GiB available`} />
                      <Metric icon={Gauge} label="CPU" value={`${monitoring.cpuPercent}%`} detail="Current utilization" />
                      <Metric icon={HardDrive} label="RAM" value={`${(monitoring.ramUsedMiB / 1024).toFixed(1)} GiB`} detail={`${(monitoring.ramTotalMiB / 1024).toFixed(1)} GiB total`} />
                    </section>
                  )}
                  {!serverOnline && <section className="offline-panel"><Server size={28} /><div><strong>GPU server is offline</strong><p>AI applications are temporarily unavailable.</p></div>{status.server.state === "stopped" && <button onClick={() => void serverAction("start")}>Start GPU server</button>}</section>}
                  {serverOnline && !status.server.ready && <section className="offline-panel"><Server size={28} /><div><strong>GPU server is starting</strong><p>EC2 checks — instance: {status.server.instanceCheck}; system: {status.server.systemCheck}. Application controls stay paused until both checks are healthy.</p></div></section>}
                  {serverOnline && status.agentStatus === "unreachable" && <section className="offline-panel"><Server size={28} /><div><strong>Management agent unreachable</strong><p>Server is running, but application status and controls cannot be verified.</p></div></section>}
                </>
              )}
              <section className="section-heading"><div><span className="eyebrow">{active === "Overview" ? "APPLICATIONS" : "MANAGEMENT"}</span><h2>{active === "Overview" ? "AI Workspaces" : "Model Manager"}</h2></div><div className="count-pills"><span>{running} running</span><span>{stopped} stopped</span><button onClick={() => void refresh()}>Refresh</button></div></section>
              <section className="application-grid">{apps.map(renderAppCard)}</section>
            </>
          )}

          {workspaceApps[active] && (
            <>
              <section className="workspace-intro"><span className="eyebrow">CONNECTED APPLICATIONS</span><h2>{active}</h2><p>These controls open the installed application on your GPU server. A stopped service can be started below; unavailable workloads are reported honestly.</p></section>
              {active === "Video Studio" && <section className="offline-panel"><Video size={24} /><div><strong>ComfyUI video workflow</strong><p>{status?.capabilities?.wan22VideoModelInstalled ? `${status.capabilities.wan22VideoModelName} is installed. Select a compatible ComfyUI workflow; video generation still depends on workflow setup and available VRAM.` : "No supported video model was detected in the ComfyUI model directory."}</p></div></section>}
              <section className="application-grid">{selectedApps.map(renderAppCard)}</section>
            </>
          )}

          {active === "GPU Monitor" && (
            <>
              <section className="workspace-intro"><span className="eyebrow">LIVE TELEMETRY</span><h2>GPU & System Monitor</h2><p>Measurements are read from NVIDIA-SMI and Linux host metrics every 15 seconds.</p></section>
              {monitoring && gpu ? (
                <>
                  <section className="metric-grid">
                    <Metric icon={Activity} label="GPU utilization" value={`${gpu.utilizationPercent}%`} detail={`${gpu.model} · ${gpu.temperatureC}°C`} />
                    <Metric icon={Cpu} label="VRAM used" value={`${gpu.memoryUsedMiB} MiB`} detail={`${gpu.memoryFreeMiB} MiB free of ${gpu.memoryTotalMiB} MiB`} />
                    <Metric icon={Gauge} label="CPU utilization" value={`${monitoring.cpuPercent}%`} detail={`Uptime ${Math.floor(monitoring.uptimeSeconds / 3600)}h`} />
                    <Metric icon={HardDrive} label="Disk" value={`${monitoring.diskUsedGiB} GiB`} detail={`${monitoring.diskFreeGiB} GiB available`} />
                  </section>
                  <section className="gpu-processes"><h3>GPU processes</h3>{monitoring.gpuProcesses.length ? monitoring.gpuProcesses.map((process) => <p key={process.pid}>{process.process} <span>PID {process.pid} · {process.memoryMiB} MiB</span></p>) : <p>No GPU processes reported.</p>}</section>
                </>
              ) : <section className="offline-panel">GPU telemetry is not available while the server is offline or unreachable.</section>}
            </>
          )}

          {active === "Server Controls" && (
            <>
              <section className="workspace-intro"><span className="eyebrow">AWS EC2</span><h2>GPU Server Controls</h2><p>Stop and restart require confirmation. The dashboard remains available when the GPU instance is stopped.</p></section>
              <section className="server-panel">
                <div><strong>Instance state</strong><span>{status?.server?.state ?? "Unknown"}</span></div>
                <div><strong>Instance ID</strong><span>{status?.server?.id ?? "Unavailable"}</span></div>
                <div><strong>Instance type</strong><span>{status?.server?.type ?? "Unavailable"}</span></div>
                <div><strong>Region</strong><span>{status?.server?.region ?? "Unavailable"}</span></div>
                <div><strong>Public IP</strong><span>{status?.server?.publicIp ?? "Unavailable"}</span></div>
                <div><strong>EC2 health checks</strong><span>Instance: {status?.server?.instanceCheck ?? "Unknown"} · System: {status?.server?.systemCheck ?? "Unknown"}</span></div>
                <div><strong>Management link</strong><span>{status?.agentStatus ?? "Unknown"}</span></div>
                <div className="server-actions">
                  <button disabled={busy !== "" || status?.server?.state === "running"} onClick={() => void serverAction("start")}>Start server</button>
                  <button disabled={busy !== "" || status?.server?.state !== "running"} onClick={() => void serverAction("stop")}>Stop server</button>
                  <button disabled={busy !== "" || status?.server?.state !== "running"} onClick={() => void serverAction("reboot")}>Restart server</button>
                  <button onClick={() => void refresh()}>Refresh status</button>
                </div>
              </section>
              <section className="section-heading"><div><span className="eyebrow">RUNNING WORKLOADS</span><h2>Active applications</h2></div></section>
              <section className="application-grid">{apps.filter((app) => app.running).map(renderAppCard)}</section>
            </>
          )}

          {active === "Settings" && (
            <section className="workspace-intro"><span className="eyebrow">PRIVATE INSTANCE</span><h2>Access settings</h2><p>This studio is restricted to the verified Cognito identity aman.velorion@gmail.com. Public registration is disabled. Authentication is enforced by server-validated Cognito ID tokens.</p><button className="gold-button settings-logout" onClick={logout}>Sign out</button></section>
          )}
        </div>
      </section>

      <AnimatePresence>
        {logTarget && (
          <motion.div className="modal-backdrop" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setLogTarget(null)}>
            <motion.section className="logs-modal" initial={{ y: 12, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: 12, opacity: 0 }} onClick={(event) => event.stopPropagation()}>
              <div><h2>{logTarget.name} logs</h2><button className="icon-button" onClick={() => setLogTarget(null)} aria-label="Close logs"><X size={18} /></button></div>
              <pre>{logText}</pre>
            </motion.section>
          </motion.div>
        )}
      </AnimatePresence>
    </main>
  );
}
