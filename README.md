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
- **Precise geometry:** single bullets (also when they wrap or run out of their text box), table rows,
  pictures, charts, equations and shapes inside (scaled) groups – taken from the rendered page, not
  guessed. Text the PDF has only as a picture (a text box with an equation in it, which LibreOffice
  shows as PowerPoint's picture of it) is found in the slide image; what runs off the slide is not
  highlighted.
- **Highlight styles:** box, spotlight, moving laser dot, box + dot, or spotlight + dot. The laser dot
  draws one calm path through the whole video: when the narration names a component, it moves there and
  circles it once – in a schema or chart the labeled part the sentence names (a shape of a group, or text
  of a vector graphic or chart such as a legend entry), a formula, picture or chart as a whole. An entry
  of a list – or a table row, a title, a paragraph – it circles at its start, a long one about its first
  quarter (in whole words), a short one whole, and then rests on its left, beside the text. Otherwise it
  stands still, across slide changes too. Every loop is drawn by hand: a little tilted, wider or narrower,
  ending a little short of its start or past it – never twice the same. No tremor, no jumps, no resting
  corner; it appears with its first loop. What it circled, how and when: `dot.tsv` in the work folder.
- **Manual control:** markers in the speaker text override the automatic matching.
- **Exact sync:** sentence-level TTS, frame-accurate audio/video, subtitles (SRT + MP4 track),
  loudness normalization.
- **Fast re-runs:** TTS per sentence and video per slide are cached; only changes are recomputed.
- **GPU friendly:** starts the TTS, LLM and ComfyUI services on demand and stops them afterwards –
  also after Ctrl+C, `kill` or a dropped SSH session; audilekt frees its VRAM before the LLM or the
  avatar model starts and after the TTS stage, so each stage gets the full VRAM.
- **Optional avatar:** a portrait photo talks along in a corner – animated locally in ComfyUI with
  [LongCat-Video-Avatar](https://huggingface.co/meituan-longcat/LongCat-Video-Avatar-1.6) or
  [MiniMax H3](https://github.com/MiniMax-AI/MiniMax-H3) (mind its license), slide by slide and
  cached, with smooth transitions; cut out (a PNG with a transparent background), the head appears
  right on the slides – or a ready talking-head video is overlaid.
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

1. Read the PPTX (python-pptx): shapes, groups, tables, pictures, equations, notes.
2. Render PDF → PNG (LibreOffice, Poppler) and take the boxes of text lines and words from the PDF.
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
  LongCat Avatar Native and its models (about 45 GB) – or a current ComfyUI with the node pack
  comfyui-h3-audio-drive-auto and the MiniMax H3 models (about 37 GB), see [Avatar](#avatar-optional)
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
tests/dot_test.sh              # the laser dot, frame by frame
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
  own with progress per piece; the status line shows whether ComfyUI is ready. With a photo the form
  offers the model ("Avatar-Modell": LongCat-Video-Avatar or MiniMax H3, see [Avatar](#avatar-optional));
  for MiniMax H3 it shows the license warning with a link to the license. "Avatar hinzufügen" adds a
  photo or video to a finished job and asks for the model, "Avatar-Modell wechseln" animates the same
  photo with another one: speech and matching come from the cache. For a talking head made elsewhere,
  "Tonspur" downloads the narration.
- **Fast re-runs:** "Neu mit den aktuellen Einstellungen" renders a job with the settings of the form.
  Speech and matching come from caches that all jobs share, so a corrected deck only costs the
  sentences that changed.

The models offered are the workflows `comfyui/avatar_<name>.json`, plus a workflow file set as
`AVATAR_WORKFLOW` ("Eigener Workflow"); `AVATAR_WORKFLOW` in `digilector.env` also sets the default.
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
# digilector web stops a running job itself, the job continues after the restart;
# stopping an LLM or ComfyUI started by the job can take a minute
KillMode=mixed
TimeoutStopSec=120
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
| `STYLE` | `box` | `box`, `spot` (dim the rest), `dot` (laser pointer), `both` (box + dot), `spotdot` (spotlight + dot) |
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
| `AVATAR` | – | portrait photo (`.png` `.jpg` `.webp`) that ComfyUI animates – a PNG with a transparent background appears without a background – or a talking-head video |
| `AVATAR_H` / `AVATAR_POS` | `320` / `br` | height of the avatar in pixels / corner `tl` `tr` `bl` `br` |
| `COMFY_URL` / `COMFY_SERVER` | `http://127.0.0.1:8188` / – | ComfyUI / start command if digilector should run it (in `COMFY_SERVER_CWD`) |
| `AVATAR_WORKFLOW` | `longcat` | `longcat` (LongCat-Video-Avatar) or `h3` (MiniMax H3, mind its license) – the workflows in `comfyui/` – or the path of your own ComfyUI workflow in API format |
| `AVATAR_CHUNK` | `120`, H3: `14` | longest piece of speech per ComfyUI job in seconds; one piece per slide, longer slides are cut in a pause; at most 15 with H3 |
| `AVATAR_OFFSET` | `0` | show the avatar this many seconds later than the speech (negative: earlier); default: as in the video the workflow saves (H3: its `audio_offset_frames`) |
| `AVATAR_FADE` | `0.4` | where one piece ends and the next begins, the one fades into the other within this many seconds, in the pause there; `0`: hard cut |
| `AVATAR_RETRY` | `2` | a piece of a cut-out photo whose screen the model replaced with a background of its own is animated again with another seed, up to this many times; the best take stays; `0`: never |
| `AVATAR_KEY` | `auto` | a photo with a transparent background is animated in front of a green screen (blue if the person shows green) that is keyed out again – away from the person nothing of the background shows: `auto`, `green`, `blue`, `off` (the photo as it is) |
| `AVATAR_SEED` | – | every piece is animated with a seed of its own, from its speech and the photo; a number: another take of every piece; `workflow`: the seed saved in the workflow for all pieces |
| `COMFY_RELEASE` | `1` | unload ComfyUI's models afterwards; `0` keeps them loaded |
| `DEBUG` / `STOP_AFTER` | `0` / – | debug images / stop after `extract`, `map` or `tts` |

## Offline by design

- digilector only connects to localhost/LAN addresses and aborts otherwise (`ALLOW_REMOTE=1` overrides).
  audilekt and ComfyUI run locally too, on your own GPU.
- Services started by digilector get `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1` and
  `VLLM_NO_USAGE_STATS=1`.
- If a service already answers at its URL, digilector uses it and leaves it running.
- A service digilector started is stopped when digilector ends – also when digilector is killed or
  the SSH session drops: a small guard process stops it then. `TTS_SERVER_KEEP=1`, `LLM_SERVER_KEEP=1`
  and `COMFY_SERVER_KEEP=1` keep it running.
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
AVATAR=portrait.png ./digilector.sh lecture.pptx                      # .png .jpg .jpeg .webp
AVATAR=portrait.png AVATAR_WORKFLOW=h3 ./digilector.sh lecture.pptx   # MiniMax H3 instead of LongCat
AVATAR=portrait.png AVATAR_H=360 AVATAR_POS=bl FPS=25 ./digilector.sh lecture.pptx
```

After the speech, digilector sends the photo and the narration to ComfyUI in pieces – one per slide,
slides longer than two minutes (`AVATAR_CHUNK`, MiniMax H3: 14 s) are cut in a pause – and joins the
clips frame by frame, so lips and voice stay in sync over the whole video. Where one piece ends and
the next begins, the one fades into the other in the pause there (`AVATAR_FADE`, 0.4 s), so the head
moves on as if it had been recorded in one take. Every piece is cached:
after a change only the pieces of the changed slides are animated again, and other settings (style,
subtitles, corner, size) need no ComfyUI at all. In the [web interface](#web-interface) the photo is
chosen next to the deck, or added to a finished job with "Avatar hinzufügen".

**Without a background:** a PNG with a transparent background – the person cut out, head and
shoulders – makes the talking head appear right on the slides. ComfyUI gets the photo in front of a
green screen (blue if the person shows green, e.g. a green pullover), and digilector keys the screen
out of the animated clips again, the soft edges and the tint of the screen on hair and skin included; the
head then stands on the bottom edge of the video. Cut the person off at the bottom of the photo, so
that the cut edge is the one of the video. `AVATAR_KEY=green` or `blue` chooses the screen, `off`
sends the photo as it is. A JPG, or a PNG without transparency, keeps its background: a rectangle in
the corner, as before.

What a model draws into the screen – a spot, a shadow, a change of light – does not show away from
the person: digilector takes where the person is from the first frame of the pieces, where the model
starts from the photo, and adds what is joined to it later on, up to a twelfth of the height away (the
head turned); only there, with a soft margin, anything of the clip shows. How dark the model drew the
screen in places it learns from the background itself, so that darker parts of it go as well.
`key_matte.png` in the work folder shows where the person can be. Now and then a model replaces the
screen with a background of its own – MiniMax H3 drew a slide with a table behind the person once,
when its prompt still spoke of a lecture: digilector notices it in the piece (hardly any screen left
away from the person) and animates that piece again with another seed, up to `AVATAR_RETRY` times
(default 2); the best take stays and `avatar.tsv` lists its seed.

**Every piece a take of its own:** the workflows come with a fixed seed (42), so every piece would start
from the same noise and with the same movements. digilector gives every piece a seed of its own, derived
from its speech and the photo: the same piece gets the same seed again and stays cached, the pieces
differ. `AVATAR_SEED=2` (any number) makes a new take of every piece, `AVATAR_SEED=workflow` uses the
seed of the workflow for all; `avatar.tsv` lists the seeds.

Two workflows come with digilector, `AVATAR_WORKFLOW` chooses (in the web interface: "Avatar-Modell"):

| | `longcat` (default) | `h3` |
|---|---|---|
| Model | [LongCat-Video-Avatar 1.6](https://huggingface.co/meituan-longcat/LongCat-Video-Avatar-1.6) by Meituan | [MiniMax H3](https://github.com/MiniMax-AI/MiniMax-H3) by MiniMax |
| Made for | talking portraits: lip sync to the given speech | video with sound of any kind; a node pack locks the given speech into its sound track |
| Clips | any length (it continues segment by segment), 25 fps | 5 to 15 s, 24 fps |
| Download | about 45 GB | about 37 GB |
| License | MIT | MiniMax H3 Community License: **not in the EU, the UK, South Korea and the US** |

ComfyUI must run while digilector animates – or digilector starts it for this stage and stops it
afterwards: set `COMFY_SERVER` (and `COMFY_SERVER_CWD`) in `digilector.env`, see
`digilector.env.example`. The plain `digilector` command from `pip install` does not find the
workflows in `comfyui/`: set `AVATAR_WORKFLOW` to the path of the file. ComfyUI keeps the uploads in
`ComfyUI/input/digilector/` and the clips in `ComfyUI/output/digilector/`; digilector has its own
copies in the cache (`lecture_digilector/avatar/`), so both folders can be emptied at any time.

### LongCat-Video-Avatar

The workflow `comfyui/avatar_longcat.json` uses LongCat-Video-Avatar 1.6 by Meituan (weights under
the MIT license) through the node pack
[LongCat Avatar Native](https://github.com/PedroMarinhoDev/ComfyUI-LongCat-Avatar): lip sync to the
given speech, any length (it continues segment by segment), the face stays the one of the photo.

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

**Time and GPU:** the author of the node pack measured on an RTX 4090 about 16 s of computation per
second of video at 768 × 512 (as many pixels as this workflow renders) with the int8 model – a long
lecture takes hours, so try a short deck first. audilekt frees its VRAM before ComfyUI starts, and
ComfyUI unloads its models afterwards.

**Tips:** a frontal portrait (face and shoulders, even light, calm background); the workflow crops
it to 512 × 768 in the center, LongCat's 480p size for portraits of 2:3 (`width`, `height` in the
node "LongCat Avatar Video"; 800 × 1152, its 720p size, is sharper but slower). LongCat makes
25 frames per second: with `FPS=25` they are taken over 1:1, at 30 fps every fifth frame is shown
twice. Choose the frame rate before the first run: the pieces end on whole frames, so another frame
rate means new pieces. The model card names no languages; check the lip sync of German speech on a
short deck first. The prompt in the node "Prompt" describes lively speaking to the camera and a
background that stays as in the first frame; the LongCat team
recommends longer, descriptive prompts with words like *speaking* and *talking*, so add the person there
(in English: age, hair, clothes). Against movements that repeat it recommends `ref_img_index` 30 in
"LongCat Avatar Video" (default 10: the face stays closer to the photo).

### MiniMax H3

> **License:** MiniMax H3 is under the
> [MiniMax H3 Community License](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE). It
> excludes the EU, the United Kingdom, South Korea and the United States: there neither the model nor
> the videos made with it may be used. Commercial use may need a license of its own from MiniMax.
> Read the license before you use H3. digilector repeats this note in the log and in the web
> interface; it is not legal advice.

[MiniMax H3](https://github.com/MiniMax-AI/MiniMax-H3) is a large general model for video with sound
(dialogue in 11 languages, German among them). ComfyUI's own H3 nodes take a sound track only as a
guide, so the workflow `comfyui/avatar_h3.json` uses the node pack
[comfyui-h3-audio-drive-auto](https://github.com/lebao-arch/comfyui-h3-audio-drive-auto) (MIT): it
locks the narration into H3's sound track, so that the mouth is generated along with it, and makes the
clip as long as the speech. The photo is the first and the last frame of every clip, so that every
piece ends in the pose of the photo, where the next one begins. H3 is trained on clips of 5 to 15 s at
24 fps: digilector cuts the narration into pieces of up to 14 s (`AVATAR_CHUNK`, at most 15) and lets
H3 animate a shorter piece with silence after its speech up to 5.2 s; the clip is cut again.

**Setup, once:**

1. Update ComfyUI: the MiniMax H3 nodes are part of ComfyUI itself, in current versions.
2. Install the node pack and restart ComfyUI:

   ```bash
   cd ~/ComfyUI/custom_nodes
   git clone https://github.com/lebao-arch/comfyui-h3-audio-drive-auto
   ```

   If ComfyUI then lacks the node "H3 Audio Drive Auto", its log names the reason – usually the Python
   package `soundfile`: install it into the environment of ComfyUI (`pip install soundfile`) and
   restart ComfyUI again.
3. Download the models (about 37 GB) from the Hugging Face repository `Comfy-Org/MiniMax-H3` – or,
   for example in China, from the same repository on ModelScope. Both have the folders of
   `ComfyUI/models`:

   ```bash
   cd ~/ComfyUI/models
   hf download Comfy-Org/MiniMax-H3 --local-dir . \
     diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors \
     text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors \
     vae/minimax_h3_video_vae_int8_convrot.safetensors vae/minimax_h3_audio_vae_fp32.safetensors
   # or from ModelScope (pip install modelscope):
   modelscope download --model Comfy-Org/MiniMax-H3 --local_dir . \
     diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors \
     text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors \
     vae/minimax_h3_video_vae_int8_convrot.safetensors vae/minimax_h3_audio_vae_fp32.safetensors
   ```

   These are the files of ComfyUI's own H3 template (image to video): the model for first and last
   frame (int8, 19.5 GB), the text encoder Qwen3-VL 32B (NVFP4, 14.6 GB), the video VAE (2.6 GB) and
   the audio VAE (0.6 GB).
4. Check it once in ComfyUI: drag `comfyui/avatar_h3.json` into the ComfyUI window, choose a photo in
   "digilector image" and a WAV of 5 to 10 s in "digilector audio", run it, and watch whether lips
   and voice match.

**Time and GPU:** not measured with digilector yet; every piece takes 20 sampling steps. A lecture of
30 minutes means about 130 pieces – try a short deck first.

**Tips:**

- The workflow crops the photo to 384 × 576 in the center: fast, but at the lower end (ComfyUI's
  template starts at 0.2 MP; H3's native size for this format is 768 × 1152). For more detail set
  `width` and `height` to the same larger values in the nodes "Photo cropped to the canvas",
  "H3 Audio Drive Auto" and "MiniMax H3 Image to Video" (multiples of 32, e.g. 576 × 864 or
  768 × 1152) – that costs time and VRAM.
- H3 makes 24 frames per second: `FPS=24` takes them over 1:1 (also in the web interface).
- digilector shows picture and voice as in the video the workflow saves in ComfyUI. If you move the
  voice there with `audio_offset_frames` in "H3 Audio Drive Auto" (frames at 24 fps, positive: the
  voice later), digilector shows the avatar that much earlier. If lips and voice are apart in the
  finished video, set `AVATAR_OFFSET` in steps of 0.05 s (positive: the avatar later): the pieces
  come from the cache.
- The prompt in "MiniMax H3 Image to Video" describes lively speaking to the camera and a background
  that stays as in the first frame (a "lecture" made H3 draw a slide behind the person); describe the
  person, the clothes or the mood there (in English) if H3 changes them.

### Your own workflow

Any ComfyUI workflow that animates a photo with speech can be used
(`AVATAR_WORKFLOW=my_workflow.json`), for example InfiniteTalk or Wan2.2-S2V from the templates of
ComfyUI; saved as `comfyui/avatar_<name>.json` it can be chosen as `AVATAR_WORKFLOW=<name>` and in the
web interface:

- save it with Workflow → Export (API);
- it has exactly one "Load Image" and one "Load Audio" node – or, if there are more, digilector fills
  the ones titled "digilector image" and "digilector audio";
- it ends with a "Save Video" (or "Video Combine") node, if there are several the one titled
  "digilector video";
- the seed of the piece (`AVATAR_SEED`) goes into every input `seed` and `noise_seed`;
- the video is as long as the audio: a longer one is cut, for a shorter one the last frame is held
  and digilector warns;
- models that drift over long clips need shorter pieces, e.g. `AVATAR_CHUNK=60` for InfiniteTalk.

### A ready video

A talking head made elsewhere from `lecture_digilector/narration.wav` works as before:
`AVATAR=avatar.mp4`. Only the final assembly is re-encoded; a shorter clip (e.g. just the intro)
disappears when it ends.

## Limitations

- PowerPoint animations are not replayed; each slide is shown in its final state.
- LibreOffice rendering is close to PowerPoint but not identical – Carlito/Caladea fix
  Calibri/Cambria layouts, `--pdf` gives the exact look.
- `TTS_EXPAND` expands common German abbreviations ("z. B.") before synthesis; set it to `0` if
  that is not wanted.
- The photo avatar starts every piece from the photo again. digilector cuts in pauses and fades the
  pieces into each other there, and with MiniMax H3 every piece ends in the pose of the photo; a head
  that has moved far from the photo by the end of a LongCat piece shows both poses during the fade.
- Keying a transparent photo out again needs a background of one color in the animated clip. What
  the model draws away from the person is left out, a piece in which it replaced the screen is
  animated again; a shadow or a spot right beside the person can stay visible, and if the model
  changes the background in every take, it shows close to the person and digilector warns.

## Troubleshooting

| Message | Cause |
|---|---|
| `no TTS service answers at …` | audilekt is not running and `TTS_SERVER` is empty: start audilekt or set `AUDILEKT_DIR` / `TTS_SERVER` |
| `TTS HTTP 503: … eine Transkription läuft` | audilekt does not load Drama 3 while a transcription is running; try again later |
| `TTS HTTP 503: … GB frei, … GB nötig` | other programs hold the VRAM: digilector lists the processes on the GPU below the message and names an LLM or ComfyUI it knows of. Free the VRAM and start again – finished sentences come from the cache |
| `TTS HTTP 403: …` | voice sample (`TTS_REF_WAV`) from another machine: set `TTS_API_KEY` to the `api_token` of audilekt; with `… (enable_tts = 0)` speech is switched off in audilekt's config |
| `audilekt refused to free the VRAM (HTTP 403)` | the same for freeing the VRAM from another machine |
| `voice … not found` / `TTS HTTP 400: Die Stimme … gibt es nicht.` | unknown `TTS_VOICE`; the message lists the voices in audilekt's `voices/` |
| `TTS warning: slide …, sentence … (zu lang)` | audilekt found no clean take; listen to the sentences in `tts_warnings.tsv`, redo them with `TTS_RETRY_WARNED=1` |
| `LLM server exited … out of memory` | another GPU service holds the VRAM (after `audilekt is busy` the TTS model is still loaded) |
| `… URL … is not local` | the URL points to the internet; use a local service |
| `LibreOffice produced no PDF` | another soffice instance is running |
| wrong highlights | check `mapping.tsv` and the debug images, set markers, try `LLM_VISION=1`; the laser dot: `dot.tsv` |
| `digilector: port 8091 on …: Address already in use` | the web interface runs already, or another program uses the port: set `WEB_PORT` |
| `no ComfyUI answers at …` | ComfyUI is not running and `COMFY_SERVER` is empty: start ComfyUI or set `COMFY_SERVER` |
| `ComfyUI refused the workflow …: … does not exist` / `… may not be installed` | a node pack is missing, digilector names it: "LongCat Avatar Native" or comfyui-h3-audio-drive-auto, for `MiniMaxH3…` update ComfyUI; restart ComfyUI afterwards |
| `ComfyUI lacks the node pack comfyui-h3-audio-drive-auto` although it is installed | the pack did not load: see the log of ComfyUI, usually `pip install soundfile` in the environment of ComfyUI helps |
| `unknown avatar workflow '…' (AVATAR_WORKFLOW)` | `AVATAR_WORKFLOW` is neither `longcat`, `h3` nor a file |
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

GNU Affero General Public License v3.0 or later (AGPL-3.0-or-later), see [LICENSE](LICENSE): you may use,
study, change and share digilector freely. Whoever passes digilector on, or offers a changed version
to others over a network (for example through the web interface), must make the source code
available under the same license. Versions up to commit 1a3d626 (10 December 2026) were released
under the MIT license.

Models and tools used with digilector come with their own licenses
(Drama 3: [Fish Audio Community License](https://huggingface.co/fishaudio/drama-3/blob/main/LICENSE);
LongCat-Video-Avatar: MIT; the node pack LongCat Avatar Native, installed in ComfyUI: GPL-3.0;
MiniMax H3: [MiniMax H3 Community License](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE),
which excludes the EU, the UK, South Korea and the US, see [MiniMax H3](#minimax-h3); the node pack
comfyui-h3-audio-drive-auto: MIT).
**Built with Fish Audio.** Please read [Purpose and responsible use](#purpose-and-responsible-use)
before you clone a voice or share a video.

## Acknowledgements

[python-pptx](https://github.com/scanny/python-pptx), [LibreOffice](https://www.libreoffice.org),
[Poppler](https://poppler.freedesktop.org), [FFmpeg](https://ffmpeg.org),
[audilekt](https://github.com/Dimitri-Ingenieur/audilekt), [SGLang-Omni](https://github.com/sgl-project/sglang-omni),
[Fish Audio Drama 3](https://huggingface.co/fishaudio/drama-3), [ComfyUI](https://github.com/comfyanonymous/ComfyUI),
[LongCat-Video-Avatar](https://github.com/meituan-longcat/LongCat-Video),
[LongCat Avatar Native](https://github.com/PedroMarinhoDev/ComfyUI-LongCat-Avatar),
[MiniMax H3](https://github.com/MiniMax-AI/MiniMax-H3) and
[comfyui-h3-audio-drive-auto](https://github.com/lebao-arch/comfyui-h3-audio-drive-auto). The idea of a cursor that follows
the talk was inspired by [Paper2Video](https://github.com/showlab/Paper2Video).
