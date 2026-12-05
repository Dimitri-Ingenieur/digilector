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
- **GPU friendly:** starts the TTS, LLM and ComfyUI services on demand and stops them afterwards;
  audilekt frees its VRAM before the LLM or the avatar model starts and after the TTS stage, so each
  stage gets the full VRAM.
- **Optional avatar:** a portrait photo talks along in a corner – animated locally in ComfyUI with
  [LongCat-Video-Avatar](https://huggingface.co/meituan-longcat/LongCat-Video-Avatar-1.6), slide by
  slide and cached – or a ready talking-head video is overlaid.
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
5. Optionally animate the portrait photo with the narration in ComfyUI, one piece per slide.
6. Render each slide with FFmpeg (`drawbox`, `overlay` + `sendcmd`), concatenate, overlay the avatar,
   mux audio and subtitles.

## Requirements

- Linux, Python ≥ 3.10, FFmpeg, LibreOffice Impress, Poppler (`pdftoppm`, `pdftotext`)
- Voice: [audilekt](https://github.com/Dimitri-Ingenieur/audilekt) with Drama 3 (NVIDIA GPU with
  ≥ 48 GB VRAM) – or any other TTS via `TTS=cmd`
- Matching (optional): a local OpenAI-compatible LLM server; a multimodal model enables `LLM_VISION=1`
- Photo avatar (optional): [ComfyUI](https://github.com/comfyanonymous/ComfyUI) with the node pack
  LongCat Avatar Native and its models (about 45 GB), see [Avatar](#avatar-optional)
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
tests/avatar_test.sh           # the photo avatar against a fake ComfyUI
tests/web_test.sh              # the web interface against a fake audilekt and a fake ComfyUI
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
  (`.txt`, "--- 3" per slide) and as avatar a portrait photo or a talking-head video. Several decks at
  once become several jobs.
- **Settings:** voice (from audilekt's `voices/`), highlight style and color, matching, subtitles,
  video format; under "Weitere Einstellungen" the AI note, corner and height of the avatar, frame
  rate, subtitle language and pauses. The defaults come from `digilector.env`, the browser keeps your
  last choice.
- **Jobs:** one runs at a time (the GPU), the others wait. Each job shows its stage, progress and
  remaining time and can be cancelled; "Fortsetzen" continues where it stopped.
- **Result:** play it on the page, download the MP4, the subtitles, the narration ("Tonspur") and the
  mapping (sentence → element). Sentences audilekt warned about are listed with a jump to their
  position in the video; "Diese Sätze neu erzeugen" synthesizes only them again.
- **Avatar:** a photo (PNG, JPG, WEBP) is animated by ComfyUI with the narration, in a stage of its
  own with progress per piece; the status line shows whether ComfyUI is ready. "Avatar hinzufügen"
  adds a photo or video to a finished job: speech and matching come from the cache. For a talking
  head made elsewhere, "Tonspur" downloads the narration.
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
| `AVATAR` | – | portrait photo (`.png` `.jpg` `.webp`) that ComfyUI animates, or a talking-head video |
| `AVATAR_H` / `AVATAR_POS` | `320` / `br` | height of the avatar in pixels / corner `tl` `tr` `bl` `br` |
| `COMFY_URL` / `COMFY_SERVER` | `http://127.0.0.1:8188` / – | ComfyUI / start command if digilector should run it (in `COMFY_SERVER_CWD`) |
| `AVATAR_WORKFLOW` | `comfyui/avatar_longcat.json` | ComfyUI workflow in API format for the photo |
| `AVATAR_CHUNK` | `120` | longest piece of speech per ComfyUI job in seconds; one piece per slide, longer slides are cut in a pause |
| `COMFY_RELEASE` | `1` | unload ComfyUI's models afterwards; `0` keeps them loaded |
| `DEBUG` / `STOP_AFTER` | `0` / – | debug images / stop after `extract`, `map` or `tts` |

## Offline by design

- digilector only connects to localhost/LAN addresses and aborts otherwise (`ALLOW_REMOTE=1` overrides).
  audilekt and ComfyUI run locally too, on your own GPU.
- Services started by digilector get `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1` and
  `VLLM_NO_USAGE_STATS=1`.
- If a service already answers at its URL, digilector uses it and leaves it running.
- GPU: audilekt loads Drama 3 with the first sentence. digilector asks it to free the VRAM
  (`POST /api/backend/stop`) before it starts an LLM via `LLM_SERVER`, after the TTS stage and before
  ComfyUI animates the avatar, so the stages run one after another (`TTS_RELEASE=0` keeps the model
  loaded until audilekt unloads it when idle – unless the avatar follows). ComfyUI unloads its models
  afterwards (`COMFY_RELEASE`). A resident LLM (e.g. vLLM) must leave room for Drama 3 and the avatar
  model – or let digilector start the LLM via `LLM_SERVER`.
- If everything is cached, no service is contacted at all.

## Avatar (optional)

A portrait photo talks along in a corner of the video. ComfyUI animates it locally with the narration:

```bash
AVATAR=portrait.png ./digilector.sh lecture.pptx                     # .png .jpg .jpeg .webp
AVATAR=portrait.png AVATAR_H=360 AVATAR_POS=bl FPS=25 ./digilector.sh lecture.pptx
```

After the speech, digilector sends the photo and the narration to ComfyUI in pieces – one per slide,
slides longer than two minutes (`AVATAR_CHUNK`) are cut in a pause – and joins the clips frame by
frame, so lips and voice stay in sync over the whole video. Every piece is cached: after a change
only the pieces of the changed slides are animated again, and other settings (style, subtitles,
corner, size) need no ComfyUI at all. In the [web interface](#web-interface) the photo is chosen next
to the deck, or added to a finished job with "Avatar hinzufügen".

**Model:** the workflow `comfyui/avatar_longcat.json` uses
[LongCat-Video-Avatar 1.6](https://huggingface.co/meituan-longcat/LongCat-Video-Avatar-1.6) by Meituan
(weights under the MIT license) through the node pack
[LongCat Avatar Native](https://github.com/PedroMarinhoDev/ComfyUI-LongCat-Avatar): lip sync to the
given speech, any length (it continues segment by segment), the face stays the one of the photo.
MiniMax H3 is not used: its license excludes the EU, the UK, South Korea and the US for the weights
and their outputs.

**Setup, once:**

1. Install the node pack in ComfyUI (tested by its author with ComfyUI 0.44): ComfyUI-Manager →
   "LongCat Avatar Native", or `comfy node install longcat-avatar-native`, or clone the repository
   into `ComfyUI/custom_nodes`. Restart ComfyUI.
2. Download the models (about 45 GB). The Hugging Face repository
   `PedroMarinhoDev/LongCat-Video-Avatar-1.6-ComfyUI` has the folders of `ComfyUI/models`:

   ```bash
   cd ~/ComfyUI/models
   hf download PedroMarinhoDev/LongCat-Video-Avatar-1.6-ComfyUI --local-dir . \
     diffusion_models/longcat-video-avatar/longcat_video_avatar_1.6_bf16.safetensors \
     loras/longcat-video-avatar/longcat_video_avatar_1.6_dmd_lora_bf16.safetensors \
     loras/longcat-video-avatar/longcat_video_avatar_1.6_opsd_lora_bf16.safetensors \
     audio_encoders/whisper_large_v3_encoder_fp16.safetensors
   hf download Comfy-Org/Wan_2.1_ComfyUI_repackaged --local-dir . \
     split_files/text_encoders/umt5_xxl_fp16.safetensors split_files/vae/wan_2.1_vae.safetensors
   mv split_files/text_encoders/umt5_xxl_fp16.safetensors text_encoders/
   mv split_files/vae/wan_2.1_vae.safetensors vae/
   ```

   Text encoder and VAE are the ones of Wan 2.1. If yours have other names, or you take a smaller
   quantized LongCat model from the same folder (int8 14.9 GiB instead of 29.5 GiB, e.g. for a 24 GB
   GPU), change the names in `comfyui/avatar_longcat.json`.
3. Check it once in ComfyUI: drag `comfyui/avatar_longcat.json` into the ComfyUI window, choose a
   photo in "digilector image" and a short WAV in "digilector audio", run it.
4. ComfyUI must run while digilector animates – or digilector starts it for this stage and stops it
   afterwards: set `COMFY_SERVER` (and `COMFY_SERVER_CWD`) in `digilector.env`, see
   `digilector.env.example`. The plain `digilector` command from `pip install` needs
   `AVATAR_WORKFLOW` set to the workflow file.

**Time and GPU:** the author of the node pack measured on an RTX 4090 about 16 s of computation per
second of video (768 × 512, int8 model) – a long lecture takes hours, so try a short deck first.
audilekt frees its VRAM before ComfyUI starts, and ComfyUI unloads its models afterwards.

**Tips:** a frontal portrait (face and shoulders, even light, calm background); the workflow crops
it to 480 × 832 in the center (`width`, `height` in the node "LongCat Avatar Video"). LongCat makes
25 frames per second: with `FPS=25` they are taken over 1:1, at 30 fps every fifth frame is shown
twice. Choose the frame rate before the first run: the pieces end on whole frames, so another frame
rate means new pieces. The model card names no languages; check the lip sync of German speech on a
short deck first.

**Your own workflow:** any ComfyUI workflow that animates a photo with speech can be used
(`AVATAR_WORKFLOW=my_workflow.json`), for example InfiniteTalk or Wan2.2-S2V from the templates of
ComfyUI:

- save it with Workflow → Export (API);
- it has exactly one "Load Image" and one "Load Audio" node – or, if there are more, digilector fills
  the ones titled "digilector image" and "digilector audio";
- it ends with a "Save Video" (or "Video Combine") node, if there are several the one titled
  "digilector video";
- the video is as long as the audio: a longer one is cut, for a shorter one the last frame is held
  and digilector warns;
- models that drift over long clips need shorter pieces, e.g. `AVATAR_CHUNK=60` for InfiniteTalk.

ComfyUI keeps the uploads in `ComfyUI/input/digilector/` and the clips in `ComfyUI/output/digilector/`.
digilector has its own copies in the cache (`lecture_digilector/avatar/`), so both folders can be
emptied at any time.

**A ready video:** a talking head made elsewhere from `lecture_digilector/narration.wav` works as
before: `AVATAR=avatar.mp4`. Only the final assembly is re-encoded; a shorter clip (e.g. just the
intro) disappears when it ends.

## Limitations

- PowerPoint animations are not replayed; each slide is shown in its final state.
- LibreOffice rendering is close to PowerPoint but not identical – Carlito/Caladea fix
  Calibri/Cambria layouts, `--pdf` gives the exact look.
- `TTS_EXPAND` expands common German abbreviations ("z. B.") before synthesis; set it to `0` if
  that is not wanted.
- The photo avatar starts every piece from the photo again, so at a slide change the head can jump
  slightly.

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
| `no ComfyUI answers at …` | ComfyUI is not running and `COMFY_SERVER` is empty: start ComfyUI or set `COMFY_SERVER` |
| `ComfyUI refused the workflow …: … does not exist` | the node pack is missing: install "LongCat Avatar Native", restart ComfyUI |
| `ComfyUI refused the workflow …: Value not in list …` | a model file is missing in `ComfyUI/models` or has another name, see [Avatar](#avatar-optional) |
| `ComfyUI failed on …: … out of memory` | another GPU service holds the VRAM, e.g. a resident LLM |
| `… is a workflow in UI format` | export it in ComfyUI with Workflow → Export (API) |
| `WARNING: … avatar piece(s) shorter than the speech` | the workflow does not follow the length of the audio (a fixed number of frames?) |

Server logs are in the work folder (`tts_server.log`, `llm_server.log`, `comfy_server.log`), the log
of Drama 3 in `audilekt/data/backend.log`. Which avatar piece covers which part of the narration is in
`avatar.tsv`.

WAVs from digilector 0.1 (`TTS=fish`) in `<deck>_digilector/tts/` are no longer used and can be
deleted.

## License

MIT, see [LICENSE](LICENSE). Models and tools used with digilector come with their own licenses
(Drama 3: [Fish Audio Community License](https://huggingface.co/fishaudio/drama-3/blob/main/LICENSE);
LongCat-Video-Avatar: MIT; the node pack LongCat Avatar Native, installed in ComfyUI: GPL-3.0).
**Built with Fish Audio.** Please read [Purpose and responsible use](#purpose-and-responsible-use)
before you clone a voice or share a video.

## Acknowledgements

[python-pptx](https://github.com/scanny/python-pptx), [LibreOffice](https://www.libreoffice.org),
[Poppler](https://poppler.freedesktop.org), [FFmpeg](https://ffmpeg.org),
[audilekt](https://github.com/Dimitri-Ingenieur/audilekt), [SGLang-Omni](https://github.com/sgl-project/sglang-omni),
[Fish Audio Drama 3](https://huggingface.co/fishaudio/drama-3), [ComfyUI](https://github.com/comfyanonymous/ComfyUI),
[LongCat-Video-Avatar](https://github.com/meituan-longcat/LongCat-Video) and
[LongCat Avatar Native](https://github.com/PedroMarinhoDev/ComfyUI-LongCat-Avatar). The idea of a cursor that follows
the talk was inspired by [Paper2Video](https://github.com/showlab/Paper2Video).
