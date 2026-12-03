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
- **Eine Stimme deiner Wahl:** [Fish Audio Drama 3](https://huggingface.co/fishaudio/drama-3) über den
  lokalen fish-speech-Server – mit 10–30 s Referenzaufnahme (deine eigene oder eine synthetische
  Stimme) oder mit einer Stimme, die das Modell selbst wählt – oder jede andere TTS über einen Befehl.
- **Weiß, worüber du sprichst:** Ein lokales LLM (jeder OpenAI-kompatible Server wie vLLM oder
  `llama-server` aus llama.cpp) ordnet jeden Satz einem Folienelement zu, auf Wunsch mit Blick auf
  das Folienbild. Ohne LLM übernimmt ein Stichwortabgleich.
- **Genaue Geometrie:** einzelne Aufzählungspunkte (auch mehrzeilig), Tabellenzeilen, Bilder,
  Diagramme und Formen in (skalierten) Gruppen – aus der gerenderten Seite, nicht geschätzt.
- **Markierungsstile:** Kasten, Spotlight, wandernder Laserpunkt oder Kasten + Punkt.
- **Manuelle Steuerung:** Marker im Sprechertext übersteuern die automatische Zuordnung.
- **Exakt synchron:** TTS pro Satz, bildgenaues Audio/Video, Untertitel (SRT + MP4-Spur),
  Lautheitsnormalisierung.
- **Schnelle Wiederholungen:** TTS pro Satz und Video pro Folie im Cache, nur Änderungen werden neu berechnet.
- **GPU-schonend:** startet TTS- und LLM-Dienst nur bei Bedarf und beendet sie danach, jede Phase
  bekommt den ganzen VRAM.
- **Avatar (optional):** Talking-Head-Video aus der Tonspur einblenden.
- **Als KI-erzeugt gekennzeichnet:** Jedes Video trägt einen Hinweis in den Metadaten, `AI_LABEL`
  blendet zusätzlich einen sichtbaren ein.

## Zweck und verantwortungsvolle Nutzung

digilector ist ein Werkzeug zum **Selbststudium**: Es macht aus Foliensätzen vertonte Videos, damit
du durch Zuschauen und Zuhören lernen kannst.

- **Stimmen und Gesichter:** Klone nur deine eigene Stimme oder eine Stimme, deren Inhaber
  ausdrücklich zugestimmt hat. Die Stimme eines Menschen ist ein personenbezogenes Datum und durch
  sein Persönlichkeitsrecht geschützt; sie ohne Erlaubnis zu verwenden, kann rechtswidrig sein.
  Dasselbe gilt für das Porträt eines Avatars. Eine echte Stimme brauchst du gar nicht: Ohne
  Referenz wählt das TTS-Modell eine eigene Stimme, oder du entwirfst eine synthetische Stimme (zum
  Beispiel mit Qwen3-TTS VoiceDesign) und nutzt sie als Referenz.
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

1. PPTX lesen (python-pptx): Formen, Gruppen, Tabellen, Bilder, Notizen.
2. PDF → PNG rendern (LibreOffice, Poppler), Textzeilen-Boxen aus dem PDF übernehmen.
3. Notizen in Sätze zerlegen, jeden Satz einem Element zuordnen (LLM, Stichworte oder Marker).
4. Jeden Satz synthetisieren, Tonspur pro Folie mit Pausen bauen → exakte Zeiten.
5. Jede Folie mit FFmpeg rendern (`drawbox`, `overlay` + `sendcmd`), aneinanderhängen, Ton und
   Untertitel einbinden.

## Voraussetzungen

- Linux, Python ≥ 3.10, FFmpeg, LibreOffice Impress, Poppler (`pdftoppm`, `pdftotext`)
- Stimme: NVIDIA-GPU mit ≥ 48 GB VRAM für Drama 3 – oder jede andere TTS über `TTS=cmd`
- Zuordnung (optional): lokaler OpenAI-kompatibler LLM-Server; ein multimodales Modell ermöglicht `LLM_VISION=1`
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

**Stimme (fish-speech + Drama 3)** – in einer eigenen conda-Umgebung, andere PyTorch-Stacks
bleiben unberührt:

```bash
sudo apt install portaudio19-dev libsox-dev
git clone https://github.com/fishaudio/fish-speech.git ~/fish-speech && cd ~/fish-speech
conda create -n fish python=3.12 -y && conda activate fish
pip install --extra-index-url https://download.pytorch.org/whl/cu129 -e ".[cu129]"
hf download fishaudio/drama-3 --local-dir checkpoints/drama-3
# fehlt in checkpoints/drama-3 die codec.pth: hf download fishaudio/s2-pro --local-dir checkpoints/s2-pro
```

Stimmprobe (optional): 10–30 s saubere Sprache als `sample.wav` aufnehmen – deine eigene oder eine
synthetische Stimme, siehe [Zweck und verantwortungsvolle Nutzung](#zweck-und-verantwortungsvolle-nutzung) –,
das wortgetreue Transkript daneben in `sample.txt`. Die Probe geht mit jeder Anfrage mit, ein
Registrieren am Server entfällt. Ohne Probe wählt das Modell eine eigene Stimme, die von Satz zu
Satz schwanken kann.

## Schnelltest (ohne GPU)

```bash
tests/smoke_test.sh            # baut examples/demo_deck.py und rendert es mit Platzhalter-Ton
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

`digilector.sh` liest `digilector.env` und startet Drama 3 nur für die TTS-Phase. Der Befehl
`digilector` nimmt dieselben Umgebungsvariablen.

### Marker

Irgendwo im Satz einfügen; sie gelten ab diesem Satz bis zum nächsten Marker.

| Marker | Wirkung |
|---|---|
| `[[Kathode]]` | Element markieren, das diesen Text enthält |
| `[[#4]]` | Element 4 markieren (Nummern aus `DEBUG=1`) |
| `[[-]]` | nichts markieren |
| `[[auto]]` | zurück zur automatischen Zuordnung |

## Einstellungen

Alle Optionen sind Umgebungsvariablen (vollständige Liste im Kopf von `digilector.py`):

| Variable | Standard | Bedeutung |
|---|---|---|
| `STYLE` | `box` | `box`, `spot` (Rest abdunkeln), `dot` (Laserpointer), `both` |
| `MAP` | `auto` | `auto` (LLM wenn erreichbar), `llm`, `lexical`, `none` |
| `LLM_URL` / `LLM_SERVER` | `127.0.0.1:8000/v1` / – | LLM-Adresse / Startbefehl, wenn digilector es starten soll |
| `LLM_VISION` | `0` | zusätzlich das Folienbild mit nummerierten Elementen schicken |
| `TTS` | `fish` | `fish`, `cmd` (`TTS_CMD`, Text auf stdin, `{out}` = WAV), `dummy` |
| `TTS_URL` / `TTS_SERVER` | `127.0.0.1:8090` / – | TTS-Adresse / Startbefehl |
| `TTS_REF_WAV` | – | optionale Stimmprobe (Transkript als `.txt` daneben oder `TTS_REF_TEXT`) |
| `AI_LABEL` / `AI_LABEL_POS` | – / `bl` | sichtbarer Hinweis im Video, z. B. `KI-generierte Stimme` / Ecke `tl` `tr` `bl` `br` (`tl` bei `SUBS=burn`) |
| `PAUSE_START` `PAUSE_SENT` `PAUSE_END` | `0.5` `0.35` `0.8` | Pausen in Sekunden |
| `SUBS` | `soft` | `soft` (MP4-Spur), `burn`, `off` |
| `W` `H` `FPS` | `1920` `1080` `30` | Videoformat |
| `VENC` | `auto` | `h264_nvenc` wenn vorhanden, sonst `libx264` |
| `AVATAR` | – | einzublendendes Talking-Head-Video |
| `DEBUG` / `STOP_AFTER` | `0` / – | Debug-Bilder / nach `extract`, `map` oder `tts` anhalten |

## Offline als Prinzip

- digilector verbindet sich nur mit localhost/LAN und bricht sonst ab (`ALLOW_REMOTE=1` übersteuert).
- Selbst gestartete Dienste bekommen `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1` und
  `VLLM_NO_USAGE_STATS=1`.
- Antwortet unter der Adresse schon ein Dienst, wird er benutzt und weiterlaufen gelassen. Drama 3
  braucht daneben aber ≥ 48 GB VRAM – ein dauerhaft laufendes vLLM vorher stoppen oder das LLM über
  `LLM_SERVER` von digilector starten lassen, dann laufen die Phasen nacheinander.
- Liegt alles im Cache, wird gar kein Dienst gestartet.

## Avatar (optional)

Talking Head aus `vorlesung_digilector/narration.wav` und einem Porträt lokal erzeugen (zum
Beispiel in ComfyUI), dann:

```bash
AVATAR=avatar.mp4 AVATAR_H=320 AVATAR_POS=br ./digilector.sh vorlesung.pptx
```

Nur der letzte Schritt wird neu kodiert. Ein kürzerer Avatar-Clip (z. B. nur die Einleitung)
verschwindet nach seinem Ende.

## Grenzen

- PowerPoint-Animationen werden nicht nachgespielt; jede Folie erscheint im Endzustand.
- LibreOffice rendert nah an PowerPoint, aber nicht identisch – Carlito/Caladea retten
  Calibri/Cambria-Layouts, `--pdf` liefert das exakte Aussehen.
- `TTS_EXPAND` schreibt gängige deutsche Abkürzungen („z. B.“) vor der Synthese aus; mit `0` abschalten.

## Fehlersuche

| Meldung | Ursache |
|---|---|
| `TTS server exited … out of memory` | ein anderer GPU-Dienst (z. B. vLLM) belegt den VRAM |
| `… URL … is not local` | Adresse zeigt ins Internet; lokalen Dienst verwenden |
| `LibreOffice produced no PDF` | eine andere soffice-Instanz läuft |
| falsche Markierungen | `mapping.tsv` und Debug-Bilder prüfen, Marker setzen, `LLM_VISION=1` probieren |

Server-Logs liegen im Arbeitsordner (`tts_server.log`, `llm_server.log`).

## Lizenz

MIT, siehe [LICENSE](LICENSE). Modelle und Werkzeuge, die mit digilector genutzt werden, haben
eigene Lizenzen (Drama 3: Fish Audio Community License). Bitte lies
[Zweck und verantwortungsvolle Nutzung](#zweck-und-verantwortungsvolle-nutzung), bevor du eine
Stimme klonst oder ein Video weitergibst.

## Danksagung

[python-pptx](https://github.com/scanny/python-pptx), [LibreOffice](https://www.libreoffice.org),
[Poppler](https://poppler.freedesktop.org), [FFmpeg](https://ffmpeg.org),
[fish-speech](https://github.com/fishaudio/fish-speech). Die Idee eines Cursors, der dem Vortrag
folgt, stammt aus [Paper2Video](https://github.com/showlab/Paper2Video).
