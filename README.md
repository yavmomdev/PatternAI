<p align="center"><img src="assets/logo.png" alt="PatternAI" width="520"></p>

# PatternAI – blurred card matcher

A small computer-vision helper for the Roblox card quiz. The game shows a **blurred card** and **four name options**.
The tool answers from the card alone in a few milliseconds, then reads the four buttons to tell you *which one to click*.

```
screen capture (only the card + buttons area)
  ├─ blurred card → thumbnail → correlation with every reference card blurred the same way
  │        → instant answer ("looks like X")                     ~2 ms, no neural network
  └─ 4 buttons → OCR (RapidOCR, parallel, cached on disk) → card names
           → best of the 4 options + which button to click
```

Why pixels and not CLIP/DINOv2: the game's blur keeps only the colour layout, and comparing blurred
thumbnails is both faster and more accurate than embeddings here (simulated on the full library: 99.8% top-1 over
all 614 card names, 100% on 4 options, robust to blur-strength and position errors).

## Setup (Windows)

Double-click `setup.bat` once (creates `.cm-venv`, installs packages, downloads every card and skin from the
wiki's Card Index / Skin Index pages). At the end, setup asks whether you want **PatternAI** shortcuts (with the logo) on your Desktop and Start menu (plus a **PatternAI Setup** one in the Start menu); answer N to skip, and add them later by running `make_shortcuts.ps1`. Start PatternAI while the quiz is open in Roblox (or double-click `PatternAI.exe` / `PLAY.bat`).

The match index is built automatically on first start (~20 s) and whenever `data/references` changes.

## Commands

```powershell
.cm-venv\Scripts\python -m cardmatcher live                 # overlay (what PLAY.bat runs)
.cm-venv\Scripts\python -m cardmatcher live --console       # print instead of overlay
.cm-venv\Scripts\python -m cardmatcher match docs/sample_quiz.png --client 0,30,1920,990   # offline test
.cm-venv\Scripts\python -m cardmatcher scrape --index       # (re)download cards + skins
.cm-venv\Scripts\python -m cardmatcher add "Red Pilot" file.png   # add one reference image
.cm-venv\Scripts\python -m cardmatcher debug-crops docs/sample_quiz.png --client 0,30,1920,990
.cm-venv\Scripts\python -m cardmatcher calibrate            # draw the regions with the mouse if your layout differs
```

## Learning while you play

The reveal screen shows the correct (green) button and the sharp card. The matcher records whether its answer was
right (`[learn] ... RIGHT/WRONG` in `live.log`, running score in the overlay title) and, when it was wrong, unsure or the
card was missing from the library, saves the revealed card as `data/references/<Name>__seenN.png` and adds it to the
index immediately. Cards missing from the wiki lists therefore fix themselves after one round.

## Overlay

Blue name = instant answer from the card alone. Green name + `-> button N` = confirmed against the four options
(yellow = unsure). Drag it anywhere; the position is remembered. It is excluded from screen capture, so the OCR never
reads it, and it never takes keyboard focus. It only suggests; it never clicks or sends input to the game.

## Files

| File | Purpose |
|---|---|
| `cardmatcher/features.py` | blur + colour-thumbnail features, sharpness test (question vs revealed card) |
| `cardmatcher/library.py` | reference library and cached index (`data/index_px`) |
| `cardmatcher/matcher.py` | global look-alikes + ranking of the 4 options |
| `cardmatcher/ocr.py` | RapidOCR, one single-thread engine per button, disk cache `data/ocr_cache.json` |
| `cardmatcher/capture.py`, `regions.py` | window capture (only the needed area) and cropping |
| `cardmatcher/overlay.py` | draggable always-on-top overlay |
| `cardmatcher/scrape.py` | wiki downloader (MediaWiki API) |
| `cardmatcher/embedder.py` | optional CLIP/DINOv2 embedder, no longer used |

`data/rounds` keeps the last 150 rounds (card crop, suggestion, the revealed correct answer) for reviewing mistakes. `live.log` has timings.
