import gradio as gr
import torch
import torchaudio
import soundfile as sf
from speechbrain.inference.separation import SepformerSeparation
from pathlib import Path

MODEL = "/home/ubuntu/voice-separation/models/sepformer"
OUTPUT = "/home/ubuntu/voice-separation/sepformer_test_output"
Path(OUTPUT).mkdir(exist_ok=True)


def compatible_load(path, *args, **kwargs):
    audio, sr = sf.read(path, dtype="float32", always_2d=True)
    return torch.from_numpy(audio.T.copy()), sr


torchaudio.load = compatible_load

model = SepformerSeparation.from_hparams(
    source="speechbrain/sepformer-wsj02mix",
    savedir=MODEL,
    run_opts={"device": "cuda" if torch.cuda.is_available() else "cpu"},
)


def separate(audio):
    if audio is None:
        raise gr.Error("Upload an audio file.")

    waveform, sr = sf.read(audio, dtype="float32", always_2d=True)
    waveform = torch.from_numpy(waveform.T.copy())

    if waveform.shape[0] == 1:
        waveform = waveform.repeat(2, 1)

    if sr != 8000:
        waveform = torchaudio.functional.resample(waveform, sr, 8000)

    mixture = waveform.mean(dim=0).unsqueeze(0).to(
        next(model.mods.parameters()).device
    )

    with torch.no_grad():
        sources = model.separate_batch(mixture)

    results = []
    for i in range(2):
        path = f"{OUTPUT}/speaker_{i + 1}.wav"
        sf.write(path, sources[0, :, i].cpu().numpy(), 8000)
        results.append(path)

    return results[0], results[1]


with gr.Blocks(title="SepFormer Speech Separation") as demo:
    gr.Markdown("# SepFormer - Two Speaker Separation")
    audio = gr.Audio(type="filepath", label="Upload mixed speech")
    button = gr.Button("Separate Speakers", variant="primary")
    speaker1 = gr.Audio(label="Speaker 1", type="filepath")
    speaker2 = gr.Audio(label="Speaker 2", type="filepath")
    button.click(separate, audio, [speaker1, speaker2])

demo.queue().launch(
    server_name="127.0.0.1",
    server_port=7872,
    root_path="/speech-separate",
    allowed_paths=[OUTPUT],
)
