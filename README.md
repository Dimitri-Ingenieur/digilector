# digilector

> **End the silence of the slides.**

*Turn a PowerPoint deck and its speaker notes into a narrated lecture video for self-study –
a voice of your choice, a pointer that follows the talk, 100 % local and offline.*

[Deutsch](README.de.md)

digilector is made for learning: instead of reading through slides and notes, you watch and
listen. Every slide is shown while its notes are spoken, and the bullet, table row, figure or box
that is currently being talked about gets highlighted. No cloud, no Docker: digilector runs on
your own machine and only talks to services on localhost or your LAN.

![Highlight styles: box, spotlight, laser dot, box + dot](docs/styles.png)

## Features

- **Slides as they are:** rendered from the PPTX with LibreOffice, or from your own PDF export
  of PowerPoint for a pixel-exact look. Hidden slides are skipped.
- **Speaker text** from the slide notes or from a separate text file.
- **A voice of your choice:** [Fish Audio Drama 3](https://huggingface.co/fishaudio/drama-3) via the
  local fish-speech server – with a 10–30 s reference sample (your own voice or a synthetic one) or
  with a voice the model picks itself – or any other TTS through a command hook.
- **Knows what you are talking about:** a local LLM (any OpenAI-compatible server such as vLLM or
  llama.cpp's `llama-server`) maps every sentence to a slide element, optionally looking at the
  slide image. Without an LLM, keyword matching takes over.
- **Precise geometry:** single bullets (also when they wrap), table rows, pictures, charts and
  shapes inside (scaled) groups – taken from the rendered page, not guessed.
- **Highlight styles:** box, spotlight, moving laser dot, or box + dot.
- **Manual control:** markers in the speaker text override the automatic matching.
- **Exact sync:** sentence-level TTS, frame-accurate audio/video, subtitles (SRT + MP4 track),
  loudness normalization.
- **Fast re-runs:** TTS per sentence and video per slide are cached; only changes are recomputed.
- **GPU friendly:** starts the TTS/LLM services on demand and stops them afterwards, so each stage
  gets the full VRAM.
- **Optional avatar:** overlay a talking-head video generated from the narration.
- **Marked as AI-generated:** every video carries a metadata note; `AI_LABEL` adds a visible one.

## Purpose and responsible use

digilector is a tool for **self-study**: it turns slide decks into narrated videos so you can learn
by watching and listening.

- **Voices and faces:** Only clone your own voice or a voice whose owner has explicitly agreed. A
  person's voice is personal data and protected by their personality rights; using it without
  permission can be unlawful. The same applies to the portrait for an avatar. You do not need a
  real person's voice at all: without a sample, the TTS model picks a voice of its own, or you can
  design a synthetic voice (for example with Qwen3-TTS VoiceDesign) and use it as the reference
  sample.
- **No impersonation, no deception:** Do not use digilector to make it appear that a real person
  said something they did not say, and do not pass generated videos off as recordings of a real
  talk.
- **Slides:** Only process material you are allowed to use. Videos made from other people's slides
  are for your personal study; do not publish them without the rights holder's permission.
- **Sharing videos:** Purely personal, non-professional use is outside the scope of the EU AI Act.
  If you use generated videos professionally (teaching, company, monetized channels), Art. 50(4) of
  the EU AI Act requires since 2 August 2026 that deep fakes – such as a cloned real voice or the
  avatar of a real person – are clearly disclosed as AI-generated; a note in the file metadata
  alone is not enough. `AI_LABEL` adds a visible note – good practice whenever you share a video.
- **No warranty:** digilector is provided "as is" (see [LICENSE](LICENSE)). You are responsible for
  how you use it and for the content you create. This section is not legal advice.

## How it works

1. Read the PPTX (python-pptx): shapes, groups, tables, pictures, notes.
2. Render PDF → PNG (LibreOffice, Poppler) and take line-level text boxes from the PDF.
3. Split the notes into sentences and match each sentence to an element (LLM, keywords or markers).
4. Synthesize every sentence, assemble per-slide audio with pauses → exact timings.
5. Render each slide with FFmpeg (`drawbox`, `overlay` + `sendcmd`), concatenate, mux audio and subtitles.

## Requirements

- Linux, Python ≥ 3.10, FFmpeg, LibreOffice Impress, Poppler (`pdftoppm`, `pdftotext`)
- Voice: NVIDIA GPU with ≥ 48 GB VRAM for Drama 3 – or any other TTS via `TTS=cmd`
- Matching (optional): a local OpenAI-compatible LLM server; a multimodal model enables `LLM_VISION=1`
- German and English speaker texts are supported (sentence splitting knows both)

## Installation

This is the only step that needs internet access.

```bash
# system packages (Debian/Ubuntu)
sudo apt install libreoffice-impress poppler-utils ffmpeg \
                 fonts-crosextra-carlito fonts-crosextra-caladea

# digilector
git clone https://github.com/Dimitri-Ingenieur/digilector.git && cd digilector
pip install .                    # installs the `digilector` command (only dependency: python-pptx)
cp digilector.env.example digilector.env    # then adjust the paths
```

**Voice (fish-speech + Drama 3)** – in its own conda environment, so it does not touch other
PyTorch stacks:

```bash
sudo apt install portaudio19-dev libsox-dev
git clone https://github.com/fishaudio/fish-speech.git ~/fish-speech && cd ~/fish-speech
conda create -n fish python=3.12 -y && conda activate fish
pip install --extra-index-url https://download.pytorch.org/whl/cu129 -e ".[cu129]"
hf download fishaudio/drama-3 --local-dir checkpoints/drama-3
# if checkpoints/drama-3 contains no codec.pth: hf download fishaudio/s2-pro --local-dir checkpoints/s2-pro
```

Optional voice sample: record 10–30 s of clean speech as `sample.wav` – your own voice or a
synthetic one, see [Purpose and responsible use](#purpose-and-responsible-use) – and put the
verbatim transcript into `sample.txt` next to it. The sample is sent with every request, no
registration on the server needed. Without a sample the model picks a voice of its own, which may
vary between sentences.

## Quick test (no GPU)

```bash
tests/smoke_test.sh            # builds examples/demo_deck.py and renders it with dummy audio
```

## Usage

```bash
# 1) check the matching first (fast, no TTS)
DEBUG=1 STOP_AFTER=map ./digilector.sh lecture.pptx
#    lecture_digilector/mapping.tsv      sentence -> element
#    lecture_digilector/debug/sNNN.png   slides with element numbers

# 2) fix what is wrong with markers in the speaker text (see below)

# 3) render the video
./digilector.sh lecture.pptx                     # -> lecture.mp4 + lecture.srt
./digilector.sh lecture.pptx --pdf lecture.pdf   # PDF exported from PowerPoint
./digilector.sh lecture.pptx --notes notes.txt   # speaker text from a file ("--- 3" per slide)
```

`digilector.sh` reads `digilector.env` and starts Drama 3 for the TTS stage only. The plain
`digilector` command takes the same environment variables.

### Markers

Put them anywhere in a sentence; they apply from that sentence until the next marker.

| Marker | Effect |
|---|---|
| `[[cathode]]` | highlight the element that contains this text |
| `[[#4]]` | highlight element 4 (numbers from `DEBUG=1`) |
| `[[-]]` | highlight nothing |
| `[[auto]]` | back to automatic matching |

## Configuration

All options are environment variables (full list in the header of `digilector.py`):

| Variable | Default | Meaning |
|---|---|---|
| `STYLE` | `box` | `box`, `spot` (dim the rest), `dot` (laser pointer), `both` |
| `MAP` | `auto` | `auto` (LLM if available), `llm`, `lexical`, `none` |
| `LLM_URL` / `LLM_SERVER` | `127.0.0.1:8000/v1` / – | LLM endpoint / start command if digilector should run it |
| `LLM_VISION` | `0` | also send the slide image with numbered elements |
| `TTS` | `fish` | `fish`, `cmd` (`TTS_CMD`, text on stdin, `{out}` = WAV), `dummy` |
| `TTS_URL` / `TTS_SERVER` | `127.0.0.1:8090` / – | TTS endpoint / start command |
| `TTS_REF_WAV` | – | optional voice sample (transcript in `.txt` next to it or `TTS_REF_TEXT`) |
| `AI_LABEL` / `AI_LABEL_POS` | – / `bl` | visible note in the video, e.g. `AI-generated voice` / corner `tl` `tr` `bl` `br` (`tl` with `SUBS=burn`) |
| `PAUSE_START` `PAUSE_SENT` `PAUSE_END` | `0.5` `0.35` `0.8` | pauses in seconds |
| `SUBS` | `soft` | `soft` (MP4 track), `burn`, `off` |
| `W` `H` `FPS` | `1920` `1080` `30` | video format |
| `VENC` | `auto` | `h264_nvenc` if available, else `libx264` |
| `AVATAR` | – | talking-head video to overlay |
| `DEBUG` / `STOP_AFTER` | `0` / – | debug images / stop after `extract`, `map` or `tts` |

## Offline by design

- digilector only connects to localhost/LAN addresses and aborts otherwise (`ALLOW_REMOTE=1` overrides).
- Services started by digilector get `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1` and
  `VLLM_NO_USAGE_STATS=1`.
- If a service already answers at its URL, digilector uses it and leaves it running. Keep in mind
  that Drama 3 needs ≥ 48 GB VRAM next to it – stop a resident vLLM or let digilector start the LLM
  via `LLM_SERVER`, then the stages run one after another.
- If everything is cached, no service is started at all.

## Avatar (optional)

Generate a talking head from `lecture_digilector/narration.wav` and a portrait locally (for example
in ComfyUI), then:

```bash
AVATAR=avatar.mp4 AVATAR_H=320 AVATAR_POS=br ./digilector.sh lecture.pptx
```

Only the final assembly is re-encoded. A shorter avatar clip (e.g. just the intro) disappears when
it ends.

## Limitations

- PowerPoint animations are not replayed; each slide is shown in its final state.
- LibreOffice rendering is close to PowerPoint but not identical – Carlito/Caladea fix
  Calibri/Cambria layouts, `--pdf` gives the exact look.
- `TTS_EXPAND` expands common German abbreviations ("z. B.") before synthesis; set it to `0` if
  that is not wanted.

## Troubleshooting

| Message | Cause |
|---|---|
| `TTS server exited … out of memory` | another GPU service (e.g. vLLM) holds the VRAM |
| `… URL … is not local` | the URL points to the internet; use a local service |
| `LibreOffice produced no PDF` | another soffice instance is running |
| wrong highlights | check `mapping.tsv` and the debug images, set markers, try `LLM_VISION=1` |

Server logs are in the work folder (`tts_server.log`, `llm_server.log`).

## License

MIT, see [LICENSE](LICENSE). Models and tools used with digilector come with their own licenses
(Drama 3: Fish Audio Community License). Please read
[Purpose and responsible use](#purpose-and-responsible-use) before you clone a voice or share a video.

## Acknowledgements

[python-pptx](https://github.com/scanny/python-pptx), [LibreOffice](https://www.libreoffice.org),
[Poppler](https://poppler.freedesktop.org), [FFmpeg](https://ffmpeg.org),
[fish-speech](https://github.com/fishaudio/fish-speech). The idea of a cursor that follows the talk
was inspired by [Paper2Video](https://github.com/showlab/Paper2Video).
