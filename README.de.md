# digilector

> **End the silence of the slides.**

*PowerPoint-Folien und Sprechertext werden zum vertonten Vorlesungsvideo zum Selbststudium – mit
einer Stimme deiner Wahl, einem Pointer, der dem Vortrag folgt, komplett lokal und offline.*

[English](README.md)

digilector ist zum Lernen gedacht: Statt Folien und Notizen selbst zu lesen, schaust und hörst du
zu. Jede Folie wird gezeigt, während ihr Sprechertext gesprochen wird. Der Aufzählungspunkt, die
Tabellenzeile, das Bild oder der Kasten, über den gerade gesprochen wird, ist markiert. Keine
Cloud, kein Docker: digilector läuft auf deinem Rechner und spricht nur mit Diensten auf
localhost oder im LAN.

![Markierungsstile: Kasten, Spotlight, Laserpunkt, Kasten + Punkt](docs/styles.png)

## Funktionen

- **Folien wie sie sind:** gerendert aus der PPTX mit LibreOffice oder aus deinem eigenen
  PDF-Export von PowerPoint für exaktes Aussehen. Ausgeblendete Folien werden übersprungen.
- **Sprechertext** aus den Folien-Notizen oder aus einer eigenen Textdatei.
- **Eine Stimme deiner Wahl:** [Fish Audio Drama 3](https://huggingface.co/fishaudio/drama-3) über die
  Speech-API des lokalen Dienstes [audilekt](https://github.com/Dimitri-Ingenieur/audilekt) – mit einer
  Stimme aus dessen Ordner `voices/` (deine eigene oder eine synthetische) – oder jede andere TTS über
  einen Befehl.
- **Qualitätskontrolle:** audilekt prüft jeden Satz auf Stille, zu kurze Takes und Endlosschleifen und
  erzeugt ihn bei Bedarf neu. Sätze ohne sauberen Take landen in `tts_warnings.tsv` und lassen sich
  mit `TTS_RETRY_WARNED=1` neu erzeugen.
- **Weiß, worüber du sprichst:** Ein lokales LLM (jeder OpenAI-kompatible Server wie vLLM oder
  `llama-server` aus llama.cpp) ordnet jeden Satz einem Folienelement zu, auf Wunsch mit Blick auf
  das Folienbild. Ohne LLM übernimmt ein Stichwortabgleich.
- **Genaue Geometrie:** einzelne Aufzählungspunkte (auch mehrzeilig oder über ihr Textfeld hinaus),
  Tabellenzeilen, Bilder, Diagramme, Formeln und Formen in (skalierten) Gruppen – aus der gerenderten
  Seite, nicht geschätzt. Text, den das PDF nur als Bild hat (ein Textfeld mit einer Formel darin, das
  LibreOffice als PowerPoints Bild davon zeigt), wird im Folienbild gefunden; was über die Folie
  hinausläuft, wird nicht markiert.
- **Markierungsstile:** Kasten, Spotlight, wandernder Laserpunkt, Kasten + Punkt oder Spotlight + Punkt.
  Der Laserpunkt zieht eine ruhige Bahn durch das ganze Video: Nennt der Sprechertext eine Komponente,
  fährt er hin und umkreist sie einmal – in einem Schema oder Diagramm die beschriftete Stelle, die der Satz
  nennt (eine Form der Gruppe oder Text einer Vektorgrafik bzw. eines Diagramms, etwa ein Legendeneintrag),
  eine Formel, ein Bild oder ein Diagramm als Ganzes. Einen Eintrag einer Aufzählung – oder eine
  Tabellenzeile, einen Titel, einen Absatz – umkreist er an seinem Anfang, einen langen etwa im ersten
  Viertel (auf ganze Wörter), einen kurzen ganz, und bleibt dann links daneben stehen. Sonst steht er still,
  auch über Folienwechsel hinweg. Jede Runde ist wie von Hand gezogen: etwas geneigt, mal weiter, mal
  enger, endet ein wenig vor oder hinter ihrem Anfang – nie zweimal gleich. Kein Zittern, keine Sprünge,
  keine Ruheecke; er erscheint mit seiner ersten Runde. Was er wie und wann umkreist hat: `dot.tsv` im
  Arbeitsordner.
- **Manuelle Steuerung:** Marker im Sprechertext übersteuern die automatische Zuordnung.
- **Exakt synchron:** TTS pro Satz, bildgenaues Audio/Video, Untertitel (SRT + MP4-Spur),
  Lautheitsnormalisierung.
- **Schnelle Wiederholungen:** TTS pro Satz und Video pro Folie im Cache, nur Änderungen werden neu berechnet.
- **GPU-schonend:** startet TTS, LLM und ComfyUI nur bei Bedarf und beendet sie danach – auch nach
  Strg+C, `kill` oder einer abgebrochenen SSH-Sitzung; audilekt gibt seinen VRAM frei, bevor das LLM
  oder das Avatar-Modell startet, und nach der TTS-Phase, jede Phase bekommt den ganzen VRAM.
- **Avatar (optional):** Ein Porträtfoto spricht in einer Ecke mit – lokal in ComfyUI mit
  [LongCat-Video-Avatar](https://huggingface.co/meituan-longcat/LongCat-Video-Avatar-1.6) oder
  [MiniMax H3](https://github.com/MiniMax-AI/MiniMax-H3) (Lizenz beachten) animiert, Folie für Folie,
  im Cache und mit fließenden Übergängen; freigestellt (PNG mit transparentem Hintergrund) erscheint der
  Kopf direkt auf den Folien – oder ein fertiges Talking-Head-Video wird eingeblendet.
- **Weboberfläche:** Foliensatz im Browser hochladen (auch vom Smartphone), Stimme und Markierung
  wählen, den Fortschritt verfolgen, das MP4 herunterladen.
- **Als KI-erzeugt gekennzeichnet:** Jedes Video trägt einen Hinweis in den Metadaten, `AI_LABEL`
  blendet zusätzlich einen sichtbaren ein.

## Zweck und verantwortungsvolle Nutzung

digilector ist ein Werkzeug zum **Selbststudium**: Es macht aus Foliensätzen vertonte Videos, damit
du durch Zuschauen und Zuhören lernen kannst.

- **Stimmen und Gesichter:** Klone nur deine eigene Stimme oder eine Stimme, deren Inhaber
  ausdrücklich zugestimmt hat. Die Stimme eines Menschen ist ein personenbezogenes Datum und durch
  sein Persönlichkeitsrecht geschützt; sie ohne Erlaubnis zu verwenden, kann rechtswidrig sein.
  Dasselbe gilt für das Porträt eines Avatars. Mit audilekt wählt das Modell nie selbst eine
  Stimme: Jeder Satz wird mit einer Stimme aus dem Ordner `voices/` von audilekt gesprochen (oder mit
  der Probe aus `TTS_REF_WAV`) – deiner eigenen oder einer synthetischen. Eine echte Stimme brauchst
  du gar nicht: Entwirf eine synthetische Stimme (zum Beispiel mit Qwen3-TTS VoiceDesign) und lege
  sie dort ab.
- **Keine Täuschung:** Erwecke mit digilector nicht den Eindruck, eine reale Person habe etwas
  gesagt, was sie nicht gesagt hat, und gib erzeugte Videos nicht als Aufzeichnung eines echten
  Vortrags aus.
- **Folien:** Verarbeite nur Material, das du nutzen darfst. Videos aus fremden Folien sind für
  dein persönliches Lernen; veröffentliche sie nicht ohne Erlaubnis der Rechteinhaber.
- **Videos weitergeben:** Rein private, nicht berufliche Nutzung fällt nicht unter die
  EU-KI-Verordnung. Nutzt du erzeugte Videos beruflich (Lehre, Unternehmen, monetarisierte Kanäle),
  müssen Deepfakes – etwa eine geklonte echte Stimme oder der Avatar einer realen Person – nach
  Art. 50 Abs. 4 der KI-Verordnung seit dem 2. August 2026 klar erkennbar als KI-erzeugt
  offengelegt werden; ein Vermerk nur in den Metadaten der Datei reicht nicht. `AI_LABEL` blendet
  einen sichtbaren Hinweis ein – sinnvoll, sobald du ein Video weitergibst.
- **Keine Gewährleistung:** digilector wird ohne Gewähr bereitgestellt (siehe [LICENSE](LICENSE)).
  Für die Nutzung und die erzeugten Inhalte bist du selbst verantwortlich. Dieser Abschnitt ist
  keine Rechtsberatung.

## Funktionsweise

1. PPTX lesen (python-pptx): Formen, Gruppen, Tabellen, Bilder, Formeln, Notizen.
2. PDF → PNG rendern (LibreOffice, Poppler), die Boxen der Textzeilen und Wörter aus dem PDF übernehmen.
3. Notizen in Sätze zerlegen, jeden Satz einem Element zuordnen (LLM, Stichworte oder Marker).
4. Jeden Satz synthetisieren (audilekt), Tonspur pro Folie mit Pausen bauen → exakte Zeiten.
5. Wahlweise das Porträtfoto in ComfyUI mit der Tonspur animieren, ein Stück pro Folie.
6. Jede Folie mit FFmpeg rendern (`drawbox`, `overlay` + `sendcmd`), aneinanderhängen, den Avatar
   einblenden, Ton und Untertitel einbinden.

## Voraussetzungen

- Linux, Python ≥ 3.10, FFmpeg, LibreOffice Impress, Poppler (`pdftoppm`, `pdftotext`)
- Stimme: [audilekt](https://github.com/Dimitri-Ingenieur/audilekt) mit Drama 3 (NVIDIA-GPU mit
  ≥ 48 GB VRAM) – oder jede andere TTS über `TTS=cmd`
- Zuordnung (optional): lokaler OpenAI-kompatibler LLM-Server; ein multimodales Modell ermöglicht `LLM_VISION=1`
- Foto-Avatar (optional): [ComfyUI](https://github.com/comfyanonymous/ComfyUI) mit dem Node-Paket
  LongCat Avatar Native und seinen Modellen (rund 45 GB) – oder ein aktuelles ComfyUI mit dem
  Node-Paket comfyui-h3-audio-drive-auto und den Modellen von MiniMax H3 (rund 37 GB), siehe
  [Avatar](#avatar-optional)
- Deutsche und englische Sprechertexte (die Satztrennung kennt beide)

## Installation

Nur dieser Schritt braucht Internet.

```bash
# Systempakete (Debian/Ubuntu)
sudo apt install libreoffice-impress poppler-utils ffmpeg \
                 fonts-crosextra-carlito fonts-crosextra-caladea

# digilector
git clone https://github.com/Dimitri-Ingenieur/digilector.git && cd digilector
pip install .                    # installiert den Befehl `digilector` (einzige Abhängigkeit: python-pptx)
cp digilector.env.example digilector.env    # danach die Pfade anpassen
```

**Stimme (audilekt + Drama 3):** audilekt mit Drama 3 wie in seiner
[README](https://github.com/Dimitri-Ingenieur/audilekt#installation) beschrieben installieren,
standardmäßig nach `~/audilekt` (sonst `AUDILEKT_DIR` und `AUDILEKT_PY` in `digilector.env` setzen).
Deine Stimme kommt als `name.wav` und `name.txt` in den Ordner `voices/` von audilekt (siehe
[dort](https://github.com/Dimitri-Ingenieur/audilekt#stimmen)) – deine eigene oder eine synthetische,
siehe [Zweck und verantwortungsvolle Nutzung](#zweck-und-verantwortungsvolle-nutzung) –, in
`digilector.env` dann `TTS_VOICE=name`. Ohne `TTS_VOICE` nimmt audilekt seine erste Stimme.
Stattdessen kann `TTS_REF_WAV` eine Stimmprobe (Transkript als `.txt` daneben) mit jeder Anfrage
schicken; audilekt nimmt das nur von localhost an oder mit seinem Token (`TTS_API_KEY`).

## Schnelltest (ohne GPU)

```bash
tests/smoke_test.sh            # baut examples/demo_deck.py und rendert es mit Platzhalter-Ton
tests/speech_test.sh           # der audilekt-Client gegen ein Fake-audilekt und ein Fake-LLM
tests/avatar_test.sh           # der Foto-Avatar gegen ein Fake-ComfyUI
tests/dot_test.sh              # der Laserpunkt, Bild für Bild
tests/web_test.sh              # die Weboberfläche gegen ein Fake-audilekt und ein Fake-ComfyUI
```

## Benutzung

```bash
# 1) erst die Zuordnung prüfen (schnell, ohne TTS)
DEBUG=1 STOP_AFTER=map ./digilector.sh vorlesung.pptx
#    vorlesung_digilector/mapping.tsv      Satz -> Element
#    vorlesung_digilector/debug/sNNN.png   Folien mit Elementnummern

# 2) Falsches mit Markern im Sprechertext korrigieren (siehe unten)

# 3) Video rendern
./digilector.sh vorlesung.pptx                       # -> vorlesung.mp4 + vorlesung.srt
./digilector.sh vorlesung.pptx --pdf vorlesung.pdf   # PDF-Export aus PowerPoint
./digilector.sh vorlesung.pptx --notes text.txt      # Sprechertext aus Datei ("--- 3" je Folie)
```

`digilector.sh` liest `digilector.env`. Läuft audilekt noch nicht, startet es audilekt nur für die
TTS-Phase; ein bereits laufendes audilekt (z. B. als systemd-Dienst) wird benutzt und nicht
angetastet. Der Befehl `digilector` nimmt dieselben Umgebungsvariablen.

### Marker

Irgendwo im Satz einfügen; sie gelten ab diesem Satz bis zum nächsten Marker.

| Marker | Wirkung |
|---|---|
| `[[Kathode]]` | Element markieren, das diesen Text enthält |
| `[[#4]]` | Element 4 markieren (Nummern aus `DEBUG=1`) |
| `[[-]]` | nichts markieren |
| `[[auto]]` | zurück zur automatischen Zuordnung |

## Weboberfläche

Dasselbe im Browser, auch vom Smartphone: Foliensatz hochladen, Stimme und Markierung wählen, den
Fortschritt verfolgen, das Video ansehen und herunterladen.

```bash
./digilector.sh --web            # danach http://<dieser Rechner>:8091 öffnen (audilekt hat 8090)
```

- **Hochladen:** die PPTX mit Sprechernotizen, dazu wahlweise der PDF-Export aus PowerPoint, ein
  Sprechertext (`.txt`, „--- 3“ je Folie) und als Avatar ein Porträtfoto oder ein Talking-Head-Video.
  Mehrere Foliensätze auf einmal werden zu mehreren Aufträgen.
- **Einstellungen:** Stimme (aus `voices/` von audilekt), Markierungsstil und -farbe, Zuordnung,
  Untertitel, Videoformat; unter „Weitere Einstellungen“ KI-Hinweis, Ecke und Höhe des Avatars,
  Bildrate, Sprache der Untertitel und Pausen. Die Vorgaben kommen aus `digilector.env`, deine
  letzte Wahl merkt sich der Browser.
- **Aufträge:** Es läuft einer nach dem anderen (die GPU), die übrigen warten. Jeder Auftrag zeigt
  Schritt, Fortschritt und Restzeit und lässt sich abbrechen; „Fortsetzen“ macht dort weiter, wo er
  stand.
- **Ergebnis:** auf der Seite abspielen, MP4, Untertitel, Tonspur und Zuordnung (Satz → Element)
  herunterladen. Sätze, vor denen audilekt gewarnt hat, stehen in einer Liste, jeweils mit einem
  Sprung an ihre Stelle im Video; „Diese Sätze neu erzeugen“ synthetisiert nur sie neu.
- **Avatar:** Ein Foto (PNG, JPG, WEBP) animiert ComfyUI mit der Tonspur, in einem eigenen Schritt
  mit Fortschritt je Abschnitt; die Statuszeile zeigt, ob ComfyUI bereit ist. Bei einem Foto bietet
  das Formular das Modell an („Avatar-Modell“: LongCat-Video-Avatar oder MiniMax H3, siehe
  [Avatar](#avatar-optional)); bei MiniMax H3 erscheint der Lizenzhinweis mit einem Link zur Lizenz.
  „Avatar hinzufügen“ ergänzt einen fertigen Auftrag um ein Foto oder Video und fragt nach dem Modell,
  „Avatar-Modell wechseln“ animiert dasselbe Foto mit einem anderen: Sprachausgabe und Zuordnung
  kommen aus dem Cache. Für einen anderswo erzeugten Talking Head lädt „Tonspur“ die Sprachaufnahme
  herunter.
- **Schnelle Wiederholungen:** „Neu mit den aktuellen Einstellungen“ rendert einen Auftrag mit den
  Einstellungen im Formular. Sprachausgabe und Zuordnung kommen aus Caches, die alle Aufträge
  teilen; ein korrigierter Foliensatz kostet so nur die geänderten Sätze.

Zur Wahl stehen die Workflows `comfyui/avatar_<name>.json`, dazu eine als `AVATAR_WORKFLOW` gesetzte
Workflow-Datei („Eigener Workflow“); `AVATAR_WORKFLOW` in `digilector.env` legt auch die Vorauswahl
fest. Aufträge, ihre Dateien und die Caches liegen in `data/` (`WEB_DATA`) und werden nach 30 Tagen
gelöscht (`WEB_KEEP_DAYS`). Weitere Einstellungen: `WEB_HOST` (`0.0.0.0`), `WEB_PORT` (`8091`),
`WEB_TITLE`, `WEB_MAX_UPLOAD_MB` (`2048`), siehe `digilector.env.example`.

**Sicherheit:** Es gibt keinen Login, und der Dienst lauscht auf allen Netzwerkschnittstellen.
Betreibe ihn nur in einem vertrauenswürdigen Netz, oder setze `WEB_HOST=127.0.0.1` und nutze einen
SSH-Tunnel (`ssh -L 8091:localhost:8091 <rechner>`). Wie bei der Seite von audilekt kann jeder, der
die Seite öffnen kann, Texte mit den eingerichteten Stimmen sprechen lassen (`voices/` von
audilekt, `TTS_REF_WAV`); Stimmproben lassen sich nicht hochladen.

**Als Dienst starten:** `~/.config/systemd/user/digilector.service`, Pfad anpassen:

```ini
[Service]
ExecStart=/pfad/zu/digilector/digilector.sh --web
# digilector web beendet einen laufenden Auftrag selbst, nach dem Neustart läuft er weiter;
# ein vom Auftrag gestartetes LLM oder ComfyUI zu beenden, kann eine Minute dauern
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

Liegt python-pptx in einer conda-Umgebung, gehört deren Python als `DIGILECTOR_PY` in
`digilector.env`, denn systemd aktiviert keine Umgebung.

## Einstellungen

Alle Optionen sind Umgebungsvariablen (vollständige Liste im Kopf von `digilector.py`):

| Variable | Standard | Bedeutung |
|---|---|---|
| `STYLE` | `box` | `box`, `spot` (Rest abdunkeln), `dot` (Laserpointer), `both` (Rahmen + Punkt), `spotdot` (Spotlight + Punkt) |
| `MAP` | `auto` | `auto` (LLM wenn erreichbar), `llm`, `lexical`, `none` |
| `LLM_URL` / `LLM_SERVER` | `127.0.0.1:8000/v1` / – | LLM-Adresse / Startbefehl, wenn digilector es starten soll |
| `LLM_VISION` | `0` | zusätzlich das Folienbild mit nummerierten Elementen schicken |
| `TTS` | `speech` | `speech` (audilekt), `cmd` (`TTS_CMD`, Text auf stdin, `{out}` = WAV), `dummy` |
| `TTS_URL` / `TTS_SERVER` | `http://127.0.0.1:8090/v1/audio/speech` / – | Speech-API von audilekt / Startbefehl, wenn digilector es starten soll |
| `TTS_VOICE` | – | Stimme aus `voices/` von audilekt; leer: die erste Stimme von audilekt |
| `TTS_REF_WAV` | – | Stimmprobe statt `TTS_VOICE` (Transkript als `.txt` daneben oder `TTS_REF_TEXT`) |
| `TTS_JOBS` | `8` | parallele Anfragen (`cmd`, `dummy`: `1`); deutlich unter `http_threads` von audilekt (32) halten |
| `TTS_TIMEOUT` | `1500` | Sekunden je Anfrage; die erste nach einer Pause lädt das Modell |
| `TTS_RELEASE` | `1` | VRAM von audilekt nach der TTS-Phase freigeben; `0` lässt das Modell geladen (schneller beim Iterieren) |
| `TTS_RETRY_WARNED` | `0` | `1` erzeugt die Sätze aus `tts_warnings.tsv` neu, den Rest nimmt es aus dem Cache |
| `TTS_API_KEY` | – | Bearer-Token (`api_token` von audilekt), nötig für `TTS_REF_WAV` und die VRAM-Freigabe von einem anderen Rechner |
| `AI_LABEL` / `AI_LABEL_POS` | – / `bl` | sichtbarer Hinweis im Video, z. B. `KI-generierte Stimme` / Ecke `tl` `tr` `bl` `br` (`tl` bei `SUBS=burn`) |
| `PAUSE_START` `PAUSE_SENT` `PAUSE_END` | `0.5` `0.35` `0.8` | Pausen in Sekunden |
| `SUBS` | `soft` | `soft` (MP4-Spur), `burn`, `off` |
| `W` `H` `FPS` | `1920` `1080` `30` | Videoformat |
| `VENC` | `auto` | `h264_nvenc` wenn vorhanden, sonst `libx264` |
| `AVATAR` | – | Porträtfoto (`.png` `.jpg` `.webp`), das ComfyUI animiert – ein PNG mit transparentem Hintergrund erscheint ohne Hintergrund –, oder ein Talking-Head-Video |
| `AVATAR_H` / `AVATAR_POS` | `320` / `br` | Höhe des Avatars in Pixeln / Ecke `tl` `tr` `bl` `br` |
| `COMFY_URL` / `COMFY_SERVER` | `http://127.0.0.1:8188` / – | ComfyUI / Startbefehl, wenn digilector es starten soll (in `COMFY_SERVER_CWD`) |
| `AVATAR_WORKFLOW` | `longcat` | `longcat` (LongCat-Video-Avatar) oder `h3` (MiniMax H3, Lizenz beachten) – die Workflows in `comfyui/` – oder der Pfad eines eigenen ComfyUI-Workflows im API-Format |
| `AVATAR_CHUNK` | `120`, H3: `14` | längstes Stück Sprache je ComfyUI-Auftrag in Sekunden; ein Stück pro Folie, längere Folien werden in einer Pause geteilt; bei H3 höchstens 15 |
| `AVATAR_OFFSET` | `0` | den Avatar so viele Sekunden später als die Sprache zeigen (negativ: früher); ohne Angabe wie im Video, das der Workflow speichert (H3: sein `audio_offset_frames`) |
| `AVATAR_FADE` | `0.4` | wo ein Stück endet und das nächste beginnt, blendet das eine in so vielen Sekunden in das andere über, in der Pause dort; `0`: harter Schnitt |
| `AVATAR_RETRY` | `2` | ein Stück eines freigestellten Fotos, in dem das Modell den Schirm durch einen eigenen Hintergrund ersetzt hat, wird bis zu so oft mit einem anderen Seed neu animiert; die beste Fassung bleibt; `0`: nie |
| `AVATAR_KEY` | `auto` | ein Foto mit transparentem Hintergrund wird vor einem Greenscreen animiert (blau, wenn die Person Grün zeigt), der wieder herausgerechnet wird – abseits der Person zeigt sich nichts vom Hintergrund: `auto`, `green`, `blue`, `off` (das Foto, wie es ist) |
| `AVATAR_SEED` | – | jedes Stück wird mit einem eigenen Seed animiert, aus seiner Sprache und dem Foto; eine Zahl: eine neue Fassung jedes Stücks; `workflow`: der im Workflow gespeicherte Seed für alle Stücke |
| `COMFY_RELEASE` | `1` | Modelle von ComfyUI danach entladen; `0` lässt sie geladen |
| `DEBUG` / `STOP_AFTER` | `0` / – | Debug-Bilder / nach `extract`, `map` oder `tts` anhalten |

## Offline als Prinzip

- digilector verbindet sich nur mit localhost/LAN und bricht sonst ab (`ALLOW_REMOTE=1` übersteuert).
  Auch audilekt und ComfyUI laufen lokal, auf deiner eigenen GPU.
- Selbst gestartete Dienste bekommen `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1` und
  `VLLM_NO_USAGE_STATS=1`.
- Antwortet unter der Adresse schon ein Dienst, wird er benutzt und weiterlaufen gelassen.
- Ein Dienst, den digilector gestartet hat, wird beendet, wenn digilector endet – auch wenn
  digilector abgeschossen wird oder die SSH-Sitzung abbricht: Dann beendet ihn ein kleiner
  Wächterprozess. `TTS_SERVER_KEEP=1`, `LLM_SERVER_KEEP=1` und `COMFY_SERVER_KEEP=1` lassen ihn
  weiterlaufen.
- GPU: audilekt lädt Drama 3 mit dem ersten Satz. digilector bittet audilekt, den VRAM freizugeben
  (`POST /api/backend/stop`), bevor es ein LLM über `LLM_SERVER` startet, nach der TTS-Phase und bevor
  ComfyUI den Avatar animiert. So laufen die Phasen nacheinander (`TTS_RELEASE=0` lässt das Modell
  geladen, bis audilekt es nach Leerlauf selbst entlädt – außer es folgt der Avatar). ComfyUI entlädt
  seine Modelle danach (`COMFY_RELEASE`). Ein dauerhaft laufendes LLM (z. B. vLLM) muss Platz für
  Drama 3 und das Avatar-Modell lassen – oder das LLM über `LLM_SERVER` von digilector starten lassen.
- Liegt alles im Cache, wird gar kein Dienst kontaktiert.

## Avatar (optional)

Ein Porträtfoto spricht in einer Ecke des Videos mit. ComfyUI animiert es lokal mit der Tonspur:

```bash
AVATAR=portrait.png ./digilector.sh vorlesung.pptx                      # .png .jpg .jpeg .webp
AVATAR=portrait.png AVATAR_WORKFLOW=h3 ./digilector.sh vorlesung.pptx   # MiniMax H3 statt LongCat
AVATAR=portrait.png AVATAR_H=360 AVATAR_POS=bl FPS=25 ./digilector.sh vorlesung.pptx
```

Nach der Sprachausgabe schickt digilector Foto und Tonspur in Stücken an ComfyUI – eines pro Folie,
Folien über zwei Minuten (`AVATAR_CHUNK`, MiniMax H3: 14 s) werden in einer Pause geteilt – und setzt
die Clips bildgenau zusammen, sodass Lippen und Stimme im ganzen Video synchron bleiben. Wo ein Stück
endet und das nächste beginnt, blendet das eine in der Pause dort in das andere über (`AVATAR_FADE`,
0,4 s): Der Kopf bewegt sich weiter, als wäre er in einem Stück aufgenommen. Jedes Stück
landet im Cache: Nach einer Änderung werden nur die Stücke der geänderten Folien neu animiert, und
andere Einstellungen (Stil, Untertitel, Ecke, Größe) brauchen ComfyUI gar nicht. In der
[Weboberfläche](#weboberfläche) wählst du das Foto neben dem Foliensatz aus oder ergänzt es bei einem
fertigen Auftrag mit „Avatar hinzufügen“.

**Ohne Hintergrund:** Mit einem PNG mit transparentem Hintergrund – die Person freigestellt, Kopf und
Schultern – erscheint der sprechende Kopf direkt auf den Folien. ComfyUI bekommt das Foto vor einem
Greenscreen (blau, wenn die Person Grün zeigt, etwa einen grünen Pullover), und digilector rechnet ihn
aus den animierten Clips wieder heraus, samt weicher Kanten und farbigem Schimmer auf Haar und Haut; der
Kopf steht dann auf dem unteren Rand des Videos. Schneide die Person unten am Bildrand ab, dann ist
diese Kante die des Videos. `AVATAR_KEY=green` oder `blue` wählt die Farbe, `off` schickt das Foto,
wie es ist. Ein JPG oder ein PNG ohne Transparenz behält wie bisher seinen Hintergrund als Rechteck.

Was ein Modell in den Schirm malt – einen Fleck, einen Schatten, eine Lichtänderung –, zeigt sich
abseits der Person nicht: digilector nimmt, wo die Person ist, aus dem ersten Bild der Stücke, in dem das
Modell vom Foto ausgeht, und nimmt hinzu, was später damit verbunden ist, bis zu einem Zwölftel der Höhe
entfernt (der gedrehte Kopf); nur dort, mit einem weichen Rand, zeigt sich etwas vom Clip. Wie dunkel das
Modell den Schirm stellenweise gemalt hat, lernt es aus dem Hintergrund selbst, sodass auch dunklere
Stellen verschwinden. `key_matte.png` im Arbeitsordner zeigt, wo die Person sein kann. Ab und zu ersetzt
ein Modell den Schirm durch einen eigenen Hintergrund – MiniMax H3 malte einmal eine Folie mit Tabelle
hinter die Person, als sein Prompt noch von einem Vortrag sprach: digilector bemerkt das am Stück (abseits
der Person kaum noch Schirm) und animiert dieses Stück mit einem anderen Seed neu, bis zu `AVATAR_RETRY`
Mal (Standard 2); die beste Fassung bleibt, `avatar.tsv` nennt ihren Seed.

**Jedes Stück eine eigene Fassung:** Die Workflows haben einen festen Seed (42), damit finge jedes Stück
mit demselben Rauschen und denselben Bewegungen an. digilector gibt jedem Stück einen eigenen Seed, aus
seiner Sprache und dem Foto: Dasselbe Stück bekommt denselben Seed wieder und bleibt im Cache, die Stücke
unterscheiden sich. `AVATAR_SEED=2` (eine beliebige Zahl) erzeugt eine neue Fassung jedes Stücks,
`AVATAR_SEED=workflow` nimmt für alle den Seed des Workflows; `avatar.tsv` listet die Seeds.

Zwei Workflows liegen bei, `AVATAR_WORKFLOW` wählt (in der Weboberfläche: „Avatar-Modell“):

| | `longcat` (Standard) | `h3` |
|---|---|---|
| Modell | [LongCat-Video-Avatar 1.6](https://huggingface.co/meituan-longcat/LongCat-Video-Avatar-1.6) von Meituan | [MiniMax H3](https://github.com/MiniMax-AI/MiniMax-H3) von MiniMax |
| Gemacht für | sprechende Porträts: lippensynchron zur vorgegebenen Sprache | Video mit Ton aller Art; ein Node-Paket setzt die vorgegebene Sprache fest in seine Tonspur |
| Clips | beliebig lang (es setzt Abschnitt für Abschnitt fort), 25 fps | 5 bis 15 s, 24 fps |
| Download | rund 45 GB | rund 37 GB |
| Lizenz | MIT | MiniMax H3 Community License: **nicht in der EU, im Vereinigten Königreich, in Südkorea und in den USA** |

ComfyUI muss laufen, während digilector animiert – oder digilector startet es für diesen Schritt und
beendet es danach: `COMFY_SERVER` (und `COMFY_SERVER_CWD`) in `digilector.env` setzen, siehe
`digilector.env.example`. Der Befehl `digilector` aus `pip install` findet die Workflows in
`comfyui/` nicht: `AVATAR_WORKFLOW` auf den Pfad der Datei setzen. ComfyUI bewahrt die hochgeladenen
Dateien in `ComfyUI/input/digilector/` und die Clips in `ComfyUI/output/digilector/` auf; digilector
hat eigene Kopien im Cache (`vorlesung_digilector/avatar/`), beide Ordner lassen sich also jederzeit
leeren.

### LongCat-Video-Avatar

Der Workflow `comfyui/avatar_longcat.json` nutzt LongCat-Video-Avatar 1.6 von Meituan (Gewichte unter
MIT-Lizenz) über das Node-Paket
[LongCat Avatar Native](https://github.com/PedroMarinhoDev/ComfyUI-LongCat-Avatar): lippensynchron zur
vorgegebenen Sprache, beliebig lang (es setzt Abschnitt für Abschnitt fort), das Gesicht bleibt das
des Fotos.

**Einrichten, einmalig:**

1. Das Node-Paket in ComfyUI installieren (vom Autor mit ComfyUI 0.44 getestet): ComfyUI-Manager →
   „LongCat Avatar Native“, oder `comfy node install longcat-avatar-native`, oder das Repository nach
   `ComfyUI/custom_nodes` klonen. ComfyUI neu starten.
2. Die Modelle herunterladen (rund 45 GB). Das Hugging-Face-Repository
   `PedroMarinhoDev/LongCat-Video-Avatar-1.6-ComfyUI` hat die Ordner von `ComfyUI/models`:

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

   Text-Encoder und VAE sind die von Wan 2.1. Heißen deine anders, oder nimmst du ein kleineres,
   quantisiertes LongCat-Modell aus demselben Ordner (int8 mit 14,9 GiB statt 29,5 GiB, etwa für eine
   GPU mit 24 GB), dann die Namen in `comfyui/avatar_longcat.json` anpassen.
3. Einmal in ComfyUI prüfen: `comfyui/avatar_longcat.json` ins ComfyUI-Fenster ziehen, in
   „digilector image“ ein Foto und in „digilector audio“ eine kurze WAV wählen, ausführen.

**Zeit und GPU:** Der Autor des Node-Pakets hat auf einer RTX 4090 rund 16 s Rechenzeit pro Sekunde
Video gemessen, bei 768 × 512 (so viele Pixel, wie dieser Workflow rendert) mit dem int8-Modell –
eine lange Vorlesung dauert Stunden, probiere also zuerst einen kurzen Foliensatz. audilekt gibt
seinen VRAM frei, bevor ComfyUI anfängt, und ComfyUI entlädt seine Modelle danach.

**Tipps:** ein frontales Porträt (Gesicht und Schultern, gleichmäßiges Licht, ruhiger Hintergrund);
der Workflow schneidet es mittig auf 512 × 768 zu, die 480p-Größe von LongCat für Hochformat 2:3
(`width`, `height` im Node „LongCat Avatar Video“; 800 × 1152, die 720p-Größe, ist schärfer, aber
langsamer).
LongCat erzeugt 25 Bilder pro Sekunde: Mit `FPS=25` werden sie 1:1 übernommen, bei 30 fps wird jedes
fünfte Bild doppelt gezeigt. Die Bildrate vor dem ersten Lauf festlegen: Die Stücke enden auf ganzen
Bildern, eine andere Bildrate ergibt also neue Stücke. Die Modellkarte nennt keine Sprachen; die
Lippensynchronität deutscher Sprache zuerst an einem kurzen Foliensatz prüfen. Der Prompt im Node
„Prompt“ beschreibt lebendiges Sprechen in die Kamera und einen Hintergrund, der wie im ersten Bild
bleibt; das LongCat-Team empfiehlt längere, beschreibende Prompts
mit Wörtern wie *speaking* und *talking*, ergänze dort also die Person (auf Englisch: Alter, Haare,
Kleidung). Gegen sich wiederholende Bewegungen empfiehlt es `ref_img_index` 30 in „LongCat Avatar Video“
(Standard 10: das Gesicht bleibt näher am Foto).

### MiniMax H3

> **Lizenz:** MiniMax H3 steht unter der
> [MiniMax H3 Community License](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE). Sie
> schließt die EU, das Vereinigte Königreich, Südkorea und die USA aus: Dort dürfen weder das Modell
> noch die damit erzeugten Videos genutzt werden. Für kommerzielle Nutzung kann eine eigene Lizenz
> von MiniMax nötig sein. Lies die Lizenz, bevor du H3 nutzt. digilector wiederholt diesen Hinweis im
> Log und in der Weboberfläche; er ist keine Rechtsberatung.

[MiniMax H3](https://github.com/MiniMax-AI/MiniMax-H3) ist ein großes allgemeines Modell für Video mit
Ton (Dialoge in 11 Sprachen, darunter Deutsch). ComfyUIs eigene H3-Nodes nehmen eine Tonspur nur als
Vorgabe, deshalb nutzt der Workflow `comfyui/avatar_h3.json` das Node-Paket
[comfyui-h3-audio-drive-auto](https://github.com/lebao-arch/comfyui-h3-audio-drive-auto) (MIT): Es
setzt die Sprache fest in die Tonspur von H3, sodass der Mund mit ihr zusammen entsteht, und macht
den Clip so lang wie die Sprache. Das Foto ist das erste und das letzte Bild jedes Clips: Jedes Stück
endet in der Haltung des Fotos, mit der das nächste beginnt. H3 ist auf Clips von 5 bis 15 s mit
24 fps trainiert: digilector teilt die Tonspur in Stücke bis 14 s (`AVATAR_CHUNK`, höchstens 15) und
lässt H3 ein kürzeres Stück mit Stille nach der Sprache bis 5,2 s animieren; der Clip wird wieder
gekürzt.

**Einrichten, einmalig:**

1. ComfyUI aktualisieren: Die Nodes für MiniMax H3 gehören in aktuellen Versionen zu ComfyUI selbst.
2. Das Node-Paket installieren und ComfyUI neu starten:

   ```bash
   cd ~/ComfyUI/custom_nodes
   git clone https://github.com/lebao-arch/comfyui-h3-audio-drive-auto
   ```

   Fehlt ComfyUI danach der Node „H3 Audio Drive Auto“, nennt sein Log den Grund – meist das
   Python-Paket `soundfile`: es in die Umgebung von ComfyUI installieren (`pip install soundfile`) und
   ComfyUI noch einmal neu starten.
3. Die Modelle herunterladen (rund 37 GB), aus dem Hugging-Face-Repository `Comfy-Org/MiniMax-H3` –
   oder, etwa in China, aus demselben Repository bei ModelScope. Beide haben die Ordner von
   `ComfyUI/models`:

   ```bash
   cd ~/ComfyUI/models
   hf download Comfy-Org/MiniMax-H3 --local-dir . \
     diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors \
     text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors \
     vae/minimax_h3_video_vae_int8_convrot.safetensors vae/minimax_h3_audio_vae_fp32.safetensors
   # oder von ModelScope (pip install modelscope):
   modelscope download --model Comfy-Org/MiniMax-H3 --local_dir . \
     diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors \
     text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors \
     vae/minimax_h3_video_vae_int8_convrot.safetensors vae/minimax_h3_audio_vae_fp32.safetensors
   ```

   Das sind die Dateien der H3-Vorlage von ComfyUI (Bild zu Video): das Modell für erstes und letztes
   Bild (int8, 19,5 GB), der Text-Encoder Qwen3-VL 32B (NVFP4, 14,6 GB), der Video-VAE (2,6 GB) und
   der Audio-VAE (0,6 GB).
4. Einmal in ComfyUI prüfen: `comfyui/avatar_h3.json` ins ComfyUI-Fenster ziehen, in
   „digilector image“ ein Foto und in „digilector audio“ eine WAV von 5 bis 10 s wählen, ausführen und
   schauen, ob Lippen und Stimme zusammenpassen.

**Zeit und GPU:** mit digilector noch nicht gemessen; jedes Stück braucht 20 Sampling-Schritte. Eine
Vorlesung von 30 Minuten ergibt rund 130 Stücke – probiere zuerst einen kurzen Foliensatz.

**Tipps:**

- Der Workflow schneidet das Foto mittig auf 384 × 576 zu: schnell, aber am unteren Rand (die
  ComfyUI-Vorlage beginnt bei 0,2 MP; nativ wären es bei diesem Format 768 × 1152). Für mehr
  Details `width` und `height` in den Nodes „Photo cropped to the canvas“, „H3 Audio Drive Auto“
  und „MiniMax H3 Image to Video“ auf dieselben größeren Werte setzen (Vielfache von 32, z. B.
  576 × 864 oder 768 × 1152) – das kostet Zeit und VRAM.
- H3 erzeugt 24 Bilder pro Sekunde: `FPS=24` übernimmt sie 1:1 (auch in der Weboberfläche).
- digilector zeigt Bild und Stimme wie im Video, das der Workflow in ComfyUI speichert. Verschiebst
  du dort die Stimme mit `audio_offset_frames` in „H3 Audio Drive Auto“ (Bilder bei 24 fps, positiv:
  die Stimme später), zeigt digilector den Avatar entsprechend früher. Liegen Lippen und Stimme im
  fertigen Video auseinander, `AVATAR_OFFSET` in Schritten von 0,05 s setzen (positiv: der Avatar
  später): Die Stücke kommen aus dem Cache.
- Der Prompt in „MiniMax H3 Image to Video“ beschreibt lebendiges Sprechen in die Kamera und einen
  Hintergrund, der wie im ersten Bild bleibt (bei einem „Vortrag“ malte H3 eine Folie hinter die Person);
  ändert H3 Person, Kleidung oder Stimmung, beschreibe sie dort (auf Englisch).

### Eigener Workflow

Jeder ComfyUI-Workflow, der ein Foto mit Sprache animiert, lässt sich nutzen
(`AVATAR_WORKFLOW=mein_workflow.json`), zum Beispiel InfiniteTalk oder Wan2.2-S2V aus den Vorlagen
von ComfyUI; als `comfyui/avatar_<name>.json` gespeichert, ist er als `AVATAR_WORKFLOW=<name>` und in
der Weboberfläche wählbar:

- mit Workflow → Export (API) speichern;
- genau ein „Load Image“- und ein „Load Audio“-Node – gibt es mehr, füllt digilector die mit den
  Titeln „digilector image“ und „digilector audio“;
- am Ende ein „Save Video“- (oder „Video Combine“-)Node, bei mehreren der mit dem Titel
  „digilector video“;
- der Seed des Stücks (`AVATAR_SEED`) kommt in jeden Eingang `seed` und `noise_seed`;
- das Video ist so lang wie der Ton: Ein längeres wird gekürzt, bei einem kürzeren bleibt das letzte
  Bild stehen und digilector warnt;
- Modelle, die über lange Clips abdriften, brauchen kürzere Stücke, etwa `AVATAR_CHUNK=60` für
  InfiniteTalk.

### Ein fertiges Video

Ein anderswo aus `vorlesung_digilector/narration.wav` erzeugter Talking Head geht wie bisher:
`AVATAR=avatar.mp4`. Nur der letzte Schritt wird neu kodiert; ein kürzerer Clip (z. B. nur die
Einleitung) verschwindet nach seinem Ende.

## Grenzen

- PowerPoint-Animationen werden nicht nachgespielt; jede Folie erscheint im Endzustand.
- LibreOffice rendert nah an PowerPoint, aber nicht identisch – Carlito/Caladea retten
  Calibri/Cambria-Layouts, `--pdf` liefert das exakte Aussehen.
- `TTS_EXPAND` schreibt gängige deutsche Abkürzungen („z. B.“) vor der Synthese aus; mit `0` abschalten.
- Der Foto-Avatar beginnt jedes Stück wieder beim Foto. digilector schneidet in Pausen und blendet
  die Stücke dort ineinander über, und mit MiniMax H3 endet jedes Stück in der Haltung des Fotos; hat
  sich der Kopf am Ende eines LongCat-Stücks weit davon entfernt, zeigt die Überblendung kurz beide
  Haltungen.
- Damit ein transparentes Foto wieder freigestellt werden kann, braucht der animierte Clip einen
  einfarbigen Hintergrund. Was das Modell abseits der Person hineinmalt, bleibt weg, ein Stück, in dem es
  den Schirm ersetzt hat, wird neu animiert; ein Schatten oder Fleck direkt neben der Person kann sichtbar
  bleiben, und ersetzt das Modell den Hintergrund in jeder Fassung, zeigt er sich nahe der Person und
  digilector warnt.

## Fehlersuche

| Meldung | Ursache |
|---|---|
| `no TTS service answers at …` | audilekt läuft nicht und `TTS_SERVER` ist leer: audilekt starten oder `AUDILEKT_DIR` / `TTS_SERVER` setzen |
| `TTS HTTP 503: … eine Transkription läuft` | während einer Transkription lädt audilekt Drama 3 nicht; später noch einmal |
| `TTS HTTP 503: … GB frei, … GB nötig` | andere Programme belegen den VRAM: digilector listet unter der Meldung die Prozesse auf der GPU und nennt ein LLM oder ComfyUI, das es kennt. VRAM freigeben und neu starten – fertige Sätze kommen aus dem Cache |
| `TTS HTTP 403: …` | Stimmprobe (`TTS_REF_WAV`) von einem anderen Rechner: `TTS_API_KEY` auf den `api_token` von audilekt setzen; bei `… (enable_tts = 0)` ist das Vorlesen in der Konfiguration von audilekt abgeschaltet |
| `audilekt refused to free the VRAM (HTTP 403)` | dasselbe bei der VRAM-Freigabe von einem anderen Rechner |
| `voice … not found` / `TTS HTTP 400: Die Stimme … gibt es nicht.` | unbekannte `TTS_VOICE`; die Meldung nennt die Stimmen in `voices/` von audilekt |
| `TTS warning: slide …, sentence … (zu lang)` | audilekt fand keinen sauberen Take; die Sätze aus `tts_warnings.tsv` anhören, mit `TTS_RETRY_WARNED=1` neu erzeugen |
| `LLM server exited … out of memory` | ein anderer GPU-Dienst belegt den VRAM (nach `audilekt is busy` ist das TTS-Modell noch geladen) |
| `… URL … is not local` | Adresse zeigt ins Internet; lokalen Dienst verwenden |
| `LibreOffice produced no PDF` | eine andere soffice-Instanz läuft |
| falsche Markierungen | `mapping.tsv` und Debug-Bilder prüfen, Marker setzen, `LLM_VISION=1` probieren; der Laserpunkt: `dot.tsv` |
| `digilector: port 8091 on …: Address already in use` | die Weboberfläche läuft schon, oder ein anderes Programm belegt den Port: `WEB_PORT` setzen |
| `no ComfyUI answers at …` | ComfyUI läuft nicht und `COMFY_SERVER` ist leer: ComfyUI starten oder `COMFY_SERVER` setzen |
| `ComfyUI refused the workflow …: … does not exist` / `… may not be installed` | ein Node-Paket fehlt, digilector nennt es: „LongCat Avatar Native“ oder comfyui-h3-audio-drive-auto, bei `MiniMaxH3…` ComfyUI aktualisieren; danach ComfyUI neu starten |
| `ComfyUI lacks the node pack comfyui-h3-audio-drive-auto`, obwohl es installiert ist | das Paket wurde nicht geladen: siehe Log von ComfyUI, meist hilft `pip install soundfile` in der Umgebung von ComfyUI |
| `unknown avatar workflow '…' (AVATAR_WORKFLOW)` | `AVATAR_WORKFLOW` ist weder `longcat`, `h3` noch eine Datei |
| `ComfyUI refused the workflow …: Value not in list …` | eine Modelldatei fehlt in `ComfyUI/models` oder heißt anders, siehe [Avatar](#avatar-optional) |
| `ComfyUI failed on …: … out of memory` | ein anderer GPU-Dienst belegt den VRAM, z. B. ein dauerhaft laufendes LLM |
| `… is a workflow in UI format` | in ComfyUI mit Workflow → Export (API) speichern |
| `WARNING: … avatar piece(s) shorter than the speech` | der Workflow folgt nicht der Länge des Tons (feste Bildanzahl?) |

Server-Logs liegen im Arbeitsordner (`tts_server.log`, `llm_server.log`, `comfy_server.log`), das
Log von Drama 3 in `audilekt/data/backend.log`. Welches Avatar-Stück welchen Teil der Tonspur abdeckt,
steht in `avatar.tsv`.

WAVs aus digilector 0.1 (`TTS=fish`) in `<deck>_digilector/tts/` werden nicht mehr genutzt und
können gelöscht werden.

## Lizenz

GNU Affero General Public License v3.0 oder neuer (AGPL-3.0-or-later), siehe [LICENSE](LICENSE): Du darfst
digilector frei nutzen, untersuchen, ändern und weitergeben. Wer digilector weitergibt oder eine geänderte
Fassung anderen über ein Netzwerk anbietet (etwa über die Weboberfläche), muss den Quellcode unter
derselben Lizenz zugänglich machen. Versionen bis einschließlich Commit 1a3d626 (10. Dezember 2026) sind
unter der MIT-Lizenz erschienen.

Modelle und Werkzeuge, die mit digilector genutzt werden, haben
eigene Lizenzen (Drama 3: [Fish Audio Community License](https://huggingface.co/fishaudio/drama-3/blob/main/LICENSE);
LongCat-Video-Avatar: MIT; das Node-Paket LongCat Avatar Native, in ComfyUI installiert: GPL-3.0;
MiniMax H3: [MiniMax H3 Community License](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE),
die die EU, das Vereinigte Königreich, Südkorea und die USA ausschließt, siehe [MiniMax H3](#minimax-h3);
das Node-Paket comfyui-h3-audio-drive-auto: MIT).
**Built with Fish Audio.** Bitte lies [Zweck und verantwortungsvolle Nutzung](#zweck-und-verantwortungsvolle-nutzung),
bevor du eine Stimme klonst oder ein Video weitergibst.

## Danksagung

[python-pptx](https://github.com/scanny/python-pptx), [LibreOffice](https://www.libreoffice.org),
[Poppler](https://poppler.freedesktop.org), [FFmpeg](https://ffmpeg.org),
[audilekt](https://github.com/Dimitri-Ingenieur/audilekt), [SGLang-Omni](https://github.com/sgl-project/sglang-omni),
[Fish Audio Drama 3](https://huggingface.co/fishaudio/drama-3), [ComfyUI](https://github.com/comfyanonymous/ComfyUI),
[LongCat-Video-Avatar](https://github.com/meituan-longcat/LongCat-Video),
[LongCat Avatar Native](https://github.com/PedroMarinhoDev/ComfyUI-LongCat-Avatar),
[MiniMax H3](https://github.com/MiniMax-AI/MiniMax-H3) und
[comfyui-h3-audio-drive-auto](https://github.com/lebao-arch/comfyui-h3-audio-drive-auto). Die Idee eines Cursors, der dem
Vortrag folgt, stammt aus [Paper2Video](https://github.com/showlab/Paper2Video).
