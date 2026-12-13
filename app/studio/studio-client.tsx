"use client";

import Image from "next/image";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { AnimatePresence, motion } from "motion/react";
import {
  Activity, AudioLines, Box, Check, Cpu, Download, FileText, FolderOpen,
  Gauge, Grid2X2, HardDrive, ImageIcon, LayoutDashboard, LogOut, Menu,
  Mic2, Music2, PanelLeftClose, Search, Settings, Server, SlidersHorizontal,
  TextCursorInput, Trash2, Video, X,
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
type MediaItem = {
  id: string;
  filename: string;
  category: string;
  application: string;
  createdAt: string;
  size: number;
  mimeType: string;
  status: "available" | "download_started" | "downloaded";
};
type MediaStorage = {
  disk: { totalBytes: number; usedBytes: number; availableBytes: number; usedPercent: number };
  temporaryStorage: { bytes: number; items: number };
  warnings: number[];
  generationAllowed: boolean;
  criticalFreeGiB: number;
  retentionHours: number;
};
type MediaResponse = {
  items: MediaItem[];
  scan: { indexed: number; skipped: number; sourcesConfigured: boolean; capacityBlocked: boolean };
  storage: MediaStorage;
  error?: string;
};
type DownloadWritable = {
  write(data: Uint8Array): Promise<void>;
  close(): Promise<void>;
  abort(): Promise<void>;
};
type DownloadHandle = { createWritable(): Promise<DownloadWritable> };
type WindowWithSavePicker = Window & {
  showSaveFilePicker?: (options: { suggestedName: string }) => Promise<DownloadHandle>;
};

const nav = [
  { label: "Overview", icon: LayoutDashboard },
  { label: "Image Studio", icon: ImageIcon },
  { label: "Video Studio", icon: Video },
  { label: "Music Studio", icon: Music2 },
  { label: "Audio Studio", icon: AudioLines },
  { label: "Voice Studio", icon: Mic2 },
  { label: "Text & Writing", icon: TextCursorInput },
  { label: "Media Library", icon: FolderOpen },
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

function formatBytes(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  const units = ["KiB", "MiB", "GiB", "TiB"];
  let value = bytes / 1024;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value.toFixed(1)} ${units[unit]}`;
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
  const [media, setMedia] = useState<MediaItem[]>([]);
  const [mediaStorage, setMediaStorage] = useState<MediaStorage | null>(null);
  const [mediaLoading, setMediaLoading] = useState(false);
  const [mediaError, setMediaError] = useState("");
  const [mediaSearch, setMediaSearch] = useState("");
  const [mediaCategory, setMediaCategory] = useState("all");
  const [downloadProgress, setDownloadProgress] = useState<Record<string, number | null>>({});
  const [confirmDownloads, setConfirmDownloads] = useState<string[]>([]);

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

  const loadMedia = useCallback(async (signal?: AbortSignal) => {
    setMediaLoading(true);
    setMediaError("");
    try {
      const token = await getIdToken();
      if (!token) throw new Error("Your session expired. Sign in again to access the media library.");
      const studioUrl = process.env.NEXT_PUBLIC_STUDIO_URL ?? "https://studio.fynlop.com";
      const response = await fetch(`${studioUrl}/api/manage/media`, {
        headers: { Authorization: `Bearer ${token}` },
        credentials: "include",
        cache: "no-store",
        signal,
      });
      const result = await response.json() as MediaResponse;
      if (!response.ok) throw new Error(result.error ?? `Media library request failed (${response.status}).`);
      setMedia(result.items);
      setMediaStorage(result.storage);
      if (result.scan.capacityBlocked) {
        setMediaError("Some outputs were not copied because doing so would cross the configured free-disk safety threshold.");
      } else if (!result.scan.sourcesConfigured) {
        setMediaError("No verified application output folders are configured on the workstation. Existing outputs have not been scanned.");
      }
    } catch (cause) {
      if (cause instanceof DOMException && cause.name === "AbortError") return;
      setMediaError(cause instanceof Error ? cause.message : "Unable to load the media library.");
    } finally {
      if (!signal?.aborted) setMediaLoading(false);
    }
  }, []);

  useEffect(() => {
    if (active !== "Media Library") return;
    const controller = new AbortController();
    const timer = window.setTimeout(() => void loadMedia(controller.signal), 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [active, loadMedia]);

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

  async function mediaRequest(path: string, method: "POST" | "DELETE", token: string) {
    const studioUrl = process.env.NEXT_PUBLIC_STUDIO_URL ?? "https://studio.fynlop.com";
    const response = await fetch(`${studioUrl}/api/manage${path}`, {
      method,
      headers: { Authorization: `Bearer ${token}` },
      credentials: "include",
      cache: "no-store",
    });
    const result = await response.json() as { error?: string };
    if (!response.ok) throw new Error(result.error ?? `Media request failed (${response.status}).`);
  }

  async function downloadMedia(item: MediaItem) {
    const studioUrl = process.env.NEXT_PUBLIC_STUDIO_URL ?? "https://studio.fynlop.com";
    const downloadUrl = `${studioUrl}/api/manage/media/${encodeURIComponent(item.id)}/download`;
    const picker = (window as WindowWithSavePicker).showSaveFilePicker;
    if (!picker) {
      const anchor = document.createElement("a");
      anchor.href = downloadUrl;
      anchor.rel = "noreferrer";
      anchor.download = item.filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      setConfirmDownloads((current) => [...new Set([...current, item.id])]);
      setNotice("The browser download has started. Confirm it completed before the temporary copy can be cleaned up.");
      return;
    }

    let downloadStarted = false;
    let writable: DownloadWritable | null = null;
    try {
      const fileHandle = await picker.call(window, { suggestedName: item.filename });
      setDownloadProgress((current) => ({ ...current, [item.id]: 0 }));
      const token = await getIdToken();
      if (!token) throw new Error("Your session expired. Sign in again to download this file.");
      const response = await fetch(downloadUrl, {
        headers: { Authorization: `Bearer ${token}` },
        credentials: "include",
        cache: "no-store",
      });
      if (!response.ok || !response.body) {
        const result = await response.json().catch(() => ({})) as { error?: string };
        throw new Error(result.error ?? `Download failed (${response.status}).`);
      }
      downloadStarted = true;
      const reader = response.body.getReader();
      writable = await fileHandle.createWritable();
      const contentLength = Number(response.headers.get("Content-Length")) || item.size;
      let received = 0;
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        await writable.write(value);
        received += value.byteLength;
        setDownloadProgress((current) => ({
          ...current,
          [item.id]: Math.min(99, Math.floor((received / contentLength) * 100)),
        }));
      }
      await writable.close();
      writable = null;
      await mediaRequest(`/media/${encodeURIComponent(item.id)}/downloaded`, "POST", token);
      setDownloadProgress((current) => ({ ...current, [item.id]: 100 }));
      setNotice(`${item.filename} was downloaded and confirmed.`);
      await loadMedia();
    } catch (cause) {
      if (writable) await writable.abort().catch(() => undefined);
      if (downloadStarted) {
        try {
          const token = await getIdToken();
          if (token) await mediaRequest(`/media/${encodeURIComponent(item.id)}/download-failed`, "POST", token);
        } catch {
          setMediaError("The download failed and its status could not be updated. The file is retained; refresh the library to retry.");
        }
      }
      if (!(cause instanceof DOMException && cause.name === "AbortError")) {
        setMediaError(cause instanceof Error ? cause.message : "The download failed. The temporary file was retained.");
      }
      setDownloadProgress((current) => {
        const next = { ...current };
        delete next[item.id];
        return next;
      });
    }
  }

  async function confirmDownload(item: MediaItem) {
    try {
      const token = await getIdToken();
      if (!token) throw new Error("Your session expired. Sign in again to confirm this download.");
      await mediaRequest(`/media/${encodeURIComponent(item.id)}/downloaded`, "POST", token);
      setConfirmDownloads((current) => current.filter((id) => id !== item.id));
      setNotice(`${item.filename} was marked downloaded. It will be retained for ${mediaStorage?.retentionHours ?? 24} hours.`);
      await loadMedia();
    } catch (cause) {
      setMediaError(cause instanceof Error ? cause.message : "Could not confirm the browser download.");
    }
  }

  async function deleteMedia(item: MediaItem) {
    if (!window.confirm(`Permanently delete ${item.filename} from temporary workstation storage?`)) return;
    try {
      const token = await getIdToken();
      if (!token) throw new Error("Your session expired. Sign in again to manage media.");
      await mediaRequest(`/media/${encodeURIComponent(item.id)}`, "DELETE", token);
      setConfirmDownloads((current) => current.filter((id) => id !== item.id));
      setNotice(`${item.filename} was deleted from temporary storage. The original application output was not changed.`);
      await loadMedia();
    } catch (cause) {
      setMediaError(cause instanceof Error ? cause.message : "Could not delete the media item.");
    }
  }

  function previewMedia(item: MediaItem) {
    const studioUrl = process.env.NEXT_PUBLIC_STUDIO_URL ?? "https://studio.fynlop.com";
    window.open(`${studioUrl}/api/manage/media/${encodeURIComponent(item.id)}/preview`, "_blank", "noopener,noreferrer");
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
  const filteredMedia = media.filter((item) => {
    const matchesCategory = mediaCategory === "all" || item.category === mediaCategory;
    const search = mediaSearch.trim().toLowerCase();
    const matchesSearch = !search || `${item.filename} ${item.application}`.toLowerCase().includes(search);
    return matchesCategory && matchesSearch;
  });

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

          {active === "Media Library" && (
            <>
              <section className="workspace-intro"><span className="eyebrow">EC2 TEMPORARY STORAGE</span><h2>Fynlop Media Library</h2><p>Generated files are copied from configured application output folders to temporary storage on the workstation EBS volume. Downloads stream directly from the workstation to your device; no S3 storage is used.</p></section>
              {mediaStorage && (
                <>
                  <section className="metric-grid">
                    <Metric icon={HardDrive} label="EC2 disk used" value={`${mediaStorage.disk.usedPercent}%`} detail={`${formatBytes(mediaStorage.disk.usedBytes)} of ${formatBytes(mediaStorage.disk.totalBytes)}`} />
                    <Metric icon={Download} label="Available disk" value={formatBytes(mediaStorage.disk.availableBytes)} detail="Free on the workstation filesystem" />
                    <Metric icon={FolderOpen} label="Temporary media" value={formatBytes(mediaStorage.temporaryStorage.bytes)} detail={`${mediaStorage.temporaryStorage.items} indexed files`} />
                    <Metric icon={FileText} label="Storage health" value={mediaStorage.generationAllowed ? "Available" : "Critical"} detail={`Generation threshold: ${mediaStorage.criticalFreeGiB} GiB free`} />
                  </section>
                  {mediaStorage.warnings.map((threshold) => (
                    <section className={`storage-warning storage-warning-${threshold}`} key={threshold} role="status">
                      <HardDrive size={19} />
                      <div><strong>{threshold}% disk usage warning</strong><p>The workstation filesystem is {mediaStorage.disk.usedPercent}% used. Review temporary outputs and available disk capacity.</p></div>
                    </section>
                  ))}
                  {!mediaStorage.generationAllowed && (
                    <section className="storage-warning storage-warning-90" role="alert">
                      <HardDrive size={19} />
                      <div><strong>Critical free-space threshold reached</strong><p>New generation should be paused. Automatic blocking at the AI application endpoints is not active until the workstation reverse-proxy guard is installed.</p></div>
                    </section>
                  )}
                </>
              )}
              {mediaError && <div className="error-panel">{mediaError}<button onClick={() => void loadMedia()}><SlidersHorizontal size={16} /> Retry</button></div>}
              <section className="media-toolbar">
                <label className="media-search"><Search size={16} /><input value={mediaSearch} onChange={(event) => setMediaSearch(event.target.value)} placeholder="Search filenames or applications" /></label>
                <select aria-label="Filter by category" value={mediaCategory} onChange={(event) => setMediaCategory(event.target.value)}>
                  <option value="all">All categories</option>
                  {["Images", "Videos", "Music", "Audio", "Voice", "AI-Writing", "Projects"].map((category) => <option key={category} value={category}>{category}</option>)}
                </select>
                <button onClick={() => void loadMedia()} disabled={mediaLoading}><SlidersHorizontal size={15} />{mediaLoading ? "Scanning..." : "Rescan outputs"}</button>
              </section>
              {mediaLoading && <div className="loading-panel"><span className="loader" /> Scanning configured application output folders</div>}
              {!mediaLoading && filteredMedia.length === 0 && <div className="offline-panel">No media matches this filter. Use Rescan outputs after source folders have been configured.</div>}
              <section className="media-grid">
                {filteredMedia.map((item) => {
                  const canPreview = item.mimeType.startsWith("image/") || item.mimeType.startsWith("audio/") || item.mimeType.startsWith("video/");
                  const progress = downloadProgress[item.id];
                  return (
                    <article className="media-card" key={item.id}>
                      {canPreview ? (
                        <button className="media-preview" onClick={() => previewMedia(item)} aria-label={`Preview ${item.filename}`}>
                          {item.mimeType.startsWith("image/") ? <Image src={`${process.env.NEXT_PUBLIC_STUDIO_URL ?? "https://studio.fynlop.com"}/api/manage/media/${encodeURIComponent(item.id)}/preview`} alt={item.filename} width={480} height={300} unoptimized loading="lazy" crossOrigin="use-credentials" /> : <span>{item.mimeType.startsWith("video/") ? <Video size={30} /> : <AudioLines size={30} />}<small>Open preview</small></span>}
                        </button>
                      ) : <div className="media-document"><FileText size={28} /><span>{item.category}</span></div>}
                      <div className="media-card-content">
                        <h3 title={item.filename}>{item.filename}</h3>
                        <p>{item.category} · {item.application}</p>
                        <p>{formatBytes(item.size)} · {new Date(item.createdAt).toLocaleString()}</p>
                        <p className="media-item-state">{item.status === "downloaded" ? `Downloaded · retained for ${mediaStorage?.retentionHours ?? 24} hours` : item.status === "download_started" ? "Download started · retained until confirmed" : "Stored on workstation"}</p>
                        {progress !== undefined && progress !== null && <div className="download-progress"><div><span>Streaming download</span><span>{progress}%</span></div><progress max="100" value={progress} /></div>}
                        <div className="media-actions">
                          {canPreview && <button onClick={() => previewMedia(item)}>Preview</button>}
                          <button disabled={progress !== undefined} onClick={() => void downloadMedia(item)}><Download size={14} /> Download</button>
                          {confirmDownloads.includes(item.id) && <button onClick={() => void confirmDownload(item)}><Check size={14} /> Confirm complete</button>}
                          <button className="media-delete" onClick={() => void deleteMedia(item)}><Trash2 size={14} /> Delete</button>
                        </div>
                      </div>
                    </article>
                  );
                })}
              </section>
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
