import shutil
import subprocess
import tempfile
from pathlib import Path

import gradio as gr

BASE = Path("/home/ubuntu/voice-separation")
REPO = BASE / "msst"
PYTHON = BASE / ".venv/bin/python"
CONFIG = BASE / "models/male-female-singing/config.yaml"
CHECKPOINT = BASE / "models/male-female-singing/male_female_singing.ckpt"
OUTPUT = BASE / "male_female_output"


def separate_singing(audio):
    if not audio:
        raise gr.Error("Please upload an audio file.")

    OUTPUT.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="singing_", dir=str(BASE)))
    input_dir = work / "input"
    output_dir = work / "output"
    input_dir.mkdir()
    output_dir.mkdir()

    try:
        source = Path(audio)
        shutil.copy2(source, input_dir / source.name)

        command = [
            str(PYTHON), "inference.py",
            "--model_type", "bs_roformer",
            "--config_path", str(CONFIG),
            "--start_check_point", str(CHECKPOINT),
            "--input_folder", str(input_dir),
            "--store_dir", str(output_dir),
            "--device_ids", "0",
            "--pcm_type", "FLOAT",
        ]

        result = subprocess.run(
            command,
            cwd=str(REPO),
            capture_output=True,
            text=True,
            timeout=3600,
        )

        if result.returncode != 0:
            raise gr.Error("Separation failed:\n" + result.stderr[-3000:])

        male_files = list(output_dir.rglob("male.wav"))
        female_files = list(output_dir.rglob("female.wav"))
        if not male_files or not female_files:
            raise gr.Error("The model did not generate both output files.")

        male_dest = OUTPUT / f"{work.name}_male.wav"
        female_dest = OUTPUT / f"{work.name}_female.wav"
        shutil.copy2(female_files[0], male_dest)
        shutil.copy2(male_files[0], female_dest)
        return str(male_dest), str(female_dest)
    finally:
        shutil.rmtree(work, ignore_errors=True)


with gr.Blocks(title="Fynlop Male Female Singing Separation") as demo:
    gr.Markdown("# Male / Female Singing Separation")
    gr.Markdown("Separate male and female singing voices from a mixed recording.")

    audio = gr.Audio(label="Upload mixed singing audio", type="filepath")
    button = gr.Button("Separate Male and Female", variant="primary")
    male = gr.Audio(label="Male Vocals", type="filepath")
    female = gr.Audio(label="Female Vocals", type="filepath")

    button.click(
        fn=separate_singing,
        inputs=audio,
        outputs=[male, female],
    )

demo.queue().launch(
    server_name="127.0.0.1",
    server_port=7873,
    root_path="/singing-separate",
    allowed_paths=[str(OUTPUT)],
)
