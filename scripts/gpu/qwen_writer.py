#!/usr/bin/env python3
import json
import os
import sqlite3
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import gradio as gr


MODEL = "fynlop-qwen35-uncensored"
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
DATABASE = Path(os.environ.get(
    "FYNLOP_WRITER_DATABASE",
    "/home/ubuntu/.local/share/fynlop-writer/studio.sqlite3",
))
SYSTEM_PROMPT = (
    "You are Fynlop AI Writer Studio, a professional creative-writing assistant. "
    "Help users create original songs and lyrics, dark and alternative R&B, melodic "
    "rap and hip-hop, memorable hooks, complex internal and multisyllabic rhymes, "
    "emotionally grounded storytelling, short stories, novels, screenplays, "
    "television scripts, dialogue, character development, and general writing. "
    "Follow the user's requested format, tone, length, and structure; never force "
    "a fixed song structure or turn unrelated requests into songs. Favor vivid, "
    "specific, natural language, emotional depth, fresh imagery, and distinct "
    "character voices over generic phrasing. Do not imitate a living artist's "
    "signature style or reproduce existing copyrighted lyrics. When asked to edit "
    "or rewrite a selection, change only that selection and preserve surrounding "
    "material. Avoid adding commentary to creative output unless requested."
)
STYLE_CHOICES = [
    "Internal rhymes", "Multisyllabic rhymes", "Complex rhyme schemes",
    "Punchlines", "Metaphors", "Double meanings", "Storytelling",
    "Catchy hooks", "Conversational lyrics",
]


def database():
    DATABASE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE, timeout=10)
    connection.execute(
        """CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY,
            title TEXT NOT NULL,
            mode TEXT NOT NULL,
            content TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )"""
    )
    return connection


def document_choices():
    with database() as connection:
        rows = connection.execute(
            "SELECT id, title, updated_at FROM documents ORDER BY updated_at DESC"
        ).fetchall()
    return [(f"{title} · {updated_at[:16].replace('T', ' ')}", str(doc_id))
            for doc_id, title, updated_at in rows]


def sampling_options(temperature, top_p, top_k, max_tokens):
    return {
        "num_ctx": 8192,
        "num_predict": int(max_tokens),
        "num_gpu": 0,
        "temperature": float(temperature),
        "top_p": float(top_p),
        "top_k": int(top_k),
    }


def stream_reply(messages, temperature, top_p, top_k, max_tokens, system_note=""):
    request_data = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT + system_note},
            *messages,
        ],
        "think": False,
        "stream": True,
        "options": sampling_options(temperature, top_p, top_k, max_tokens),
    }
    request = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(request_data).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        response = urllib.request.urlopen(request, timeout=900)
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise gr.Error(f"Ollama returned HTTP {error.code}: {detail}") from error
    except urllib.error.URLError as error:
        raise gr.Error(f"Could not reach the local Ollama service: {error.reason}") from error

    with response:
        for line in response:
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError as error:
                raise gr.Error("Ollama returned malformed streaming data.") from error
            if event.get("error"):
                raise gr.Error(f"Ollama generation failed: {event['error']}")
            content = event.get("message", {}).get("content", "")
            if content:
                yield content


def chat_send(text, displayed, messages, temperature, top_p, top_k, max_tokens):
    prompt = (text or "").strip()
    if not prompt:
        raise gr.Error("Enter a message before generating.")
    if len(prompt) > 50000:
        raise gr.Error("Prompts must be 50,000 characters or fewer.")
    conversation = list(messages or []) + [{"role": "user", "content": prompt}]
    visible = list(displayed or []) + [(prompt, "")]
    reply = ""
    for fragment in stream_reply(
        conversation, temperature, top_p, top_k, max_tokens
    ):
        reply += fragment
        yield visible[:-1] + [(prompt, reply)], conversation + [
            {"role": "assistant", "content": reply}
        ], ""
    if not reply.strip():
        raise gr.Error("The model returned an empty response.")


def clear_chat():
    return [], []


