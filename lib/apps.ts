export const AI_APPLICATIONS = [
  { id: "comfyui", name: "ComfyUI", port: 8188, route: "/comfyui/", category: "image", description: "Image and video workflows" },
  { id: "music", name: "ACE-Step Music", port: 7860, route: "/music/", category: "music", description: "ACE-Step text-to-music" },
  { id: "voice", name: "RVC Voice", port: 7865, route: "/voice/", category: "voice", description: "Retrieval-based voice conversion" },
  { id: "tts", name: "Qwen3 TTS", port: 7867, route: "/tts/", category: "voice", description: "Qwen3 text-to-speech" },
  { id: "separate", name: "UVR Vocal Separation", port: 7868, route: "/separate/", category: "voice", description: "Separate vocals and instrumentals" },
  { id: "write", name: "Qwen3 AI Writer", port: 7869, route: "/write/", category: "writing", description: "Local Qwen3 writing assistant" },
  { id: "audiogen", name: "AudioGen", port: 7870, route: "/audiogen/", category: "audio", description: "Text-to-audio generation" },
  { id: "musicgen", name: "MusicGen Medium", port: 7871, route: "/musicgen/", category: "music", description: "MusicGen text-to-music" },
] as const;

export type AppId = (typeof AI_APPLICATIONS)[number]["id"];
export type AppState = "running" | "stopped" | "starting" | "stopping" | "failed" | "unreachable";

export function isAppId(value: string): value is AppId {
  return AI_APPLICATIONS.some((app) => app.id === value);
}
