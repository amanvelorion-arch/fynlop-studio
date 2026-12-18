export const AI_APPLICATIONS = [
  { id: "comfyui", name: "ComfyUI", port: 8188, route: "https://studio.fynlop.com/comfyui/", category: "image", description: "Image and video workflows" },
  { id: "music", name: "ACE-Step Music", port: 7860, route: "https://studio.fynlop.com/music/", category: "music", description: "ACE-Step text-to-music" },
  { id: "voice", name: "RVC Voice", port: 7865, route: "https://studio.fynlop.com/voice/", category: "voice", description: "Retrieval-based voice conversion" },
  { id: "tts", name: "Fish Audio S2-Pro", port: 7867, route: "https://studio.fynlop.com/tts/ui", category: "voice", description: "Expressive text-to-speech and voice cloning" },
  { id: "separate", name: "UVR Vocal Separation", port: 7868, route: "https://studio.fynlop.com/separate/", category: "voice", description: "Separate vocals and instrumentals" },
  { id: "singing_separate", name: "Male / Female Singing Separation", port: 7873, route: "https://studio.fynlop.com/singing-separate/", category: "voice", description: "BS-RoFormer male and female vocal separation" },
  { id: "speech_separate", name: "Speech Separation", port: 7872, route: "https://studio.fynlop.com/speech-separate/", category: "voice", description: "SepFormer two-speaker speech separation" },
  { id: "write", name: "Fynlop AI Writer Studio", port: 7869, route: "https://studio.fynlop.com/write/", category: "writing", description: "Creative writing powered by Qwen3.5 9B" },
  { id: "audiogen", name: "AudioGen", port: 7870, route: "https://studio.fynlop.com/audiogen/", category: "audio", description: "Text-to-audio generation" },
  { id: "musicgen", name: "MusicGen Medium", port: 7871, route: "https://studio.fynlop.com/musicgen/", category: "music", description: "MusicGen text-to-music" },
] as const;

export type AppId = (typeof AI_APPLICATIONS)[number]["id"];
export type AppState = "running" | "stopped" | "starting" | "stopping" | "failed" | "unreachable";

export function isAppId(value: string): value is AppId {
  return AI_APPLICATIONS.some((app) => app.id === value);
}