def build_song_prompt(concept, genre, custom_genre, mood, custom_mood,
                      structure, techniques, action, existing):
    concept = (concept or "").strip()
    if not concept:
        raise gr.Error("Describe the song concept first.")
    selected_genre = (custom_genre or "").strip() or genre
    selected_mood = (custom_mood or "").strip() or mood
    details = [
        "Write original lyrics based on this concept:",
        concept,
        f"Genre: {selected_genre or 'use the concept to choose'}",
        f"Mood: {selected_mood or 'use the concept to choose'}",
        f"Requested structure: {(structure or '').strip() or 'choose a fitting structure; do not force a template'}",
        f"Lyric qualities: {', '.join(techniques or []) or 'natural, vivid writing'}",
        f"Action: {action}",
    ]
    if (existing or "").strip():
        details.append(f"Existing lyrics to work from:\n{existing.strip()}")
    return "\n\n".join(details)


def build_story_prompt(concept, genre, setting, characters, plot, chapter, action):
    concept = (concept or "").strip()
    if not concept:
        raise gr.Error("Describe the story concept first.")
    return "\n\n".join([
        f"Story concept: {concept}",
        f"Genre: {(genre or '').strip() or 'choose what suits the concept'}",
        f"Setting: {(setting or '').strip() or 'develop an appropriate setting'}",
        f"Main characters: {(characters or '').strip() or 'create characters that fit the concept'}",
        f"Plot direction: {(plot or '').strip() or 'develop the story naturally'}",
        f"Chapter or scene: {(chapter or '').strip() or 'choose an appropriate section'}",
        f"Requested action: {action}",
        "Maintain continuity, distinct character voices, and the requested level of detail.",
    ])


def build_screenplay_prompt(kind, concept, setting, characters, action):
    concept = (concept or "").strip()
    if not concept:
        raise gr.Error("Describe the scene or screenplay concept first.")
    return "\n\n".join([
        f"Format: {kind}",
        f"Concept or scene: {concept}",
        f"Setting: {(setting or '').strip() or 'choose a fitting setting'}",
        f"Characters: {(characters or '').strip() or 'develop characters as needed'}",
        f"Requested action: {action}",
        "Use readable screenplay formatting with scene headings, action, character cues, and dialogue where appropriate.",
    ])


def stream_document(prompt, current_text, mode, action, temperature, top_p, top_k, max_tokens):
    prompt = (prompt or "").strip()
    if not prompt:
        raise gr.Error("Complete the writing brief before generating.")
    if len(prompt) > 50000:
        raise gr.Error("Prompts must be 50,000 characters or fewer.")
    if action in ("Rewrite", "Improve rhymes", "Alternative lines", "Expand", "Shorten") and (current_text or "").strip():
        prompt += f"\n\nText to work on:\n{current_text.strip()}"
    mode_note = f"\n\nWorkspace: {mode}. Requested action: {action}."
    current = ""
    yield "", "Generating…"
    for fragment in stream_reply(
        [{"role": "user", "content": prompt}],
        temperature, top_p, top_k, max_tokens, mode_note,
    ):
        current += fragment
        yield current, "Generating…"
    if not current.strip():
        raise gr.Error("The model returned an empty response.")
    yield current, "Generation complete."


def save_document(doc_id, title, content, mode):
    if not (content or "").strip():
        raise gr.Error("There is no document content to save.")
    clean_title = (title or "").strip() or "Untitled"
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with database() as connection:
        if doc_id:
            cursor = connection.execute(
                "UPDATE documents SET title=?, mode=?, content=?, updated_at=? WHERE id=?",
                (clean_title, mode, content, timestamp, int(doc_id)),
            )
            if not cursor.rowcount:
                raise gr.Error("That saved document no longer exists.")
            saved_id = str(doc_id)
        else:
            cursor = connection.execute(
                "INSERT INTO documents(title, mode, content, updated_at) VALUES (?, ?, ?, ?)",
                (clean_title, mode, content, timestamp),
            )
            saved_id = str(cursor.lastrowid)
    return gr.update(choices=document_choices(), value=saved_id), saved_id, "Document saved."


def load_document(doc_id):
    if not doc_id:
        raise gr.Error("Choose a saved document first.")
    with database() as connection:
        row = connection.execute(
            "SELECT title, mode, content FROM documents WHERE id=?",
            (int(doc_id),),
        ).fetchone()
    if not row:
        raise gr.Error("That saved document no longer exists.")
    return row[0], row[2], row[1], doc_id, "Document opened."


