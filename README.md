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
  speech API of the local [audilekt](https://github.com/Dimitri-Ingenieur/audilekt) service – with a
  voice from its `voices/` folder (your own or a synthetic one) – or any other TTS through a command
  hook.
- **Quality control:** audilekt checks every sentence for silence, takes that are too short and
  endless loops, and generates it again if needed. Sentences still without a clean take are listed in
  `tts_warnings.tsv` and can be redone with `TTS_RETRY_WARNED=1`.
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
- **GPU friendly:** starts the TTS/LLM services on demand and stops them afterwards; audilekt frees
  its VRAM before the LLM starts and after the TTS stage, so each stage gets the full VRAM.
- **Optional avatar:** overlay a talking-head video generated from the narration.
- **Web interface:** upload the deck in the browser (also on a phone), choose voice and highlight,
  follow the progress, download the MP4.
- **Marked as AI-generated:** every video carries a metadata note; `AI_LABEL` adds a visible one.

## Purpose and responsible use

digilector is a tool for **self-study**: it turns slide decks into narrated videos so you can learn
by watching and listening.

- **Voices and faces:** Only clone your own voice or a voice whose owner has explicitly agreed. A
  person's voice is personal data and protected by their personality rights; using it without
  permission can be unlawful. The same applies to the portrait for an avatar. With audilekt the
  model never picks a voice of its own: every sentence is spoken with a voice from audilekt's
  `voices/` folder (or the sample in `TTS_REF_WAV`) – your own or a synthetic one. You do not need a
  real person's voice at all: design a synthetic voice (for example with Qwen3-TTS VoiceDesign) and
  put it there.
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
4. Synthesize every sentence (audilekt), assemble per-slide audio with pauses → exact timings.
5. Render each slide with FFmpeg (`drawbox`, `overlay` + `sendcmd`), concatenate, mux audio and subtitles.

## Requirements

- Linux, Python ≥ 3.10, FFmpeg, LibreOffice Impress, Poppler (`pdftoppm`, `pdftotext`)
- Voice: [audilekt](https://github.com/Dimitri-Ingenieur/audilekt) with Drama 3 (NVIDIA GPU with
  ≥ 48 GB VRAM) – or any other TTS via `TTS=cmd`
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

**Voice (audilekt + Drama 3):** install audilekt with Drama 3 as described in its
[README](https://github.com/Dimitri-Ingenieur/audilekt#installation), by default into `~/audilekt`
(otherwise set `AUDILEKT_DIR` and `AUDILEKT_PY` in `digilector.env`). Your voice goes into audilekt's
`voices/` folder as `name.wav` and `name.txt` (see [there](https://github.com/Dimitri-Ingenieur/audilekt#stimmen))
– your own voice or a synthetic one, see [Purpose and responsible use](#purpose-and-responsible-use) –,
then set `TTS_VOICE=name` in `digilector.env`. Without `TTS_VOICE` audilekt takes its first voice.
Instead, `TTS_REF_WAV` can send a sample (transcript in a `.txt` next to it) with every request;
audilekt accepts that only from localhost or with its token (`TTS_API_KEY`).

## Quick test (no GPU)

```bash
tests/smoke_test.sh            # builds examples/demo_deck.py and renders it with dummy audio
tests/speech_test.sh           # the audilekt client against a fake audilekt and a fake LLM
tests/web_test.sh              # the web interface against a fake audilekt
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

`digilector.sh` reads `digilector.env`. If audilekt is not running yet, it starts audilekt for the
TTS stage only; an audilekt that is already running (e.g. as a systemd service) is used and left
alone. The plain `digilector` command takes the same environment variables.

### Markers

Put them anywhere in a sentence; they apply from that sentence until the next marker.

| Marker | Effect |
|---|---|
| `[[cathode]]` | highlight the element that contains this text |
| `[[#4]]` | highlight element 4 (numbers from `DEBUG=1`) |
| `[[-]]` | highlight nothing |
| `[[auto]]` | back to automatic matching |

## Web interface

The same in the browser, also on a phone: upload a deck, choose voice and highlight, follow the
progress, watch the video and download it.

```bash
./digilector.sh --web            # then open http://<this machine>:8091 (audilekt has 8090)
```

- **Upload:** the PPTX with speaker notes, optionally the PDF export from PowerPoint, a speaker text
  (`.txt`, "--- 3" per slide) and an avatar video. Several decks at once become several jobs.
- **Settings:** voice (from audilekt's `voices/`), highlight style and color, matching, subtitles,
  video format; under "Weitere Einstellungen" the AI note, corner and height of the avatar, frame
  rate, subtitle language and pauses. The defaults come from `digilector.env`, the browser keeps your
  last choice.
- **Jobs:** one runs at a time (the GPU), the others wait. Each job shows its stage, progress and
  remaining time and can be cancelled; "Fortsetzen" continues where it stopped.
- **Result:** play it on the page, download the MP4, the subtitles, the narration ("Tonspur") and the
  mapping (sentence → element). Sentences audilekt warned about are listed with a jump to their
  position in the video; "Diese Sätze neu erzeugen" synthesizes only them again.
- **Avatar:** download the narration, make the talking head from it (e.g. in ComfyUI), then
  "Avatar hinzufügen" on the job: only the last step is computed again.
- **Fast re-runs:** "Neu mit den aktuellen Einstellungen" renders a job with the settings of the form.
  Speech and matching come from caches that all jobs share, so a corrected deck only costs the
  sentences that changed.

Jobs, their files and the caches are kept in `data/` (`WEB_DATA`) and deleted after 30 days
(`WEB_KEEP_DAYS`). Further settings: `WEB_HOST` (`0.0.0.0`), `WEB_PORT` (`8091`), `WEB_TITLE`,
`WEB_MAX_UPLOAD_MB` (`2048`), see `digilector.env.example`.

**Security:** there is no login, and the service listens on all network interfaces. Run it in a
trusted network only, or set `WEB_HOST=127.0.0.1` and use an SSH tunnel
(`ssh -L 8091:localhost:8091 <machine>`). As on audilekt's own page, everyone who can open it can have
texts spoken with the voices set up (audilekt's `voices/`, `TTS_REF_WAV`); voice samples cannot be
uploaded.

**As a service:** `~/.config/systemd/user/digilector.service`, adjust the path:

```ini
[Service]
ExecStart=/path/to/digilector/digilector.sh --web
# digilector web stops a running job itself, the job continues after the restart
KillMode=mixed
Restart=on-failure

[Install]
WantedBy=default.target
```

```bash
systemctl --user daemon-reload
systemctl --user enable --now digilector
loginctl enable-linger "$USER"
```

If python-pptx is installed in a conda environment, set its Python as `DIGILECTOR_PY` in
`digilector.env`: systemd does not activate the environment.

## Configuration

All options are environment variables (full list in the header of `digilector.py`):

| Variable | Default | Meaning |
|---|---|---|
| `STYLE` | `box` | `box`, `spot` (dim the rest), `dot` (laser pointer), `both` |
| `MAP` | `auto` | `auto` (LLM if available), `llm`, `lexical`, `none` |
| `LLM_URL` / `LLM_SERVER` | `127.0.0.1:8000/v1` / – | LLM endpoint / start command if digilector should run it |
| `LLM_VISION` | `0` | also send the slide image with numbered elements |
| `TTS` | `speech` | `speech` (audilekt), `cmd` (`TTS_CMD`, text on stdin, `{out}` = WAV), `dummy` |
| `TTS_URL` / `TTS_SERVER` | `http://127.0.0.1:8090/v1/audio/speech` / – | speech API of audilekt / start command if digilector should run it |
| `TTS_VOICE` | – | voice from audilekt's `voices/`; empty: audilekt's first voice |
| `TTS_REF_WAV` | – | voice sample sent instead of `TTS_VOICE` (transcript in `.txt` next to it or `TTS_REF_TEXT`) |
| `TTS_JOBS` | `8` | parallel requests (`cmd`, `dummy`: `1`); keep well below audilekt's `http_threads` (32) |
| `TTS_TIMEOUT` | `1500` | seconds per request; the first one after a pause loads the model |
| `TTS_RELEASE` | `1` | free audilekt's VRAM after the TTS stage; `0` keeps the model loaded (faster when iterating) |
| `TTS_RETRY_WARNED` | `0` | `1` synthesizes the sentences in `tts_warnings.tsv` again, the rest comes from the cache |
| `TTS_API_KEY` | – | Bearer token (`api_token` of audilekt), needed for `TTS_REF_WAV` and freeing the VRAM from another machine |
| `AI_LABEL` / `AI_LABEL_POS` | – / `bl` | visible note in the video, e.g. `AI-generated voice` / corner `tl` `tr` `bl` `br` (`tl` with `SUBS=burn`) |
| `PAUSE_START` `PAUSE_SENT` `PAUSE_END` | `0.5` `0.35` `0.8` | pauses in seconds |
| `SUBS` | `soft` | `soft` (MP4 track), `burn`, `off` |
| `W` `H` `FPS` | `1920` `1080` `30` | video format |
| `VENC` | `auto` | `h264_nvenc` if available, else `libx264` |
| `AVATAR` | – | talking-head video to overlay |
| `DEBUG` / `STOP_AFTER` | `0` / – | debug images / stop after `extract`, `map` or `tts` |

## Offline by design

- digilector only connects to localhost/LAN addresses and aborts otherwise (`ALLOW_REMOTE=1` overrides).
  audilekt runs locally too, on your own GPU.
- Services started by digilector get `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1` and
  `VLLM_NO_USAGE_STATS=1`.
- If a service already answers at its URL, digilector uses it and leaves it running.
- GPU: audilekt loads Drama 3 with the first sentence. digilector asks it to free the VRAM
  (`POST /api/backend/stop`) before it starts an LLM via `LLM_SERVER` and after the TTS stage, so the
  stages run one after another (`TTS_RELEASE=0` keeps the model loaded until audilekt unloads it when
  idle). A resident LLM (e.g. vLLM) must leave room for Drama 3 – or let digilector start the LLM via
  `LLM_SERVER`.
- If everything is cached, no service is contacted at all.

## Avatar (optional)

Generate a talking head from `lecture_digilector/narration.wav` and a portrait locally (for example
in ComfyUI), then:

```bash
AVATAR=avatar.mp4 AVATAR_H=320 AVATAR_POS=br ./digilector.sh lecture.pptx
```

Only the final assembly is re-encoded. A shorter avatar clip (e.g. just the intro) disappears when
it ends. In the [web interface](#web-interface): "Tonspur" downloads the narration, "Avatar
hinzufügen" adds the video to the job.

## Limitations

- PowerPoint animations are not replayed; each slide is shown in its final state.
- LibreOffice rendering is close to PowerPoint but not identical – Carlito/Caladea fix
  Calibri/Cambria layouts, `--pdf` gives the exact look.
- `TTS_EXPAND` expands common German abbreviations ("z. B.") before synthesis; set it to `0` if
  that is not wanted.

## Troubleshooting

| Message | Cause |
|---|---|
| `no TTS service answers at …` | audilekt is not running and `TTS_SERVER` is empty: start audilekt or set `AUDILEKT_DIR` / `TTS_SERVER` |
| `TTS HTTP 503: … eine Transkription läuft` | audilekt does not load Drama 3 while a transcription is running; try again later |
| `TTS HTTP 503: … GB frei, … GB nötig` | another GPU service (e.g. vLLM) holds the VRAM |
| `TTS HTTP 403: …` | voice sample (`TTS_REF_WAV`) from another machine: set `TTS_API_KEY` to the `api_token` of audilekt; with `… (enable_tts = 0)` speech is switched off in audilekt's config |
| `audilekt refused to free the VRAM (HTTP 403)` | the same for freeing the VRAM from another machine |
| `voice … not found` / `TTS HTTP 400: Die Stimme … gibt es nicht.` | unknown `TTS_VOICE`; the message lists the voices in audilekt's `voices/` |
| `TTS warning: slide …, sentence … (zu lang)` | audilekt found no clean take; listen to the sentences in `tts_warnings.tsv`, redo them with `TTS_RETRY_WARNED=1` |
| `LLM server exited … out of memory` | another GPU service holds the VRAM (after `audilekt is busy` the TTS model is still loaded) |
| `… URL … is not local` | the URL points to the internet; use a local service |
| `LibreOffice produced no PDF` | another soffice instance is running |
| wrong highlights | check `mapping.tsv` and the debug images, set markers, try `LLM_VISION=1` |
| `digilector: port 8091 on …: Address already in use` | the web interface runs already, or another program uses the port: set `WEB_PORT` |

Server logs are in the work folder (`tts_server.log`, `llm_server.log`), the log of Drama 3 in
`audilekt/data/backend.log`.

WAVs from digilector 0.1 (`TTS=fish`) in `<deck>_digilector/tts/` are no longer used and can be
deleted.

## License

MIT, see [LICENSE](LICENSE). Models and tools used with digilector come with their own licenses
(Drama 3: [Fish Audio Community License](https://huggingface.co/fishaudio/drama-3/blob/main/LICENSE)).
**Built with Fish Audio.** Please read [Purpose and responsible use](#purpose-and-responsible-use)
before you clone a voice or share a video.

## Acknowledgements

[python-pptx](https://github.com/scanny/python-pptx), [LibreOffice](https://www.libreoffice.org),
[Poppler](https://poppler.freedesktop.org), [FFmpeg](https://ffmpeg.org),
[audilekt](https://github.com/Dimitri-Ingenieur/audilekt), [SGLang-Omni](https://github.com/sgl-project/sglang-omni)
and [Fish Audio Drama 3](https://huggingface.co/fishaudio/drama-3). The idea of a cursor that follows
the talk was inspired by [Paper2Video](https://github.com/showlab/Paper2Video).