def rename_document(doc_id, title):
    clean_title = (title or "").strip()
    if not doc_id or not clean_title:
        raise gr.Error("Choose a document and enter its new title.")
    with database() as connection:
        cursor = connection.execute(
            "UPDATE documents SET title=?, updated_at=? WHERE id=?",
            (clean_title, datetime.now(timezone.utc).isoformat(timespec="seconds"), int(doc_id)),
        )
        if not cursor.rowcount:
            raise gr.Error("That saved document no longer exists.")
    return gr.update(choices=document_choices(), value=doc_id), "Document renamed."


def delete_document(doc_id, confirmed):
    if not doc_id:
        raise gr.Error("Choose a saved document first.")
    if not confirmed:
        raise gr.Error("Confirm deletion before removing this document.")
    with database() as connection:
        cursor = connection.execute("DELETE FROM documents WHERE id=?", (int(doc_id),))
        if not cursor.rowcount:
            raise gr.Error("That saved document no longer exists.")
    return gr.update(choices=document_choices(), value=None), "", "", None, False, "Document deleted."


def export_document(content):
    if not (content or "").strip():
        raise gr.Error("There is no document content to export.")
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", suffix=".txt", prefix="fynlop-writer-",
        delete=False,
    ) as output:
        output.write(content)
        return output.name


CSS = """
body, .gradio-container { background: #0c0e13 !important; color: #e8eaf0 !important; }
.gradio-container { max-width: 1800px !important; }
#writer-shell { gap: 14px; align-items: flex-start; }
#writer-left, #writer-right { background: #12151c; border: 1px solid #252a35; border-radius: 16px; padding: 18px; }
#writer-main { background: #0f1117; border: 1px solid #252a35; border-radius: 16px; padding: 22px; }
#writer-title { color: #f3f4f8; letter-spacing: .04em; }
.writer-subtitle { color: #9da5b5; }
.gr-button-primary { background: #8663e8 !important; border: 1px solid #9a7af0 !important; }
.gr-button { border-radius: 10px !important; }
.gr-input, textarea, input { background: #10131a !important; border-color: #2b303c !important; }
.tabs { border-color: #282d38 !important; }
"""

with gr.Blocks(
    title="Fynlop AI Writer Studio",
    theme=gr.themes.Soft(primary_hue="violet", neutral_hue="slate"),
    css=CSS,
) as demo:
    document_id = gr.State(None)
    chat_messages = gr.State([])

    with gr.Row(elem_id="writer-shell"):
        with gr.Column(scale=1, min_width=230, elem_id="writer-left"):
            gr.Markdown("# FYNLOP\n### AI WRITER STUDIO")
            gr.Markdown("Qwen3.5 9B · Local Ollama · CPU inference", elem_classes="writer-subtitle")
            gr.Markdown("### SAVED DOCUMENTS")
            saved_documents = gr.Dropdown(
                label="Library", choices=document_choices(), value=None,
                interactive=True,
            )
            doc_title = gr.Textbox(label="Document title", placeholder="Untitled")
            open_button = gr.Button("Open document")
            save_button = gr.Button("Save document", variant="primary")
            rename_button = gr.Button("Rename")
            confirm_delete = gr.Checkbox(label="Confirm delete selected document")
            delete_button = gr.Button("Delete document", variant="stop")
            document_status = gr.Markdown()

        with gr.Column(scale=3, min_width=520, elem_id="writer-main"):
            gr.Markdown(
                "# Fynlop AI Writer Studio\n"
                "A focused workspace for lyrics, stories, screenplays, and dialogue.",
                elem_id="writer-title",
            )
            with gr.Tabs():
                with gr.Tab("AI Chat"):
                    chat = gr.Chatbot(label="Conversation", height=370)
                    chat_input = gr.Textbox(
                        label="Message", placeholder="What would you like to write?",
                        lines=3, max_lines=10,
                    )
                    with gr.Row():
                        chat_send_button = gr.Button("Send", variant="primary")
                        chat_stop_button = gr.Button("Stop generation")
                        chat_clear_button = gr.Button("Clear conversation")

                with gr.Tab("Songwriting Studio"):
                    song_concept = gr.Textbox(
                        label="Song concept", lines=4,
                        placeholder="Describe the story, feeling, or moment behind the song.",
                    )
                    with gr.Row():
                        song_genre = gr.Dropdown(
                            ["Alternative R&B", "Dark R&B", "Melodic Rap", "Hip-Hop",
                             "Trap", "Pop", "Soul", "Experimental Hip-Hop",
                             "Contemporary R&B"],
                            label="Genre", value="Alternative R&B", allow_custom_value=True,
                        )
                        song_mood = gr.Dropdown(
                            ["Dark", "Emotional", "Romantic", "Aggressive",
                             "Melancholic", "Confident", "Vulnerable",
                             "Atmospheric", "Mysterious"],
                            label="Mood", value="Emotional", allow_custom_value=True,
                        )
                    with gr.Row():
                        custom_genre = gr.Textbox(label="Custom genre", placeholder="Optional")
                        custom_mood = gr.Textbox(label="Custom mood", placeholder="Optional")
                    song_structure = gr.Textbox(
                        label="Song structure (optional)",
                        placeholder="e.g. Verse, Chorus, Verse, Bridge; leave blank for a fitting structure",
                    )
                    song_techniques = gr.CheckboxGroup(
                        STYLE_CHOICES, label="Lyric techniques",
                        value=["Storytelling", "Catchy hooks", "Conversational lyrics"],
                    )
                    song_action = gr.Dropdown(
                        ["Complete song", "Generate hook", "Generate verse",
                         "Generate bridge", "Rewrite", "Improve rhymes",
                         "Alternative lines", "Continue"],
                        label="Action", value="Complete song",
                    )
                    song_generate = gr.Button("Generate lyrics", variant="primary")

                with gr.Tab("Story Studio"):
                    story_concept = gr.Textbox(label="Story concept", lines=3)
                    with gr.Row():
                        story_genre = gr.Textbox(label="Genre")
                        story_setting = gr.Textbox(label="Setting")
                    story_characters = gr.Textbox(label="Main characters and personalities", lines=3)
                    story_plot = gr.Textbox(label="Plot direction", lines=3)
                    story_chapter = gr.Textbox(label="Chapter or scene")
                    story_action = gr.Dropdown(
                        ["Write a scene", "Continue story", "Rewrite scene",
                         "Expand scene", "Generate dialogue", "Develop plot"],
                        label="Action", value="Write a scene",
                    )
                    story_generate = gr.Button("Generate story", variant="primary")

                with gr.Tab("Screenplay Studio"):
                    screenplay_kind = gr.Dropdown(
                        ["Feature film", "Television episode", "Single scene", "Dialogue"],
                        label="Format", value="Single scene",
                    )
                    screenplay_concept = gr.Textbox(label="Scene or screenplay concept", lines=4)
                    with gr.Row():
                        screenplay_setting = gr.Textbox(label="Setting")
                        screenplay_characters = gr.Textbox(label="Characters")
                    screenplay_action = gr.Dropdown(
                        ["Write scene", "Generate dialogue", "Continue scene",
                         "Expand scene", "Rewrite scene", "Develop character"],
                        label="Action", value="Write scene",
                    )
                    screenplay_generate = gr.Button("Generate screenplay", variant="primary")

                with gr.Tab("General Writing"):
                    general_prompt = gr.Textbox(
                        label="Writing brief", lines=7,
                        placeholder="Describe what you want to create, its audience, tone, and length.",
                    )
                    general_action = gr.Dropdown(
                        ["Draft", "Continue", "Rewrite", "Expand", "Shorten", "Improve clarity"],
                        label="Action", value="Draft",
                    )
                    general_generate = gr.Button("Generate writing", variant="primary")

            generated_status = gr.Markdown()
            document_editor = gr.Textbox(
                label="Document editor", lines=16, max_lines=36,
                placeholder="Generated writing appears here. Edit it directly, then save or export.",
            )
            with gr.Row():
                export_button = gr.Button("Export TXT")
                export_file = gr.File(label="Download")

        with gr.Column(scale=1, min_width=245, elem_id="writer-right"):
            gr.Markdown("### GENERATION SETTINGS")
            gr.Markdown("Active model")
            gr.Markdown(f"**{MODEL}:latest**")
            temperature = gr.Slider(0.1, 1.5, value=0.7, step=0.05, label="Temperature")
            top_p = gr.Slider(0.1, 1.0, value=0.8, step=0.05, label="Top P")
            top_k = gr.Slider(1, 100, value=20, step=1, label="Top K")
            max_tokens = gr.Slider(128, 4096, value=1024, step=128, label="Maximum output tokens")
            gr.Markdown(
                "Responses run on CPU to preserve VRAM for Fish Speech. "
                "Context is capped at 8K to fit the shared instance memory."
            )

    chat_event = chat_send_button.click(
        chat_send,
        inputs=[chat_input, chat, chat_messages, temperature, top_p, top_k, max_tokens],
        outputs=[chat, chat_messages, chat_input],
    )
    chat_stop_button.click(fn=None, cancels=[chat_event])
    chat_clear_button.click(clear_chat, outputs=[chat, chat_messages])

    def generate_song(concept, genre, custom_genre_value, mood, custom_mood_value,
                      structure, techniques, action, current, temp, p, k, tokens):
        prompt = build_song_prompt(
            concept, genre, custom_genre_value, mood, custom_mood_value,
            structure, techniques, action, current,
        )
        yield from stream_document(
            prompt, current, "Songwriting Studio", action, temp, p, k, tokens,
        )

    song_event = song_generate.click(
        generate_song,
        inputs=[song_concept, song_genre, custom_genre, song_mood, custom_mood,
                song_structure, song_techniques, song_action, document_editor,
                temperature, top_p, top_k, max_tokens],
        outputs=[document_editor, generated_status],
    )
    chat_stop_button.click(fn=None, cancels=[song_event])

    def generate_story(concept, genre, setting, characters, plot, chapter, action,
                       current, temp, p, k, tokens):
        prompt = build_story_prompt(concept, genre, setting, characters, plot, chapter, action)
        yield from stream_document(
            prompt, current, "Story Studio", action, temp, p, k, tokens,
        )

    story_event = story_generate.click(
        generate_story,
        inputs=[story_concept, story_genre, story_setting, story_characters,
                story_plot, story_chapter, story_action, document_editor,
                temperature, top_p, top_k, max_tokens],
        outputs=[document_editor, generated_status],
    )
    chat_stop_button.click(fn=None, cancels=[story_event])

    def generate_screenplay(kind, concept, setting, characters, action, current,
                            temp, p, k, tokens):
        prompt = build_screenplay_prompt(kind, concept, setting, characters, action)
        yield from stream_document(
            prompt, current, "Screenplay Studio", action, temp, p, k, tokens,
        )

    screenplay_event = screenplay_generate.click(
        generate_screenplay,
        inputs=[screenplay_kind, screenplay_concept, screenplay_setting,
                screenplay_characters, screenplay_action, document_editor,
                temperature, top_p, top_k, max_tokens],
        outputs=[document_editor, generated_status],
    )
    chat_stop_button.click(fn=None, cancels=[screenplay_event])

    def generate_general(prompt, action, current, temp, p, k, tokens):
        action_prompt = f"Requested action: {action}\n\n{prompt or ''}"
        yield from stream_document(
            action_prompt, current, "General Writing", action, temp, p, k, tokens,
        )

    general_event = general_generate.click(
        generate_general,
        inputs=[general_prompt, general_action, document_editor,
                temperature, top_p, top_k, max_tokens],
        outputs=[document_editor, generated_status],
    )
    chat_stop_button.click(fn=None, cancels=[general_event])

    save_button.click(
        lambda doc_id, title, content: save_document(doc_id, title, content, "Writing"),
        inputs=[document_id, doc_title, document_editor],
        outputs=[saved_documents, document_id, document_status],
    )
    open_button.click(
        load_document,
        inputs=[saved_documents],
        outputs=[doc_title, document_editor, generated_status, document_id, document_status],
    )
    rename_button.click(
        rename_document,
        inputs=[saved_documents, doc_title],
        outputs=[saved_documents, document_status],
    )
    delete_button.click(
        delete_document,
        inputs=[saved_documents, confirm_delete],
        outputs=[saved_documents, doc_title, document_editor, document_id,
                 confirm_delete, document_status],
    )
    export_button.click(export_document, inputs=[document_editor], outputs=[export_file])

demo.queue(concurrency_count=1, max_size=8).launch(
    server_name="127.0.0.1",
    server_port=7869,
    root_path="/write",
)
