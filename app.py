"""Video Studio — browser app for making animated Shorts.

Run:  python app.py   (opens http://127.0.0.1:7860 in your browser)
"""
import copy
import hashlib
import datetime as dt
import html
import inspect
import json
import os
import re
import shutil
import threading
import time
import urllib.parse
import zipfile
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

# The app talks to itself on this computer: never through a proxy / VPN (Gradio checks http://127.0.0.1 at start-up and
# stopped with "When localhost is not accessible …" when a system proxy caught that request).
_local = ["localhost", "127.0.0.1", "0.0.0.0", "::1"]
for _k in ("NO_PROXY", "no_proxy"):
    _have = [h.strip() for h in os.environ.get(_k, "").split(",") if h.strip()]
    os.environ[_k] = ",".join(_have + [h for h in _local if h not in _have])

import engine  # noqa: E402,F401  (first: on Windows it loads bin/fribidi-0.dll before Pillow's fonts — Arabic shaping)
import gradio as gr  # noqa: E402
from PIL import Image, ImageChops  # noqa: E402

from engine.audio import INTRO_SOUNDS, MOODS, TICK_SOUNDS, sound_demo
from engine.core import COLOR_NAMES, THEME_NAMES, RenderStopped, check_stop, set_font, set_stop_check
from engine.icons import ICON_NAMES
from engine.mcq_styles import STYLE_NAMES
from engine.timers import TIMER_FX, TIMER_NAMES
from engine.render import render_clip, render_cover, render_still, render_video
from engine.templates import TEMPLATES
from engine.header_fx import NUMBER_STYLES
from engine.layouts import LAYOUT_NAMES
from engine.quiz_fx import FX_KEYS, FX_OPTIONS
from engine.templates.mcq import HEADER_STYLES, TITLE_STYLES, narration_report, parse_questions
from engine import quiz_cards
from engine.templates.vocab import GROUP_CHOICES, GROUPS, PACES, TYPE_CHOICES, add_item, clips_report, to_word_cards
from engine.templates.vocab import LIST_STYLES as VC_LIST_STYLES
from engine.templates.vocab import TITLE_STYLES as VC_TITLE_STYLES
from engine.templates.text import BAND_CHOICES as TX_BANDS, MARKER_CHOICES as TX_MARKERS, words_report
from engine.templates.text import LEVEL_CHOICES as TX_LEVELS, STYLE_CHOICES as TX_STYLES
from engine.templates.text import DEFAULT_LOGO as TX_LOGO, LOGO_SHAPES as TX_LOGO_SHAPES
from engine.templates.news import ACCENT_CHOICES as NW_ACCENTS, LOOK_CHOICES as NW_LOOKS, probe as nw_probe
from engine.templates.news import length_report as nw_length, PAUSE_CHOICES as NW_PAUSES, RECAP_CHOICES as NW_RECAPS
from engine.templates import words_video as wvid
from engine.templates import idiom_cards as icards
from engine.templates import torn_pad as tpad
from engine.templates.vocab import clip_key as vocab_clip_key
from engine import batch
from engine import countries
from engine import tl_batch
from engine import userdata
from engine import fonts as fontlib
from engine import elevenlabs as el
from engine import paragraphs as para
from engine import news_words as nw
from engine import translate as tr
from engine import text_batch
from engine import vocab_batch
from engine import word_import
from engine import word_posts
from engine import page_moves
from engine import post_video
from engine import post_voices as pvoice
from engine import save_to
from engine.list_designs import EX_STYLES, HIDE_STYLES, WAIT_STYLES, PALETTE_CHOICES, font_choices
from engine.word_list import BOARD_CHOICES, CHALK_COLOR_CHOICES, HIGHLIGHTS, MARKS
from engine.know_country import video as kc_video

ROOT = os.path.dirname(os.path.abspath(__file__))
APP_PROJ_DIR = os.path.join(ROOT, "projects")  # ships with the app: example projects + Excel templates
# Your own work lives outside the app folder (Documents/Video Studio), so a new download never deletes it.
DATA_DIR = userdata.data_dir(ROOT)
OUT_DIR = os.path.join(DATA_DIR, "outputs")
PROJ_DIR = os.path.join(DATA_DIR, "projects")
MEDIA_DIR = os.path.join(PROJ_DIR, "media")
for _d in (OUT_DIR, PROJ_DIR, MEDIA_DIR):
    os.makedirs(_d, exist_ok=True)

N_EVENTS = 5
COUNTRY_CHOICES = countries.choices()
SHARED_KEYS = [("settings", "theme"), ("settings", "language"), ("settings", "music"), ("settings", "music_gain"),
               ("settings", "music_file"), ("settings", "voice_file"), ("settings", "voice_offset"),
               ("settings", "voice_gain"), ("settings", "handle"), ("settings", "font_file"), ("settings", "fps"),
               ("ending", "intro"), ("ending", "question"), ("ending", "cta"),
               ("settings", "intro_sound"), ("settings", "tick_sound"), ("settings", "tick_gain")]
TL_KEYS = ["mode", "hook", "hide_first_in_hook", "doubt", "doubt_sub", "compare_title", "reveal", "unit",
           "maps", "guess", "guess_q", "intro", "map_style", "polish", "finish"]
EV_KEYS = ["enabled", "name", "year", "label", "color", "icon", "image", "country", "outline"]
QZ_KEYS = ["title", "subtitle", "clues", "clue_seconds", "answer_intro", "answer", "answer_sub", "answer_image", "accent"]
MQ_KEYS = ["title", "subtitle", "questions", "think_seconds", "reveal_seconds", "accent", "style", "timer",
           "colors", "narration", "narration_gain", "timer_fx", "title_style", "header_style", "fx", "number_style",
           "layout", "letters"]
VC_KEYS = ["group", "group_name", "title", "subtitle", "lesson", "lesson_n", "items", "accent", "background",
           "title_style", "hook", "pace", "guess_seconds", "timer", "timer_fx", "recap", "audio", "audio_gain",
           "list_style", "list_highlight", "chalk_board", "chalk_mark", "chalk_color", "list_palette", "list_fonts",
           "list_ex_style", "list_karaoke", "list_hide", "list_wait"]
TX_KEYS = ["title", "subtitle", "tag", "words", "reading_audio", "audio_gain", "lead", "band", "marker", "style",
           "level", "translation", "logo", "brand_name", "logo_shape", "logo_intro", "logo_end", "ending_on",
           "para_text", "para_store", "para_alias", "read_style",
           "text_size"]
NW_KEYS = ["video", "look", "accent", "headline", "tag", "label", "brand_name", "logo", "logo_shape", "trim_start",
           "trim_end", "video_gain", "ending_on", "words", "clips", "clip_index", "speed", "recap_style",
           "pause"]
WV_KEYS = ["title", "subtitle", "words", "design", "pace", "pick", "recap", "audio", "audio_gain", "voice_on", "arabic_font", "ar_style", "kind", "ex_reveal", "pop_fx", "touches", "bubble_style"]
IC_KEYS = ["title", "subtitle", "items", "look", "marker", "transition", "pace", "touches", "arabic_font", "audio",
           "audio_gain", "voice_on", "voice_id"]
TP_KEYS = ["title", "subtitle", "words", "sheet_color", "word_by", "sent_by", "voice_on", "voice1", "voice2", "audio",
           "audio_gain", "arabic_font", "brand_mark"]
KEYS = {"quiz": QZ_KEYS, "mcq": MQ_KEYS, "vocab": VC_KEYS, "text": TX_KEYS, "news": NW_KEYS, "wordsvideo": WV_KEYS,
        "idiomcards": IC_KEYS, "tornpad": TP_KEYS}
MEDIA_FIELDS = {"music_file", "voice_file", "font_file", "image", "answer_image", "outline", "reading_audio", "logo",
                "video"}
MEDIA_LISTS = {"narration", "audio"}  # fields holding several files
DEFAULTS = {"colors": "style", "narration_gain": 1.0, "timer_fx": [], "unit": "", "maps": False, "guess": False,
            "guess_q": "", "intro": "hook", "map_style": "auto", "polish": False, "finish": False,
            "intro_sound": "Bass hit", "tick_sound": "Classic", "tick_gain": 1.0, "title_style": "Fancy", "header_style": "Fancy", "fx": [], "number_style": "plain", "layout": "Standard", "letters": True,
            "group_name": "", "lesson": "", "lesson_n": 1, "accent": "group", "background": "group", "hook": False,
            "pace": "normal", "guess_seconds": 5, "timer": "Bar", "recap": True, "audio_gain": 1.0,
            "list_style": "Bright", "list_highlight": "cream", "chalk_board": "green", "chalk_mark": "circle",
            "chalk_color": "pink", "list_palette": "navy_juice", "list_fonts": 1, "list_ex_style": "flip", "list_karaoke": False, "list_hide": "none", "list_wait": "dots",
            "tag": "", "lead": 1.0, "band": "teal",
            "marker": "yellow",
            "style": "textbook", "level": "", "translation": "", "logo": TX_LOGO, "brand_name": "LOGOLEPT",
            "logo_shape": "circle", "logo_intro": False, "logo_end": True, "ending_on": True,
            "para_text": "", "para_store": "{}", "para_alias": "",
            "read_style": "clear", "text_size": "normal", "clips": "[]", "clip_index": 0, "speed": 1.0, "recap_style": "flashcards", "pause": "off",
            "design": "paper", "pick": "roulette", "voice_on": True, "arabic_font": "", "ar_style": "brush", "kind": "auto", "ex_reveal": "redbold", "pop_fx": "confetti",
            "touches": ["corner", "deck", "tint", "grain", "focus", "brand", "stress", "number", "drift"],
            "bubble_style": "pill", "sheet_color": "sage", "word_by": "12", "sent_by": "12", "voice1": "",
            "voice2": "", "brand_mark": "handle"}  # for projects saved before these options existed

NARRATION_HELP = """**Read the questions aloud with your own recordings.** Name each clip after what it reads:
`q1` = question 1 · `q1a` `q1b` `q1c` `q1d` = its options (or `q1_1` … `q1_4`) · `q1e` = its explanation.
Any audio type works (mp3, wav, m4a…). Each question waits for its clips: options appear as they are read and
the countdown starts after the last one. The music gets quieter while a clip plays."""

HELP = """
### How to use
1. Pick a tab (**Timeline Collision**, **Clue Quiz**, **Multiple Choice**, **English Words**, **English Texts** or **English in News**), or press **Load example** to start from a finished video.
2. Fill in the fields. They are grouped in small tabs on the left (content, 🎨 Style & sound, 🔚 Ending), so everything fits on one screen.
   The preview on the right **updates by itself** as you type. Move the time slider to check any moment.
3. Press **Render video**. The MP4 appears on the right (🎞️ Video tab) and is also saved in **Documents\\Video Studio\\outputs**.
4. **Save project** keeps everything (including your images and audio) as a `.json` file in
   **Documents\\Video Studio\\projects** that you can reopen later.
5. Your work is kept **outside the app folder** (the exact folder is shown at the top of the page), so you can replace the
   app with a new download without losing anything. Saved work found in the app's own `projects` / `outputs` folders
   (from older versions) is moved there when the app starts.

### Text tricks
- Multi-line fields: **one line per row**.
- Color a line by starting it with a tag: `[gold] text`, `[blue] text`, or any hex color like `[#ff7755] text`.
  Colors: """ + ", ".join(COLOR_NAMES) + """.

### Multiple Choice format
```
What is the largest planet?
Saturn
Jupiter *
Neptune
> It could hold more than 1,300 Earths
```
One question per block, 3 or 4 options, a `*` after the correct one, optional `>` explanation, and an empty line between questions.

**Design styles:** Classic (uses your Theme), Neon, Glass, Game Show, Paper (light), Sunset, Minimal, Luxury (black & gold), Clean Light (light), Tech HUD, Aurora, Blueprint.
**Themes:** Night Sky, Desert Night, Emerald, Deep Purple, Charcoal, Royal Blue, Ocean, Midnight Gold, Crimson, Slate, Aurora, Rose Wine, Cyber Night.
**Colours:** pick *Theme colours* (Design & timing) so any style follows your Theme; Classic always does.
**Excel batch:** in the 📊 Excel batch tab upload a sheet (get the template there), choose how many questions per video, and render all the videos at once (30 questions at 5 per video = 6 videos).
**Narration:** in the 🎙️ Narration tab upload clips named `q1` (question 1), `q1a`…`q1d` (its options) and `q1e` (its explanation). Each question waits for its clips.
**Timers:** Ring, Pie, Bar, Hourglass, Digital (00:05), Segments (battery blocks), Fuse (burning fuse and bomb, with a sizzle sound), Neon Ring, Dots, Flip Clock, Stopwatch, Liquid, Big Number.
**Timer effects** (Design & timing): Pulse on every tick, Glow, Ripple wave, Shake and Red flash in the last 3 seconds — any mix, with every timer.

### Timeline tips
- **Calendar years**: type BC years as negative numbers (2560 BC → `-2560`).
- **Years ago** mode is for deep time (dinosaurs, sharks, Earth): type `150000000` for 150 million years ago, `0` for today.
- **Number line** mode uses the same flying line for anything measurable: heights, distances, depths, temperatures, prices, speeds.
  Type plain numbers (negatives allowed, e.g. `-89.2`) and set the **Unit** (`km`, `متر`, `°C`). Put `{n}` where the number goes for units written before it: `${n}` → `$5`.
- **Countries:** pick a *Country* on an event: its name, flag (card icon) and map fill in automatically. Icon `map` shows the
  country's shape instead of the flag. Type the official area as the value (unit `كم²`).
- **🗺️ True-size map scene** (number line, values = areas): the countries are drawn at their real relative size and slide
  on top of each other, with a "× 2.1" badge. It replaces the comparison bars. Far overseas parts (e.g. French Guiana)
  are left out. Borders come from Natural Earth; upload your own *outline* (GeoJSON) to draw a country differently.
- **Map scene style:** *Overlay* (the smaller slides on top), *Tile fill* (copies of the smallest fill the largest
  while the badge counts up, for 2× to 400×), *Side by side* (on platforms, best for near-equal sizes).
  **Auto** picks: tile fill from 20× apart, side by side within 1.5×, overlay otherwise.
- **🌍 Globe intro** (about 8 s): a real-Earth globe (NASA Blue Marble) drifts in and settles on the countries, their
  borders draw on, callout tags name them one by one, then the Earth dims and each country flies into its card.
  The video gets about 5 s longer.
- **✨ Motion polish:** slow camera drift and push-ins on key moments. **🎬 Cinematic finish:** soft glow, vignette, film grain, light leaks on the hits.
  Both make rendering about 2× slower; switch them off for a quick test render.
- **⚔️ VS battle intro:** the two flags crash together with "VS" before the hook (first and last event).
- **📊 Excel batch** (Timeline tab): one row = one video. Download the template (10 ready country comparisons), edit it,
  upload it and press 🎬 Render all. Countries can be written in Arabic or English; empty hook / reveal cells are
  written automatically; card colours follow each country's flag.
- **🤔 Guess moment:** before the answer, 3 choices (× ratio) and a 3-second timer, so viewers comment their guess.
- 2 to 5 events; they are sorted by value automatically. The shortest gap gets the glowing highlight.
- Leave *Card subtitle* empty to show the year (or value with its unit) automatically.

### English Words tips
- Pick a **group** (General words, Political words, Proverbs, Idioms, Common mistakes or your own): it sets the badge,
  colour and background theme. Political words show the example as a **BREAKING NEWS** headline.
- Items are blocks of `key: value` lines (see the help above the Items box). Types: word card, guess the meaning,
  reverse guess, common mistake, proverb (with the Arabic equivalent) and idiom. Mix them freely.
- `ipa:` shows the pronunciation next to a 🔊 icon; upload clips `w1`, `w1e` in 🎙️ Audio to play your own voice.
- The word is highlighted in the example automatically; `*stars*` choose other words.
- Every render also saves a **cover picture** next to the video. 5 items ≈ 60 s at Normal pace; the preview warns
  above 60 s (Facebook Reels).
- **🖼️ Image posts → 🎬 Videos with my voice:** the pictures as videos, read by your voice. **Movement** = what
  happens to the text being read (pulse, grow, spotlight, a marker or a colour that follows the voice, written in, or
  nothing). **From page to page** = slide, page turn … A page stays for its whole voice + the seconds you choose
  (1.5). Every word of the sheet is in one table: pick a voice, *Make voices*, then listen and approve (**Space**
  listen · **Enter** approve and hear the next · **R** new take · **← →** earlier takes). ▶ plays a word exactly as
  the video does; **Pause word → meaning** sets the silence between them, in both. ✏️ lets the voice read the word, its
  English meaning or its Arabic in other words: only what you change is made (and charged) again. Any word can have
  another voice or use your own MP3: drop files on a word, or many at once (named after the word, or
  numbered). An approved voice is kept, whatever you change later. This page has its own ElevenLabs settings, music
  and volumes. **Read the audio** = once, every word twice or 3 times, or the whole page twice. **📂 Choose folder**
  puts the finished videos straight into a folder of yours — nothing to unzip (a video already there is never written
  over).
- **🖼️ Image posts → My project:** write a name and press **💾 Save project**; later pick it and press **📂 Open
  project**: the sheet, every setting of Pictures and Videos and the voices you picked come back (your ElevenLabs key
  stays on this computer, never in a project).
- **📊 Excel batch:** one item per row, one video per group (or in sheet order), lesson numbers count up.
- **Word list page** (`type: list`): up to 6 words with their Arabic meanings on one page, read one after another
  with clips `w1_1`, `w1_2` … — the word being read lights up. Six designs in 📃 Word list: **Editorial**
  (magazine page, 6 highlight colours), **Chalkboard** (hand-written chalk; board, mark and chalk colour), **Bright**
  (the default: the list fills the screen with big cards), **Glass** (frosted app cards), **Pop** (bold pop-art) and
  **Spotlight** (big lyrics-style words). Every design takes a two- or three-colour set (Navy + juice is the default)
  or its own colours, a font set, and the sample-sentence style + 🎤 karaoke.
  In Excel: Type = list, one word per row with its Audio; "Words per list page" sets how many go on one page.
  **Sample sentences** (every design): an `example:` line under a word (or a *Sample sentence* column in 📥 Words from
  Excel) — after the word is read the sentence is shown (6 styles: flip, expand, bottom sheet, speech bubble, focus
  zoom, drawer), justified, the word highlighted (found in any form: battle → battles, or marked with `*stars*`), read
  with clip `w1_1e` (or ElevenLabs); 🎤 karaoke lights its words in turn.

### English Texts tips
- **✍️ Paragraphs** (the easiest way): paste paragraphs (an empty line between them, optional `# Title` line), click
  words to highlight them (click the next word to make a phrase, click again to remove; ✨ Suggest marks the less
  common words), ⬇️ download the words sheet, write the Arabic, ⬆️ upload it, then 🎬 Render all. ElevenLabs reads every
  paragraph (your API key and voice are saved on this computer only); each voice is made once and reused, so changing
  highlights, meanings or the design costs no credits. 🗣️ Say it differently: `COP29 = cop twenty-nine`.
- 🔊 Listen to each paragraph's voice before rendering; 🔄 Regenerate voice makes a new take of that paragraph only
  (only its characters are charged), ↩️ Previous take switches back for free.
- Every tab of the workbook is one paragraph = one video. One spoken word per row: **B** word, **C** start, **D** end
  (the word timings from ElevenLabs), **E** highlighted words, **F** Arabic translation, and a **title** column.
- Upload the recordings (ElevenLabs names are fine: each goes to the tab whose reading length it matches; a file
  named like a tab, e.g. `paragraph1.mp3`, always goes to that tab), then 🎬 Render all — or 📥 load one tab to check it.
- A phrase: write the same text (e.g. `chase away`) in E on each of its rows; it flies as one piece.
- Four designs (⏱️ Design): Textbook page, Night studio, Exam passage (line numbers, red pen, LEARNED stamp), Notebook
  (handwriting, sticky notes). Lines are justified like a book (long words are hyphenated when it helps).
- Optional per tab: `level` (A1–C2 badge) and `paragraph translation` (Arabic translation shown after the reading).
- 🏷️ Your logo (⏱️ Design) sits at the top of every page with your name beside it; switch on the logo opening and the
  logo on the ending card if you want them. "Logolept red" is the page colour that matches the logo.
- The text is sized to fill the Shorts safe area; long paragraphs turn into pages (the voice waits for the page
  turn) and end with a Word Bank recap. Each render also saves a cover picture.

### English in News tips
- **📰 English in News**: upload one or many short news clips — ElevenLabs writes each transcript with the time of
  every word (your API key needs the *Speech to Text* permission; each clip is transcribed once and kept, so adding it
  again costs nothing). Pick a clip in 🎞️ Clip to edit, click words in its transcript to make them key words (drag
  across words to make a phrase, click again to remove; ✨ Suggest marks the less common words), type their Arabic in
  the meanings table and give it a headline. 🎬 Render video makes the clip in the editor; 🎬 Render all clips makes
  every clip (one MP4 each + a .zip). Save project keeps all the clips.
- The video: big subtitles that follow the speech word by word, each key word marked when it is said, a card with the
  word and its Arabic meaning, and a recap card of all the key words at the end (🔚 Ending: its title, call to action).
- **🤖 Automatic Arabic meanings (Claude)**: add your Anthropic API key (console.anthropic.com, saved on this computer
  only). When you pause marking key words for a few seconds, Claude writes the Arabic of all the new ones in one
  request — each word **as it is used in its sentence**, short and dictionary-style. Only empty meanings are filled
  (what you type is never replaced); 🪄 fills every clip at once, and 🎬 Render all clips fills what is missing first.
  Model: Opus 5.5 (best, ≈ 1 cent per clip), Sonnet 5.5 (half the price) or Haiku 5.5 (cheapest). The exact cost of
  every request and the total so far are shown; each word is asked once (re-rendering costs nothing).
  **Don't like a meaning?** Click its row in the table, add a hint if you like (*as a verb*, *political meaning*),
  press 🔄 Suggest other meanings and click one of the 3 options — or type your own.
- **⬇️ Key words → Excel (all clips)**: one row per key word of every clip, with its sentence for context. Fill the
  yellow columns (Arabic meaning, and Repeat if you like) in Excel, save, **⬆️ Upload the filled sheet**: the meanings
  go back onto their words in every clip.
- **🐢 Speed of this clip** (0.5–1): plays the clip slower — the voice keeps its pitch and tone (studio-quality
  stretching) — and the line under the buttons shows the length it gives (with the repeats), e.g. *clip 8.0 s →
  10.7 s at 0.75× + 2.7 s of repeats*.
- **⏸️ Pause after each sentence** (Off / Short / Long): the picture holds in silence after every sentence (a shorter
  pause after a comma), so learners can take it in without the voice being stretched. 0.9 speed + Short sounds the
  most natural.
- **🔁 Repeat** (meanings table / Excel, 0–10): right after that key word the video plays it again at once,
  with no pause (**REPEAT 1/2** badge) — as many extra times as you set — then carries on.
- **Recap design** (⏱️ Design): **🃏 Flashcards** — one card per key word, dealt from a deck: each flips in, lands
  and settles, a shine sweeps them, a ring counts the words and bursts into a ✓ — with **new colours for every video**
  (12 matched colour sets, picked from the clip, always readable; a video keeps its colours when re-rendered); or
  **📋 Table** (one card with every word). The Flashcards recap lasts longer with more words (≈ 4.6–8 s).
- Eight looks (⏱️ Design): **Pop** (1–3 huge words at a time, yellow stickers), Breaking (dark), Studio (light),
  TV broadcast (lower thirds + ticker), Newspaper, **Notification** (frosted glass; each key word drops in from the
  top like a phone notification), **Podcast clip** (a waveform that moves with the speech, lime karaoke subtitles)
  and **Social post** (the clip inside a post with your logo; key words come in as pinned replies, the heart fills);
  five accent colours, shared by all the clips (Podcast is always lime, Social post always blue). Trim a clip with
  *Start / End the clip at*. The 🔚 Ending *Question* line (optional) becomes the recap card's subtitle.
- **Landscape (16:9) clips work best**: the video keeps its own frame and nothing covers it. A vertical clip fills the
  screen and the subtitles and cards go over its lower half. Keep it 15–60 s, one clear speaker, no subtitles burned
  into the picture, 4–6 key words. A misheard word can be fixed in ✏️ Words (advanced).
- News footage is usually copyrighted: use clips you have the right to use.

### Sound
- Built-in music moods are generated, so there are no copyright issues. You can also upload your own music file.
- Upload a **voiceover** (mp3/wav/m4a): the music automatically lowers while you speak, and the video gets longer if your voice is longer.

### Previewing before you render
- The preview picture **updates automatically** whenever you change anything, and the **Preview time** slider always spans the
  whole video. Untick **Live update** if your computer is slow, then use **🔄 Refresh**.
- If a field is half-typed (for example a question without options), the last good picture stays and a ⚠️ note explains what is missing.
- **▶️ Quick motion** makes a small 6-second clip, with sound, starting at the slider time. It's ready in a few seconds, so you can check the animation and timer before the full render.
- **🎬 Render video** makes the final full-quality MP4.

### Shorts safe zone
Tick **Safe zone** under the preview: red areas are covered by YouTube/TikTok buttons and captions, so keep important text out of them.
"""


# ------------------------------------------------------------------ project <-> UI values
def project_to_values(p, tpl):
    vals = []
    for sec, k in SHARED_KEYS:
        vals.append(p.get(sec, {}).get(k, DEFAULTS.get(k)))
    if tpl == "timeline":
        d = p.get("timeline", {})
        vals += [d.get(k, DEFAULTS.get(k)) for k in TL_KEYS]
        evs = d.get("events", [])
        for i in range(N_EVENTS):
            ev = evs[i] if i < len(evs) else {}
            for k in EV_KEYS:
                v = ev.get(k)
                if k == "enabled":
                    v = bool(ev) and ev.get("enabled", True)
                if k in MEDIA_FIELDS:
                    v = v if v and os.path.isfile(v) else None
                vals.append(v if v is not None else ("" if k in ("name", "label", "country") else None))
    else:
        d = p.get(tpl, {})
        for k in KEYS[tpl]:
            v = d.get(k, DEFAULTS.get(k))
            if k in MEDIA_FIELDS:
                if k == "logo" and v and not os.path.isfile(v) and os.path.basename(v) == os.path.basename(TX_LOGO):
                    v = TX_LOGO  # the logo that ships with the app (the app folder may have moved)
                v = v if v and os.path.isfile(v) else None
            elif k in MEDIA_LISTS:
                v = [f for f in (v or []) if f and os.path.isfile(f)] or None
            vals.append(v)
    for i, (sec, k) in enumerate(SHARED_KEYS):
        if k in MEDIA_FIELDS and not (vals[i] and os.path.isfile(vals[i])):
            vals[i] = None
    return vals


def values_to_project(tpl, vals):
    vals = list(vals)
    p = {"template": tpl, "settings": {}, "ending": {}}
    for (sec, k), v in zip(SHARED_KEYS, vals[:len(SHARED_KEYS)]):
        p[sec][k] = v
    rest = vals[len(SHARED_KEYS):]
    if tpl == "timeline":
        d = dict(zip(TL_KEYS, rest[:len(TL_KEYS)]))
        ev_vals = rest[len(TL_KEYS):]
        d["events"] = []
        for i in range(N_EVENTS):
            ev = dict(zip(EV_KEYS, ev_vals[i * len(EV_KEYS):(i + 1) * len(EV_KEYS)]))
            if ev.get("enabled") and (str(ev.get("name") or "").strip() or ev.get("country")):
                d["events"].append(ev)
        p["timeline"] = d
    else:
        p[tpl] = dict(zip(KEYS[tpl], rest[:len(KEYS[tpl])]))
    s = p["settings"]
    s["fps"] = int(s.get("fps") or 30)
    return p


def _keep_media(path):
    if not path or not os.path.isfile(path):
        return ""
    if os.path.dirname(os.path.abspath(path)) == MEDIA_DIR:
        return path
    dst = os.path.join(MEDIA_DIR, os.path.basename(path))
    base, ext = os.path.splitext(dst)
    n = 1
    while os.path.exists(dst):
        dst = f"{base}_{n}{ext}"
        n += 1
    shutil.copy2(path, dst)
    return dst


def _keep_media_list(paths, folder):
    """Copy a group of files into one sub-folder of projects/media, keeping their names (they carry meaning)."""
    out = []
    for path in paths or []:
        if not path or not os.path.isfile(path):
            continue
        if os.path.abspath(path).startswith(MEDIA_DIR + os.sep):
            out.append(path)
            continue
        os.makedirs(folder, exist_ok=True)
        dst = os.path.join(folder, os.path.basename(path))
        shutil.copy2(path, dst)
        out.append(dst)
    return out


def _msg(e):
    """Plain text of an exception (gr.Error keeps its text in .message)."""
    return str(getattr(e, "message", None) or e)


def _where(path):
    """Full path for messages (your work is outside the app folder)."""
    return os.path.abspath(path)


def _stamp():
    return dt.datetime.now().strftime("%Y%m%d_%H%M%S")


# ------------------------------------------------------------------ one video job at a time per browser tab
_jobs = {}
_jobs_lock = threading.Lock()
JOB_TIMEOUT = 3 * 3600  # a job that never reported back stops blocking after this many seconds


def _job_key(request):
    return getattr(request, "session_hash", None) or "local"


def _claim(request):
    now = time.time()
    with _jobs_lock:
        key = _job_key(request)
        if key in _jobs and now - _jobs[key] < JOB_TIMEOUT:
            return False
        _jobs[key] = now
        _stop_asked.discard(key)  # a new job starts with no stop pending
    _bind(request)
    return True


def _release(request):
    with _jobs_lock:
        key = _job_key(request)
        _jobs.pop(key, None)
        _stop_asked.discard(key)


# ⏹ Stop: the button marks the browser session; the render running for that session (in whichever worker thread
# it runs: _bind tells the thread whose job it is) sees it at its next frame (engine.core.check_stop) and ends.
_stop_asked = set()
_thread_job = threading.local()


def _bind(request):
    _thread_job.key = _job_key(request)


def _stop_wanted():
    key = getattr(_thread_job, "key", None)
    with _jobs_lock:
        return key is not None and key in _stop_asked


set_stop_check(_stop_wanted)


def stop_job(request: gr.Request):
    """⏹ Stop pressed: the running clip / video / batch of this browser tab stops at its next frame."""
    key = _job_key(request)
    with _jobs_lock:
        if key not in _jobs:
            return "Nothing is rendering right now."
        _stop_asked.add(key)
    return "⏹ Stopping…"


def _zip_videos(paths, out_dir):
    """Pack the finished videos into one .zip next to them (stored, not re-compressed: MP4 is already compressed)."""
    path = os.path.join(out_dir, os.path.basename(os.path.normpath(out_dir)) + ".zip")
    tmp = path + ".part"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED, allowZip64=True) as z:
        for p in paths:
            z.write(p, os.path.basename(p))
            cover = os.path.splitext(p)[0] + " cover.png"
            if os.path.isfile(cover):
                z.write(cover, os.path.basename(cover))
    os.replace(tmp, path)
    return path


def _zip_update(paths, out_dir):
    try:
        zp = _zip_videos(paths, out_dir)
    except Exception as e:  # the videos themselves are fine; only the zip failed
        gr.Warning(f"Could not make the .zip: {_msg(e)}")
        return gr.update(value=None, visible=False)
    n = len(paths)
    return gr.update(value=zp, visible=True, label=f"📦 Download all {n} video{'s' if n != 1 else ''} (.zip)")


def _stream_batch(request, plan, progress):
    """Render a batch one video at a time and yield after each one, so every finished video shows up in the
    "Rendered videos" list (and the player) right away instead of only when the whole batch is done.

    plan() -> (out_dir, total, jobs) where jobs yields (file name without extension, project).
    Yields (player, message, files, zip, busy, tabs, clip, render, go) for the outputs of the batch button;
    the zip of all finished videos is offered at the end (also after an error, with the ones that finished)."""
    done, out_dir = [], None
    _bind(request)
    keep = (gr.update(),) * 5  # still working: leave busy / tabs / buttons as start() set them
    unlock = (False, gr.update(selected="vid"), gr.update(interactive=True), gr.update(interactive=True),
              gr.update(interactive=True))
    try:
        out_dir, total, jobs = plan()
        where = _where(out_dir)
        for k, (name, project) in enumerate(jobs, 1):
            check_stop()  # ⏹ Stop pressed between two videos
            with open(os.path.join(out_dir, name + ".json"), "w", encoding="utf-8") as f:
                json.dump(project, f, ensure_ascii=False, indent=2)
            out = os.path.join(out_dir, name + ".mp4")
            progress((k - 1) / total, desc=f"Video {k} of {total}: preparing…")

            def cb(x, k=k):
                try:
                    progress((k - 1 + x) / total, desc=f"Video {k} of {total}: rendering frames…")
                except Exception:
                    pass
            render_video(project, out, cb)
            _save_cover(project, out)
            done.append(out)
            if k < total:
                yield (out, f"✅ {k} of {total} finished — download them below while video {k + 1} renders… "
                            f"(saved in `{where}`)", gr.update(value=list(done), visible=True), gr.update(), *keep)
        msg = (f"✅ {total} video{'s' if total != 1 else ''} saved in `{where}`"
               + (" — the player shows the last one" if total > 1 else ""))
        yield (done[-1], msg, gr.update(value=list(done), visible=True), _zip_update(done, out_dir), *unlock)
    except Exception as e:
        stopped = isinstance(e, RenderStopped) or _stop_wanted()
        if stopped:
            msg = "⏹ Stopped" + (f" — {len(done)} video{'s' if len(done) != 1 else ''} finished before that, "
                                 f"in `{_where(out_dir)}`" if done else " — no video was finished.")
        else:
            gr.Warning(_msg(e))
            msg = f"⚠️ {_msg(e)}" + (f" ({len(done)} finished before the error)" if done else "")
        yield (done[-1] if done else gr.update(), msg,
               gr.update(value=list(done) or None, visible=bool(done)),
               _zip_update(done, out_dir) if done else gr.update(value=None, visible=False), *unlock)
    finally:
        _release(request)


def _save_cover(project, video_path):
    """Templates with a cover frame (English Words) also get '<video name> cover.png' next to the MP4,
    ready to upload as the Shorts / Reels thumbnail. A failed cover never fails the video."""
    try:
        return render_cover(project, os.path.splitext(video_path)[0] + " cover.png")
    except Exception:
        return None


def _batch_titles(d, grp, rows, k, total):
    """Title + subtitle of video k of a 🎬 Render all from a sheet. A title typed in the editor is used for every
    video; an empty one — or one the sheet put there (📥 Put it in the editor copies the first video's) — gives
    each video its own sheet Title / Subtitle. {n} = the video number, {total} = how many."""
    sheet_t = {str(r.get("title") or "") for r in rows} - {""}
    sheet_s = {str(r.get("sub") or "") for r in rows} - {""}
    typed_t = str(d.get("title") or "")
    typed_s = str(d.get("subtitle") or "")
    # typed by hand: the same for all videos; empty or from the sheet: this video's own sheet title / subtitle
    title = typed_t if typed_t and typed_t not in sheet_t else str(grp[0].get("title") or typed_t)
    sub = typed_s if typed_s and typed_s not in sheet_s else str(grp[0].get("sub") or "")
    fill = lambda x: x.replace("{n}", str(k)).replace("{total}", str(total))  # noqa: E731
    return fill(title), fill(sub)


def _progress_on(dep, comp):
    """Show the batch progress bar only on `comp` (not over the list of finished videos) when Gradio allows it."""
    try:
        ok = "show_progress_on" in inspect.signature(dep.success).parameters
    except (TypeError, ValueError):
        ok = False
    return {"show_progress_on": [comp]} if ok else {}


# ------------------------------------------------------------------ actions
def _wv_voices(project, progress=None):
    """🎬 Words video with 🎙️ ticked: make the voice clips (word w<k> + sentence w<k>e) that the uploaded / earlier
    clips do not cover, with the user's ElevenLabs voice (cached: a clip costs credits only once), and add them."""
    d = project.get("wordsvideo", {})
    if not d.get("voice_on"):
        return
    from engine.templates.vocab import clip_key
    words = wvid.parse_words(d.get("words"))
    have = {clip_key(c) for c in d.get("audio") or []} - {None}
    if not words or all((i + 1, "w") in have and (not w["ex"] or (i + 1, "e") in have) for i, w in enumerate(words)):
        return
    ok, why = word_import.voice_ready(DATA_DIR)
    if not ok:
        raise ValueError("🎙️ The voices are ticked but cannot be made: " + why + " — or untick 🎙️ to render "
                         "without voices.")
    made = word_import.word_voices(words, DATA_DIR, os.path.join(MEDIA_DIR, f"words_video_voice_{_stamp()}"), progress)
    # your own clips stay; the new ones fill only what is missing
    d["audio"] = [c for c in d.get("audio") or [] if clip_key(c)] + [m for m in made if clip_key(m) not in have]


def _ic_voices(project, progress=None):
    """🃏 Idiom cards with 🎙️ ticked: make the missing voice clips w<k> (the English of card k) and w<k>e (its English
    meaning) with the user's ElevenLabs voice (cached: a clip costs credits only once); uploaded / earlier clips stay."""
    d = project.get("idiomcards", {})
    if not d.get("voice_on"):
        return
    from engine.templates.vocab import clip_key
    items = icards.parse_items(d.get("items"))
    have = {clip_key(c) for c in d.get("audio") or []} - {None}
    if not _ic_missing(items, have):
        return
    ok, why = word_import.voice_ready(DATA_DIR)
    if not ok:
        raise ValueError("🎙️ The voices are ticked but cannot be made: " + why + " — or untick 🎙️ to render "
                         "without voices.")
    made = word_import.phrase_voices(items, DATA_DIR,
                                   os.path.join(MEDIA_DIR, f"idiom_cards_voice_{_stamp()}"), progress,
                                   d.get("voice_id") or None)
    d["audio"] = [c for c in d.get("audio") or [] if clip_key(c)] + [m for m in made if clip_key(m) not in have]


def _ic_missing(items, have):
    """How many voice clips the cards still lack: w<k> for every card, w<k>e for a card with an English meaning."""
    return sum((i + 1, "w") not in have for i in range(len(items))) + \
        sum((i + 1, "e") not in have for i, it in enumerate(items) if it.get("df"))


def _tp_voices(project, progress=None):
    """📄 Torn pad with 🎙️ ticked: make the missing clips — the word and the sentence of every sheet in Voice 1
    (w<k>, w<k>e) and Voice 2 (w<k>_v2, w<k>e_v2), as 'Word read by' / 'Sentence read by' ask — each in its own
    ElevenLabs voice (cached: a clip costs credits only once); uploaded / earlier clips stay."""
    d = project.get("tornpad", {})
    if not d.get("voice_on"):
        return
    items = tpad.parse_words(d.get("words"))
    have = _tp_clip_map(d.get("audio"))
    miss = [j for j in word_import.pad_jobs(items, d.get("word_by"), d.get("sent_by")) if j[0] not in have]
    if not items or not miss:
        return
    ok, why = word_import.voice_ready(DATA_DIR)
    if not ok:
        raise ValueError("🎙️ The voices are ticked but cannot be made: " + why + " — or untick 🎙️ to render "
                         "without voices.")
    made = word_import.pad_voices(items, DATA_DIR, os.path.join(MEDIA_DIR, f"torn_pad_voice_{_stamp()}"),
                                  _tp_ids(d.get("voice1"), d.get("voice2")), d.get("word_by"), d.get("sent_by"),
                                  set(have), progress)
    d["audio"] = list(have.values()) + made


def _tp_clip_map(clips):
    """{'w3' / 'w3e' / 'w3_v2' / 'w3e_v2': path} of the 📄 Torn pad clips in a list (the last one of a name wins)."""
    out = {}
    for c in clips or []:
        key = tpad.clip_key(c) if c and os.path.isfile(str(c)) else None
        if key:
            out[tpad.clip_name(*key)] = c
    return out


def _tp_ids(v1, v2):
    """{1: Voice 1's id, 2: Voice 2's id} (empty = the saved voice)."""
    return {1: str(v1 or "").strip(), 2: str(v2 or "").strip()}


_VOICES = {"wordsvideo": _wv_voices, "idiomcards": _ic_voices, "tornpad": _tp_voices}


def make_actions(tpl):
    def preview(t, safe, *vals):
        try:
            img, dur = render_still(values_to_project(tpl, vals), t, safe, cached=True)
        except Exception as e:
            raise gr.Error(str(e))
        msg = f"Video length: **{dur:.1f} s**"
        if tpl in ("vocab", "text", "news", "wordsvideo", "idiomcards", "tornpad") and dur > 60:
            msg += " — ⚠️ over 60 s: fine for YouTube Shorts and Instagram Reels, but keep Facebook Reels under 60 s"
        return img, msg, gr.update(maximum=max(1.0, round(dur, 1)))

    def clip(t, *vals):
        try:
            out = os.path.join(OUT_DIR, "_preview.mp4")
            project = values_to_project(tpl, vals)
            if tpl in _VOICES:
                _VOICES[tpl](project)
            _, dur = render_clip(project, out, t, 6.0)
        except Exception as e:
            raise gr.Error(str(e))
        return out, f"Motion preview from {float(t):.1f} s (video length **{dur:.1f} s**)"

    def render(*vals, progress=gr.Progress()):
        try:
            project = values_to_project(tpl, vals)
            if tpl in _VOICES:  # 🎙️ ticked: the missing voices are made first (ElevenLabs, cached)
                _VOICES[tpl](project, lambda x, d: progress(x * 0.1, desc=d))
            out = os.path.join(OUT_DIR, f"{tpl}_{_stamp()}.mp4")
            progress(0, desc="Preparing sound…")

            def cb(x):
                try:
                    progress(x, desc="Rendering frames…")
                except Exception:
                    pass
            render_video(project, out, cb)
            cover = _save_cover(project, out)
        except Exception as e:
            raise gr.Error(str(e))
        return out, f"✅ Video saved to `{_where(out)}`" + (" (+ cover picture)" if cover else "")

    def save(*vals):
        p = values_to_project(tpl, vals)
        for k in ("music_file", "voice_file"):
            p["settings"][k] = _keep_media(p["settings"].get(k))
        font = p["settings"].get("font_file") or ""  # a font name from the library, or (older projects) a file
        p["settings"]["font_file"] = _keep_media(font) if os.path.isfile(font) else font
        if tpl == "timeline":
            for ev in p["timeline"]["events"]:
                ev["image"] = _keep_media(ev.get("image"))
                ev["outline"] = _keep_media(ev.get("outline"))
        elif tpl == "quiz":
            p["quiz"]["answer_image"] = _keep_media(p["quiz"].get("answer_image"))
        elif tpl == "text":
            p["text"]["reading_audio"] = _keep_media(p["text"].get("reading_audio"))
            logo = p["text"].get("logo") or ""
            p["text"]["logo"] = logo if os.path.abspath(logo) == os.path.abspath(TX_LOGO) else _keep_media(logo)
        elif tpl == "news":
            kept = {}  # every clip's file copied once into projects/media (the editor's clip is one of them)

            def keep(path):
                if path and path not in kept:
                    kept[path] = _keep_media(path)
                return kept.get(path, "") if path else ""
            clips = _clips(p["news"].get("clips"))
            for c in clips:
                c["video"] = keep(c.get("video"))
            p["news"]["clips"] = json.dumps(clips, ensure_ascii=False)
            p["news"]["video"] = keep(p["news"].get("video"))
            logo = p["news"].get("logo") or ""
            p["news"]["logo"] = logo if os.path.abspath(logo) == os.path.abspath(TX_LOGO) else _keep_media(logo)
        stamp = _stamp()
        if tpl == "wordsvideo":
            p["wordsvideo"]["audio"] = _keep_media_list(p["wordsvideo"].get("audio"),
                                                        os.path.join(MEDIA_DIR, f"words_video_audio_{stamp}"))
        if tpl == "idiomcards":
            p["idiomcards"]["audio"] = _keep_media_list(p["idiomcards"].get("audio"),
                                                        os.path.join(MEDIA_DIR, f"idiom_cards_audio_{stamp}"))
        if tpl == "tornpad":
            p["tornpad"]["audio"] = _keep_media_list(p["tornpad"].get("audio"),
                                                     os.path.join(MEDIA_DIR, f"torn_pad_audio_{stamp}"))
        if tpl == "vocab":
            p["vocab"]["audio"] = _keep_media_list(p["vocab"].get("audio"), os.path.join(MEDIA_DIR, f"words_audio_{stamp}"))
        if tpl == "mcq":
            p["mcq"]["narration"] = _keep_media_list(p["mcq"].get("narration"),
                                                     os.path.join(MEDIA_DIR, f"narration_{stamp}"))
        path = os.path.join(PROJ_DIR, f"{tpl}_{stamp}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(p, f, ensure_ascii=False, indent=2)
        msg = f"💾 Project saved to `{_where(path)}`"
        try:  # also as a notice: the line under the preview may be rewritten by the live preview a moment later
            gr.Info(msg.replace("`", ""), duration=8)
        except Exception:
            pass
        return msg

    def load(file):
        path = file if isinstance(file, str) else getattr(file, "name", None)
        with open(path, encoding="utf-8") as f:
            p = json.load(f)
        if p.get("template", "timeline") != tpl:
            raise gr.Error(f"This is a '{p.get('template')}' project — open it in its own tab.")
        # pictures / audio that moved (older versions kept them inside the app folder): find them by name
        userdata.relink(p, MEDIA_DIR, MEDIA_FIELDS | MEDIA_LISTS)
        if tpl == "news":  # the clip list is stored as text: find its files by name too
            clips = _clips(p["news"].get("clips"))
            for c in clips:
                c["video"] = _media_path(c.get("video"))
            p["news"]["clips"] = json.dumps(clips, ensure_ascii=False)
            p["news"]["video"] = _media_path(p["news"].get("video"))
        return project_to_values(p, tpl)

    def example():
        return project_to_values(copy.deepcopy(TEMPLATES[tpl][2]), tpl)

    return preview, render, save, load, example, clip


# ------------------------------------------------------------------ UI
# One-page layout: editor sections in tabs on the left (each scrolls on its own if it is too tall),
# the live preview with all playback / render controls fixed on the right.
CSS = """
.gradio-container {max-width: 100% !important; padding: 4px 14px !important;}
footer {display: none !important;}
#app-title h2 {margin: 0; font-size: 1.2rem;}
.pane {max-height: calc(100vh - 225px); overflow-y: auto !important; overflow-x: hidden; flex-wrap: nowrap !important;
       padding-right: 6px;}
.pane > * {flex-shrink: 0 !important;}
.preview-col {position: sticky; top: 4px; align-self: flex-start; gap: 8px !important;}
.preview-col .row {gap: 8px !important;}
.preview-col .tabitem {padding: 4px 0 0 0 !important;}
.opt-row {align-items: center;}
.pj-row {align-items: center !important;}
.opt-row label {padding: 4px 6px !important; white-space: nowrap;}
.compact-btn button, button.compact-btn {min-width: 0 !important;}
button {user-select: none; -webkit-user-select: none;}
.info-line {height: 24px; overflow: hidden;}
.info-line p {margin: 0 !important; font-size: .9rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;}
@media (max-width: 900px) { .pane {max-height: none;} .preview-col {position: static;} }
.font-gal .thumbnail-item {aspect-ratio: 3 / 1 !important; height: auto !important;}  /* cards are 900 x 300 */
.font-gal .grid-wrap {height: auto !important; max-height: 640px;}
.nw-meanings span, .nw-meanings input, .nw-meanings textarea {font-family: "Segoe UI", Tahoma, Arial, sans-serif !important;
  font-size: 1rem !important;}  /* Arabic reads badly in the table's monospace font */
.nw-hide {display: none !important;}
.nw-hint p {margin: 0 !important; font-size: .9rem;}
.nw-tx {border: 1px solid var(--border-color-primary); border-radius: var(--radius-lg); padding: 8px 12px !important;}
#nw-tx-box {line-height: 2.4; font-size: 1rem; user-select: none; -webkit-user-select: none;}
#nw-tx-box.nw-empty {opacity: .6; line-height: 1.6;}
#nw-tx-box .nw-w {cursor: pointer; border-radius: 5px; padding: 3px 2px; touch-action: none;}
#nw-tx-box .nw-w:hover {background: rgba(127, 127, 127, .2);}
#nw-tx-box .nw-k {border-radius: 6px; padding: 4px 3px 4px 4px; box-decoration-break: clone;
  -webkit-box-decoration-break: clone; background: color-mix(in srgb, var(--c) 20%, transparent);}
#nw-tx-box .nw-k .nw-w:hover {background: color-mix(in srgb, var(--c) 25%, transparent);}
#nw-tx-box .nw-end {white-space: nowrap;}
#nw-tx-box .nw-n {display: inline-block; min-width: 1.3em; margin-left: 5px; padding: 0 4px; border-radius: 4px;
  background: var(--c); color: #fff; font-size: .75rem; line-height: 1.5; text-align: center; cursor: pointer;}
#nw-tx-box .nw-drag, #nw-tx-box .nw-drag:hover {background: rgba(249, 115, 22, .3); outline: 2px dashed #f97316;}
#nw-tx-box .nw-c0 {--c: #e5484d;} #nw-tx-box .nw-c1 {--c: #30a46c;} #nw-tx-box .nw-c2 {--c: #3e63dd;}
#nw-tx-box .nw-c3 {--c: #d4a20b;} #nw-tx-box .nw-c4 {--c: #8e4ec6;} #nw-tx-box .nw-c5 {--c: #f76b15;}
#nw-tx-box .nw-c6 {--c: #0797b9;} #nw-tx-box .nw-c7 {--c: #d6409f;}
#qi-font-arrows {gap: 6px;} #qi-font-arrows button {flex: 1 1 0; height: 100%; font-size: 15px;}
#pv-tab {position: relative; border-radius: var(--radius-lg);}
#pv-tab button, .pv-pop button {cursor: pointer; font: inherit; color: inherit; background: none; border: 0; padding: 0;}
#pv-tab svg, #pv-tab svg *, #pv-tab button span, #pv-tab button small, #pv-tab i {color: inherit;}
#pv-tab button:disabled, .pv-pop button:disabled {opacity: .4; cursor: default;}
#pv-tab svg, .pv-pop svg {width: 18px; height: 18px; flex: none; display: block;}
#pv-tab.pv-drop, #pv-tab tr.pv-drop td {background: color-mix(in srgb, #16a34a 14%, transparent);}
.pv-bar {display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 10px;}
.pv-gap {flex: 1 1 0; margin-left: -8px;}
#pv-tab .pv-btn, #pv-tab .pv-voice {display: inline-flex; align-items: center; gap: 6px; height: 34px; padding: 0 12px;
  border: 1px solid var(--border-color-primary); border-radius: 8px; background: var(--background-fill-primary);
  font-size: .88rem; white-space: nowrap;}
#pv-tab .pv-btn:hover:not(:disabled), #pv-tab .pv-voice:hover {border-color: #94a3b8;}
#pv-tab .pv-go {background: #ea580c; border-color: #ea580c; color: #fff; font-weight: 600;}
#pv-tab .pv-red {border-color: #dc2626; color: #dc2626;}
#pv-tab .pv-main {height: 44px; text-align: left;}
#pv-tab .pv-main span {font-weight: 600; line-height: 1.2;}
#pv-tab .pv-main small {display: block; font-weight: 400; font-size: .72rem; opacity: .7;}
.pv-prog {flex: 0 1 120px; height: 8px; border-radius: 4px; overflow: hidden; background: var(--border-color-primary);}
.pv-prog i {display: block; height: 100%; border-radius: 4px; background: #16a34a; transition: width .25s;}
.pv-cnt {font-size: .88rem;} .pv-chk {font-size: .82rem; display: inline-flex; gap: 5px; align-items: center;}
.pv-msg {font-size: .88rem; margin: -2px 0 10px; padding: 7px 11px; border-radius: 8px; border: 1px solid #f59e0b;
  background: color-mix(in srgb, #f59e0b 12%, transparent);}
.pv-list {max-height: max(300px, calc(100vh - 380px)); overflow-y: auto; border: 1px solid var(--border-color-primary); border-radius: 10px;}
#pv-tab table {width: 100%; border: 0 !important; border-collapse: collapse; margin: 0; table-layout: auto; font-size: .92rem;}
#pv-tab th {position: sticky; top: 0; z-index: 1; text-align: left; font-size: .74rem; font-weight: 600; padding: 7px 6px;
  background: var(--background-fill-secondary); color: var(--body-text-color-subdued); border: 0;}
#pv-tab td {padding: 7px 6px; border: 0; border-top: 1px solid var(--border-color-primary); vertical-align: middle;}
#pv-tab tr.pv-new td {border-top: 2px solid #94a3b8;}
#pv-tab tr {border: 0; outline: none; background: transparent;}
#pv-tab tbody tr.pv-on td {background: color-mix(in srgb, #2563eb 8%, transparent);}
#pv-tab tbody tr.pv-on td:first-child {box-shadow: inset 3px 0 0 #2563eb;}
#pv-tab td.pv-i {width: 30px; text-align: center; font-size: .8rem; color: var(--body-text-color-subdued);}
#pv-tab .pv-w {width: 99%; max-width: 0; line-height: 1.4;}
#pv-tab .pv-w div {display: flex; gap: 12px; align-items: baseline;} #pv-tab .pv-w b {white-space: nowrap;}
#pv-tab .pv-w span, #pv-tab .pv-w small {overflow: hidden; text-overflow: ellipsis; white-space: nowrap;}
#pv-tab .pv-w span {font-size: .9rem; opacity: .85; min-width: 0;}
#pv-tab .pv-w small {display: block; font-size: .78rem; color: inherit; opacity: .68;}
#pv-tab .pv-w small.pv-err {color: #dc2626; opacity: 1; white-space: normal;}
#pv-tab .pv-ed {display: grid; gap: 8px; padding: 6px 8px 8px 0;} #pv-tab .pv-ed p {margin: 0; font-size: .86rem; opacity: .8;}
#pv-tab .pv-ed label {display: grid; grid-template-columns: 124px 1fr; gap: 10px; align-items: start; margin: 0;}
#pv-tab .pv-ed label span {font-size: .88rem; font-weight: 600; padding-top: 8px;}
#pv-tab .pv-say {width: 100%; min-height: 38px; padding: 7px 11px; border: 1px solid #94a3b8; border-radius: 8px; font: inherit;
  font-size: 1rem; line-height: 1.4; resize: none; overflow: hidden; background: var(--input-background-fill); color: inherit;}
#pv-tab .pv-say:focus {outline: 2px solid #2563eb; outline-offset: -1px; border-color: #2563eb;}
#pv-tab .pv-eb {display: flex; flex-wrap: wrap; gap: 8px; align-items: center; padding-left: 134px;}
#pv-tab .pv-eb small {font-size: .8rem; opacity: .7;}
#pv-tab .pv-b, .pv-pop .pv-b {display: inline-grid; place-items: center; width: 30px; height: 30px; border-radius: 8px;}
#pv-tab .pv-b:hover, .pv-pop .pv-b:hover:not(:disabled) {background: color-mix(in srgb, currentColor 10%, transparent);}
#pv-tab .pv-play {width: 36px; height: 36px; border-radius: 50%; background: #2563eb; color: #fff;}
#pv-tab .pv-play:hover {background: #1d4ed8;} #pv-tab tr.pvs-none .pv-play {background: #94a3b8;}
#pv-tab td .pv-voice {height: 30px; padding: 0 5px 0 10px;} #pv-tab td .pv-voice span {max-width: 130px; overflow: hidden;
  text-overflow: ellipsis;}
#pv-tab .pv-t, #pv-tab .pv-x {white-space: nowrap;} #pv-tab .pv-t em {font-style: normal; font-size: .8rem;}
#pv-tab .pv-t .pv-b {width: 20px; font-size: 1.1rem;}
#pv-tab .pv-ok {display: inline-flex; align-items: center; justify-content: center; gap: 4px; width: 104px; height: 34px;
  border-radius: 8px; border: 1px solid #16a34a; color: #15803d; font-weight: 600; font-size: .88rem;}
#pv-tab .pv-ok:hover {background: color-mix(in srgb, #16a34a 12%, transparent);}
#pv-tab tr.pvs-ok .pv-ok {background: #16a34a; color: #fff;}
#pv-tab tr.pvs-none .pv-ok, #pv-tab tr.pvs-busy .pv-ok {border-color: var(--border-color-primary); color: inherit;}
.dark #pv-tab tr.pvs-ready .pv-ok {color: #4ade80;}
.pv-lab {flex: 0 0 auto !important; width: auto !important; min-width: 0 !important; white-space: nowrap;}
p.pv-none {padding: 18px; text-align: center; opacity: .75; margin: 0;}
.pv-keys {font-size: .76rem; margin: 8px 2px 0; color: var(--body-text-color-subdued);}
.pv-keys kbd {font: inherit; border: 1px solid var(--border-color-primary); border-radius: 4px; padding: 0 5px; margin-left: 5px;}
.pv-spin {display: inline-block; width: 15px; height: 15px; border-radius: 50%; border: 2px solid currentColor;
  border-right-color: transparent; animation: pv-spin .7s linear infinite;}
@keyframes pv-spin {to {transform: rotate(360deg);}}
.pv-pop {position: fixed; z-index: 1000; width: 340px; display: flex; flex-direction: column; border-radius: 12px;
  border: 1px solid var(--border-color-primary); background: var(--background-fill-primary); color: var(--body-text-color);
  box-shadow: 0 12px 34px rgba(0, 0, 0, .22); overflow: hidden; font-family: var(--font); font-size: .9rem;}
.pv-pop .pv-find {margin: 8px; height: 36px; padding: 0 10px; border: 1px solid var(--border-color-primary); border-radius: 8px;
  background: var(--input-background-fill); color: inherit; font: inherit; flex: none;}
.pv-vs {overflow-y: auto; padding: 0 6px 6px;}
.pv-v {display: flex; align-items: center; gap: 8px; padding: 4px 6px; border-radius: 8px; cursor: pointer;}
.pv-v:hover {background: color-mix(in srgb, #2563eb 9%, transparent);}
.pv-v.pv-vc {background: color-mix(in srgb, #16a34a 14%, transparent);}
.pv-v small {display: block; font-size: .74rem; opacity: .7;} .pv-v span {line-height: 1.25;}
"""

# 📰 English in News transcript (`news_words.view_html`): marks change in the page at once — click = key word, drag =
# phrase, click a key word = remove — and are sent to the server (hidden box #nw-ops) once the clicks pause, or at the
# next press anywhere else (so 🧹 Clear / ✨ Suggest / another clip see them). When the server's transcript comes back
# while newer clicks wait, those are drawn again on it (data-s = the server's marks, data-cur = what the page shows).
NW_PICK_JS = """<script>
(() => {
  if (window.__nwPick) return;
  window.__nwPick = true;
  const S = {want: null, flying: null, timer: 0, fly: 0, drag: null, seq: 0};
  const box = () => document.getElementById('nw-tx-box');
  const parse = s => (s || '').split(',').filter(Boolean).map(p => p.split('-').map(Number));
  const spec = r => r.map(x => x[0] + '-' + x[1]).join(',');
  const cur = b => parse(b.dataset.cur !== undefined ? b.dataset.cur : b.dataset.s);
  function draw(b, rng) {
    const ws = [...b.querySelectorAll('.nw-w')].sort((x, y) => x.dataset.i - y.dataset.i).map(e => e.textContent);
    const ends = new Map(rng.map(r => [r[0], r[1]]));
    const word = k => { const e = document.createElement('span'); e.className = 'nw-w'; e.dataset.i = k;
                        e.textContent = ws[k]; return e; };
    const out = document.createDocumentFragment();
    let i = 0, n = 0;
    while (i < ws.length) {
      if (i) out.append(' ');
      if (ends.has(i)) {
        const j = ends.get(i), k = document.createElement('span');
        k.className = 'nw-k nw-c' + (n++ % 8); k.dataset.a = i; k.dataset.b = j;
        for (let m = i; m < j; m++) k.append(word(m), ' ');
        const end = document.createElement('span'), num = document.createElement('b');
        end.className = 'nw-end'; num.className = 'nw-n'; num.textContent = n;
        end.append(word(j), num); k.append(end);
        out.append(k); i = j + 1;
      } else { out.append(word(i)); i++; }
    }
    b.replaceChildren(out);
    b.dataset.cur = spec(rng);
  }
  function send() {
    S.timer = 0;
    const b = box(), t = document.querySelector('#nw-ops textarea, #nw-ops input');
    if (!b || !t || S.want === null) return;
    S.flying = S.want;
    clearTimeout(S.fly); S.fly = setTimeout(() => { S.flying = null; }, 4000);
    t.value = b.dataset.n + '|' + S.want + '|' + (++S.seq);
    t.dispatchEvent(new Event('input', {bubbles: true}));
  }
  const flush = () => { if (S.timer) { clearTimeout(S.timer); send(); } };
  function change(b, rng) {
    rng.sort((x, y) => x[0] - y[0]);
    draw(b, rng);
    S.want = spec(rng);
    clearTimeout(S.timer); S.timer = setTimeout(send, 450);
  }
  function arrived(b) {               // a new transcript from the server
    if (S.want === null) return;
    if (b.dataset.s === S.want && !S.timer) { S.want = null; return; }
    if (S.timer || S.flying !== null) { draw(b, parse(S.want)); return; }
    S.want = null;                     // Clear / Suggest / another clip: the server's marks win
  }
  new MutationObserver(() => { const b = box(); if (b && !b.__seen) { b.__seen = true; arrived(b); } })
    .observe(document.documentElement, {childList: true, subtree: true});
  const at = (x, y) => { const e = document.elementFromPoint(x, y); return e && e.closest('#nw-tx-box .nw-w'); };
  function paint(d) {
    const lo = Math.min(d.a, d.z), hi = Math.max(d.a, d.z);
    d.b.querySelectorAll('.nw-w').forEach(e => e.classList.toggle('nw-drag', d.z !== d.a && e.dataset.i >= lo
                                                                        && e.dataset.i <= hi));
  }
  document.addEventListener('pointerdown', e => {
    const t = e.target.closest ? e.target.closest('#nw-tx-box .nw-w, #nw-tx-box .nw-n') : null;
    if (!t) { flush(); return; }
    if (e.button) return;
    e.preventDefault();
    const b = box(), i = t.classList.contains('nw-n') ? +t.closest('.nw-k').dataset.a : +t.dataset.i;
    S.drag = {b, a: i, z: i, badge: t.classList.contains('nw-n')};
  }, true);
  document.addEventListener('pointermove', e => {
    const d = S.drag;
    if (!d || d.badge) return;
    const w = at(e.clientX, e.clientY);
    if (w && +w.dataset.i !== d.z) { d.z = +w.dataset.i; paint(d); }
  });
  document.addEventListener('pointerup', () => {
    const d = S.drag;
    S.drag = null;
    if (!d || !d.b.isConnected) return;
    const lo = Math.min(d.a, d.z), hi = Math.max(d.a, d.z);
    let rng = cur(d.b);
    if (lo === hi) {                   // click: remove the key word under it, or make the word one
      const had = rng.some(r => r[0] <= lo && lo <= r[1]);
      rng = had ? rng.filter(r => !(r[0] <= lo && lo <= r[1])) : rng.concat([[lo, lo]]);
    } else {                           // drag: one phrase over the words, replacing the marks it covers
      rng = rng.filter(r => r[1] < lo || r[0] > hi).concat([[lo, hi]]);
    }
    change(d.b, rng);
  });
  document.addEventListener('pointercancel', () => {
    if (S.drag) { S.drag.b.querySelectorAll('.nw-drag').forEach(e => e.classList.remove('nw-drag')); S.drag = null; }
  });
})();
</script>"""
# 🖼️ Image posts → 🎬 Videos: the table of words (voice, listen, approve). It lives in the browser, so a click answers at
# once: #pv-tab is drawn from the JSON the server puts in the hidden #pv-data, and every action goes back through a
# hidden box — #pv-ops (quick: approve, another take …) or #pv-make (ElevenLabs reads something). Until the server has
# answered an action (`acks`), the row shows what was clicked (`pend`); an older answer never overwrites a newer one
# (`v`). The clips are played from their files, the next one is fetched ahead.
PV_JS = """<script>
(() => {
  if (window.__pv) return;
  window.__pv = true;
  const S = {d: null, v: 0, n: 0, pend: {}, acks: new Set(), cur: null, auto: null, play: null, next: true, pop: null,
             edit: null, note: '', id: Math.random().toString(36).slice(2) + '-'};
  const A = new Audio(), sound = {};                  // A = the free samples; the table's clips play through X
  let X = null;
  const I = (p, f) => '<svg viewBox="0 0 24 24" ' + (f ? 'fill="currentColor"' : 'fill="none" stroke="currentColor" ' +
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"') + '>' + p + '</svg>';
  const IC = {play: I('<path d="M8 5.5v13l11-6.5z"/>', 1), stop: I('<rect x="7" y="6" width="3.6" height="12" rx="1"/>' +
      '<rect x="13.4" y="6" width="3.6" height="12" rx="1"/>', 1),
    again: I('<path d="M20 11a8 8 0 1 0-2.3 6.3"/><path d="M20 4.5V11h-6.5"/>'),
    edit: I('<path d="M4 20h4L19 9l-4-4L4 16z"/>'), clip: I('<path d="M12 16V4m0 0L7.5 8.5M12 4l4.5 4.5M5 15v4h14v-4"/>'),
    ok: I('<path d="M5 12.5l4.5 4.5L19 7.5"/>'), mic: I('<rect x="9" y="3.5" width="6" height="11" rx="3"/>' +
      '<path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3"/>'), down: I('<path d="M7 10l5 5 5-5"/>')};
  const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;',
                                                                       '"': '&quot;'}[c]));
  const tab = () => document.getElementById('pv-tab');
  const row = k => S.d && S.d.rows.find(r => r.key === k);
  const view = r => Object.assign({}, r, (S.pend[r.key] || {}).as);
  const left = () => S.d.rows.map(view).filter(r => r.state === 'ready' && !r.busy);

  // ---------------------------------------------------------------- to the server
  const box = {'pv-ops': {q: [], t: 0}, 'pv-make': {q: [], t: 0}};
  function flush(id) {
    const b = box[id], t = document.querySelector('#' + id + ' textarea, #' + id + ' input');
    b.t = 0;
    if (!b.q.length) return;
    if (!t) { b.t = setTimeout(() => flush(id), 200); return; }
    t.value = JSON.stringify(b.q); b.q = [];
    t.dispatchEvent(new Event('input', {bubbles: true}));
    b.t = setTimeout(() => flush(id), 140);           // the next actions go together in a moment
  }
  function send(op, as) {                             // as = what the row shows until the answer is here
    op.n = S.id + ++S.n;
    if (as && op.k) S.pend[op.k] = {n: op.n, as};
    const id = op.slow ? 'pv-make' : 'pv-ops';
    box[id].q.push(op);
    if (!box[id].t) box[id].t = setTimeout(() => flush(id), 15);
    draw();
  }

  // ---------------------------------------------------------------- listening
  const load = u => sound[u] || (sound[u] = fetch(u).then(r => r.ok ? r.arrayBuffer() : Promise.reject(r.status))
    .then(b => X.decodeAudioData(b)).catch(e => { delete sound[u]; throw e; }));
  function hush() {
    A.pause();
    ((S.play || {}).on || []).forEach(s => { s.onended = null; s.stop(); });
    S.play = null;
  }
  function quiet() { hush(); draw(); }
  function pause() {                                  // "Pause word → meaning": from the last sound to the next first one
    const e = document.querySelector('#pv-gap input'), v = parseFloat(e && e.value);
    return v >= 0 ? v : S.d.gap;
  }
  async function say(urls, k) {                       // the clips as the videos play them, the pause to the sample
    const p = S.play = {k, on: []};
    draw();
    try {
      X = X || new (window.AudioContext || window.webkitAudioContext)();
      if (X.state !== 'running') await X.resume();
      const bs = await Promise.all(urls.map(load));
      if (S.play !== p) return;
      let t = X.currentTime + 0.03;
      for (const b of bs) {
        const s = X.createBufferSource();
        s.buffer = b; s.connect(X.destination); s.start(t); p.on.push(s);
        t += b.duration - S.d.edge + pause();         // edge = the silence every clip has around its voice
      }
      p.on[p.on.length - 1].onended = () => { if (S.play === p) { S.play = null; draw(); } };
      const rs = S.d.rows, i = rs.findIndex(r => r.key === k);
      for (const r of rs.slice(i + 1, i + 4)) r.urls.forEach(u => load(u).catch(() => {}));
    } catch (e) { if (S.play === p) { S.note = '⚠️ This voice could not be played (' + (e.message || e) + ').'; quiet(); } }
  }
  function sample(u) { S.play = {u}; A.src = u; A.play().catch(() => {}); draw(); }
  A.addEventListener('ended', () => { if (S.play && S.play.u) { S.play = null; draw(); } });
  function listen(k, again) {
    const r = view(row(k));
    S.cur = k;
    if (S.play && S.play.k === k && !again) return quiet();
    if (r.busy) return;
    hush();
    if (r.state === 'none') { S.auto = k; return send({slow: 1, op: 'one', k}, {busy: true}); }
    S.note = '';
    say(r.urls, k);
  }
  function go(k) {
    S.cur = k; draw();
    const e = tab().querySelector('.pv-on');
    if (e) { e.focus({preventScroll: true}); e.scrollIntoView({block: 'nearest', behavior: 'smooth'}); }
  }
  function approve(k) {
    const r = view(row(k));
    if (r.busy) return;
    if (r.state === 'none') return listen(k);
    if (r.state === 'ok') return send({op: 'open', k}, {state: 'ready'});
    send({op: 'ok', k}, {state: 'ok'});
    const rs = S.d.rows.map(view), i = rs.findIndex(x => x.key === k);
    const nx = rs.slice(i + 1).concat(rs.slice(0, i)).find(x => x.state === 'ready' && !x.busy);
    if (S.next && nx) { go(nx.key); listen(nx.key, true); } else if (S.play) quiet();
  }
  function step(k, by) { S.auto = k; send({op: 'take', k, by}); }
  function fresh(k) { S.auto = k; hush(); send({slow: 1, op: 'new', k}, {busy: true}); }

  // ---------------------------------------------------------------- own recordings
  async function upload(files, k) {
    files = [...files].filter(f => /^(audio|video)\\//.test(f.type) || /\\.(mp3|wav|m4a|ogg|opus|flac|aac|webm)$/i.test(f.name));
    if (!files.length) return;
    S.note = 'Adding ' + files.length + ' recording' + (files.length > 1 ? 's' : '') + '…'; draw();
    const c = window.gradio_config || {}, fd = new FormData();
    files.forEach(f => fd.append('files', f));
    try {
      const a = await fetch((c.root || '') + (c.api_prefix || '/gradio_api') + '/upload', {method: 'POST', body: fd});
      if (!a.ok) throw new Error(a.status);
      const paths = await a.json();
      S.note = '';
      if (k) S.auto = k;
      send({op: 'files', k: k || '', paths, names: files.map(f => f.name)});
    } catch (e) { S.note = '⚠️ The recordings could not be added (' + e.message + ').'; draw(); }
  }
  function choose(k) {
    const f = document.createElement('input');
    f.type = 'file'; f.accept = 'audio/*'; f.multiple = !k;
    f.onchange = () => upload(f.files, k);
    f.click();
  }

  // ---------------------------------------------------------------- the voice menu
  function menu(btn, kind, k) {
    if (S.pop && S.pop.btn === btn.dataset.id) return shut();
    shut();
    const m = document.createElement('div');
    m.className = 'pv-pop';
    const cur = kind === 'row' ? (view(row(k)).voice || '') : S.d[kind];
    const top = kind === 'row' ? [['', 'The voice for all words', S.d.names[S.d.main] || '', '']]
      : kind === 'ar' ? [['', 'The same voice as the English', '', '']] : [];
    m.innerHTML = '<input class="pv-find" placeholder="Search your voices — or paste a voice ID"><div class="pv-vs"></div>';
    const list = m.querySelector('.pv-vs'), find = m.querySelector('.pv-find');
    const fill = () => {
      const q = find.value.trim().toLowerCase();
      const vs = top.concat(S.d.voices).filter(v => !q || (v[1] + ' ' + v[2]).toLowerCase().includes(q) || v[0] === find.value.trim());
      if (/^[A-Za-z0-9]{18,}$/.test(find.value.trim()) && !vs.length) vs.push([find.value.trim(), 'Use this voice ID', find.value.trim(), '']);
      list.innerHTML = vs.map(v => '<div class="pv-v' + (v[0] === cur ? ' pv-vc' : '') + '" data-v="' + esc(v[0]) + '">' +
        '<button class="pv-b pv-hear" data-u="' + esc(v[3]) + '" title="Hear this voice (free sample)"' + (v[3] ? '' : ' disabled') + '>' +
        IC.play + '</button><span><b>' + esc(v[1]) + '</b><small>' + esc(v[2]) + '</small></span></div>').join('') ||
        '<p class="pv-none">No voice found.' + (S.d.voices.length < 2 ? ' 🔄 Load my voices brings them from your account.' : '') + '</p>';
    };
    find.oninput = fill; fill();
    m.onclick = e => {
      const h = e.target.closest('.pv-hear'), v = e.target.closest('.pv-v');
      if (h) { const on = S.play && S.play.u === h.dataset.u; quiet(); if (!on) sample(h.dataset.u); return; }
      if (!v) return;
      shut();
      if (kind === 'row') { S.auto = k; S.cur = k; send({slow: 1, op: 'voice', k, voice: v.dataset.v},
        {busy: true, state: 'none', voice: v.dataset.v, said: S.d.names[v.dataset.v || S.d.main] || v.dataset.v}); }
      else send({op: 'set', key: kind, voice: v.dataset.v});
    };
    m.onkeydown = e => { e.stopPropagation(); if (e.key === 'Escape') shut();
      if (e.key === 'Enter') { const f = list.querySelector('.pv-v'); if (f) f.click(); } };
    document.body.appendChild(m);
    const r = btn.getBoundingClientRect(), h = Math.min(380, window.innerHeight - 20);
    m.style.maxHeight = h + 'px';
    m.style.left = Math.max(8, Math.min(r.left, window.innerWidth - 348)) + 'px';
    const hh = m.offsetHeight;
    m.style.top = (r.bottom + 6 + hh < window.innerHeight ? r.bottom + 6 : Math.max(8, r.top - 6 - hh)) + 'px';
    S.pop = {m, btn: btn.dataset.id};
    find.focus();
    const c = list.querySelector('.pv-vc'); if (c) c.scrollIntoView({block: 'nearest'});
  }
  function shut() { if (S.pop) { S.pop.m.remove(); S.pop = null; } }
  document.addEventListener('pointerdown', e => {
    if (S.pop && !S.pop.m.contains(e.target) && !(e.target.closest && e.target.closest('[data-id="' + CSS.escape(S.pop.btn) + '"]'))) shut();
  }, true);

  // ---------------------------------------------------------------- drawing
  const NAMES = {en: 'The word', def: 'English meaning', ar: 'Arabic meaning'};
  const partsOf = r => { const p = ['en', 'def', 'ar'].filter(p => S.d.read.includes(p) && r[p]); return p.length ? p : ['en']; };
  const plain = x => x.trim().replace(/\\s+/g, ' ').replace(/\\.$/, '');
  const saysNow = (r, p) => plain(r.texts[p] || r[p]) === plain(r[p]) ? r[p] : r.texts[p];
  function editHtml(r, i) {                           // ✏️ : one line for every text the voice reads, as wide as the table
    return '<td class="pv-i">' + (i + 1) + '</td><td colspan="6"><div class="pv-ed"><p>What the voice reads. The picture does ' +
      'not change, and only what you change is made again.</p>' + partsOf(r).map(p => '<label><span>' + NAMES[p] +
      '</span><textarea class="pv-say" rows="1" data-p="' + p + '"' + (p === 'ar' ? ' dir="rtl"' : '') + ' placeholder="' +
      esc(r[p]) + '">' + esc(saysNow(r, p)) + '</textarea></label>').join('') + '<div class="pv-eb"><button class="pv-btn pv-go" ' +
      'data-a="sayit">' + IC.mic + 'Read it this way</button><button class="pv-btn" data-a="plain">Back to the sheet\\'s text</button>' +
      '<button class="pv-btn" data-a="edit">Cancel</button><small>Enter = read it · Esc = cancel</small></div></div></td>';
  }
  function sayIt(k) {
    const r = row(k), say = {};
    let other = false;
    for (const f of tab().querySelectorAll('.pv-say')) {
      const p = f.dataset.p, v = plain(f.value) || plain(r[p]);
      say[p] = v === plain(r[p]) ? '' : f.value;      // '' = as in the sheet
      if (v !== plain(saysNow(r, p))) other = true;
    }
    S.edit = null;
    go(k);
    if (!other) return;                               // nothing changed: the voice and its approval stay
    hush(); S.auto = k;
    send({slow: 1, op: 'say', k, say}, {busy: true});
  }
  const grow = f => { f.style.height = 'auto'; f.style.height = f.scrollHeight + 4 + 'px'; };
  function rowHtml(r, i) {
    if (S.edit === r.key) return editHtml(r, i);
    const on = S.play && S.play.k === r.key, st = r.busy ? 'busy' : r.state;
    const w = '<div title="' + esc(r.ar) + '"><b>' + esc(r.en) + '</b><span dir="rtl">' + esc(r.ar) + '</span></div>' + (r.error ?
        '<small class="pv-err">⚠️ ' + esc(r.error) + '</small>' : (r.own || r.reads) ? '<small title="' + esc(r.reads) + '">' +
        esc(r.own ? 'Your recording: ' + r.own : r.reads) + '</small>' : '');
    return '<td class="pv-i">' + (i + 1) + '</td><td><button class="pv-b pv-play" data-a="play" title="Listen (Space)">' +
      (r.busy ? '<i class="pv-spin"></i>' : on ? IC.stop : IC.play) + '</button></td><td class="pv-w">' + w + '</td>' +
      '<td><button class="pv-voice" data-a="voice" data-id="r' + i + '" title="Another voice for this word"><span>' +
      esc(r.said || 'Choose') + '</span>' + IC.down + '</button></td><td class="pv-t">' +
      (r.takes > 1 ? '<button class="pv-b" data-a="prev" title="Another take (←)">‹</button><em>' + (r.take || '–') + '/' + r.takes +
        '</em><button class="pv-b" data-a="next" title="Another take (→)">›</button>' : '') + '</td><td class="pv-x">' +
      '<button class="pv-b" data-a="new" title="Read it again: a new take (R)">' + IC.again + '</button>' +
      '<button class="pv-b" data-a="edit" title="Say it differently: the word, its meaning, its Arabic">' + IC.edit + '</button>' +
      '<button class="pv-b" data-a="file" title="Use my own recording">' + IC.clip + '</button></td>' +
      '<td><button class="pv-ok" data-a="ok">' + (st === 'ok' ? IC.ok + 'Approved' : st === 'busy' ? 'Reading…' :
        st === 'none' ? 'Make voice' : 'Approve') + '</button></td>';
  }
  const plural = (n, w) => n + ' ' + w + (n === 1 ? '' : 's');
  function headHtml(d, rs) {
    const ok = rs.filter(r => r.state === 'ok' && !r.busy).length, todo = rs.filter(r => r.state === 'none' && !r.busy);
    const ch = todo.reduce((a, r) => a + r.chars, 0), nl = left().length;
    const chip = (id, label) => '<button class="pv-voice pv-main" data-a="' + id + '" data-id="' + id + '">' + IC.mic + '<span><small>' +
      label + '</small>' + esc(d[id] ? d.names[d[id]] || d[id] : id === 'ar' ? 'The same voice' : 'Choose a voice') + '</span>' + IC.down + '</button>';
    return '<div class="pv-bar">' + chip('main', 'Voice for all words') + (d.read.includes('ar') ? chip('ar', 'Voice for the Arabic') : '') +
      '<span class="pv-gap"></span><button class="pv-btn" data-a="files">' + IC.clip + 'Add my recordings</button>' +
      (d.making ? '<button class="pv-btn pv-red" data-a="halt"><i class="pv-spin"></i>Stop (' + d.making + ')</button>' :
        '<button class="pv-btn pv-go" data-a="all"' + (todo.length && d.key ? '' : ' disabled') + '>' + IC.mic +
        (todo.length ? 'Make ' + plural(todo.length, 'voice') + ' · ' + ch + ' characters' : 'All voices made') + '</button>') + '</div>' +
      '<div class="pv-bar"><div class="pv-prog"><i style="width:' + (100 * ok / rs.length) + '%"></i></div><b class="pv-cnt">' + ok + ' of ' +
      rs.length + ' approved</b><span class="pv-gap"></span><label class="pv-chk"><input type="checkbox" data-a="auto"' + (S.next ? ' checked' : '') +
      '>Auto-play the next</label><button class="pv-btn" data-a="review"' + (nl ? '' : ' disabled') + '>' + IC.play +
      'Listen' + (nl ? ' (' + nl + ' to check)' : '') + '</button><button class="pv-btn" data-a="okall"' + (nl ? '' : ' disabled') + '>' + IC.ok +
      'Approve all</button></div>' + (S.note || d.msg ? '<div class="pv-msg">' + esc(S.note || d.msg) + '</div>' : '');
  }
  function draw() {
    const t = tab(), d = S.d;
    if (!t || !d) return;
    const rs = d.rows.map(view);
    if (!rs.length) {
      if (t.dataset.k !== '-' + d.msg) { t.dataset.k = '-' + d.msg; t.innerHTML = '<p class="pv-none">' + esc(d.msg ||
        'Upload your words sheet above: every word appears here, ready for its voice.') + '</p>'; }
      return;
    }
    const keys = d.sheet + rs.map(r => r.key).join('|');
    if (t.dataset.k !== keys) {                       // another list of words: the table is built again
      t.dataset.k = keys;
      t.innerHTML = '<div class="pv-head"></div><div class="pv-list"><table><thead><tr><th>#</th><th></th><th>Word</th><th>Voice</th>' +
        '<th>Take</th><th></th><th></th></tr></thead><tbody>' + rs.map((r, i) => '<tr tabindex="-1" data-i="' + i + '"></tr>').join('') +
        '</tbody></table></div><p class="pv-keys"><kbd>Space</kbd> listen <kbd>Enter</kbd> approve + next <kbd>R</kbd> new take ' +
        '<kbd>←</kbd><kbd>→</kbd> takes <kbd>↑</kbd><kbd>↓</kbd> move · or drop MP3s on the table</p>';
    }
    const h = t.querySelector('.pv-head'), hh = headHtml(d, rs);
    if (h.__h !== hh) { h.innerHTML = hh; h.__h = hh; }
    t.querySelectorAll('tbody tr').forEach((tr, i) => {
      const r = rs[i], many = rs[rs.length - 1].post + 1 < rs.length;   // a line between two posts of several words
      const post = many && i && r.post !== rs[i - 1].post ? ' pv-new' : '';
      const c = 'pvs-' + (r.busy ? 'busy' : r.state) + (S.cur === r.key ? ' pv-on' : '') + (r.error ? ' pv-bad' : '') + post;
      if (tr.className !== c) tr.className = c;
      const html = rowHtml(r, i);
      if (tr.__h !== html) { tr.__h = html; tr.innerHTML = html; }
    });
  }
  function arrived(e) {
    let d;
    try { d = JSON.parse(e.textContent); } catch (x) { return; }
    S.seen = e.dataset.v;
    (d.acks || []).forEach(n => S.acks.add(n));
    for (const k in S.pend) if (S.acks.has(S.pend[k].n)) delete S.pend[k];
    d.names = Object.fromEntries(d.voices.map(v => [v[0], v[1]]));
    if (d.v > S.v) { S.v = d.v; S.d = d; }
    draw();
    const r = S.auto && row(S.auto);
    if (r && !S.pend[r.key] && !r.busy) {
      S.auto = null;
      if (r.state !== 'none') listen(r.key, true);
    }
  }
  new MutationObserver(() => {
    const e = document.querySelector('#pv-data .pv-d'), t = tab();
    if (e && e.dataset.v !== S.seen) arrived(e);      // Gradio replaces the element, or only its text
    if (t && !t.__on) { t.__on = true; listenTo(t); draw(); }
  }).observe(document.documentElement, {childList: true, subtree: true, characterData: true, attributes: true,
                                        attributeFilter: ['data-v']});

  // ---------------------------------------------------------------- clicks and keys
  function act(a, k, el) {
    if (a === 'play') listen(k);
    else if (a === 'ok') approve(k);
    else if (a === 'new') fresh(k);
    else if (a === 'prev' || a === 'next') step(k, a === 'prev' ? -1 : 1);
    else if (a === 'voice') menu(el, 'row', k);
    else if (a === 'main' || a === 'ar') menu(el, a);
    else if (a === 'file') choose(k);
    else if (a === 'files') choose('');
    else if (a === 'edit') {
      S.edit = S.edit === k ? null : k; draw();
      const fs = [...tab().querySelectorAll('.pv-say')];
      fs.forEach(grow);
      if (fs[0]) fs[0].focus(); else go(k);
    }
    else if (a === 'sayit') sayIt(k);
    else if (a === 'plain') tab().querySelectorAll('.pv-say').forEach(f => { f.value = row(k)[f.dataset.p]; grow(f); });
    else if (a === 'all') { S.d.making = 'starting'; send({slow: 1, op: 'all'}); }
    else if (a === 'halt') send({op: 'halt'});
    else if (a === 'okall') send({op: 'okall'});
    else if (a === 'auto') S.next = el.checked;
    else if (a === 'review') { const r = left()[0]; if (r) { go(r.key); listen(r.key, true); } }
  }
  function listenTo(t) {
    t.addEventListener('click', e => {
      const tr = e.target.closest('tbody tr'), b = e.target.closest('[data-a]'), k = tr ? S.d.rows[+tr.dataset.i].key : null;
      if (tr && !e.target.closest('.pv-ed')) { S.cur = k; draw(); if (!b || b.dataset.a !== 'edit') tr.focus({preventScroll: true}); }
      if (b && !b.disabled) act(b.dataset.a, k, b);
    });
    t.addEventListener('input', e => { if (e.target.matches('.pv-say')) grow(e.target); });
    t.addEventListener('keydown', e => {
      if (e.target.closest('.pv-ed')) {
        e.stopPropagation();
        if (e.key === 'Escape') { const k = S.edit; S.edit = null; go(k); }
        if (e.key === 'Enter' && e.target.matches('.pv-say')) { e.preventDefault(); sayIt(S.edit); }
        return;
      }
      if (e.target.tagName !== 'TR' || !S.cur || e.ctrlKey || e.metaKey || e.altKey) return;
      const i = S.d.rows.findIndex(r => r.key === S.cur), to = S.d.rows[i + (e.key === 'ArrowDown' ? 1 : -1)];
      if (e.key === ' ') listen(S.cur);
      else if (e.key === 'Enter') approve(S.cur);
      else if (e.key === 'r' || e.key === 'R') fresh(S.cur);
      else if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') { if (row(S.cur).takes > 1) step(S.cur, e.key === 'ArrowLeft' ? -1 : 1); }
      else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { if (to) go(to.key); }
      else return;
      e.preventDefault();
    });
    const over = e => { const tr = e.target.closest && e.target.closest('tbody tr');
      t.querySelectorAll('.pv-drop').forEach(x => x.classList.remove('pv-drop')); return tr; };
    t.addEventListener('dragover', e => { if (!S.d || !S.d.rows.length) return; e.preventDefault(); const tr = over(e);
      (e.dataTransfer.items.length === 1 && tr ? tr : t).classList.add('pv-drop'); t.classList.toggle('pv-drop', !(e.dataTransfer.items.length === 1 && tr)); });
    t.addEventListener('dragleave', e => { if (!t.contains(e.relatedTarget)) { over(e); t.classList.remove('pv-drop'); } });
    t.addEventListener('drop', e => { e.preventDefault(); const tr = over(e); t.classList.remove('pv-drop');
      const fs = e.dataTransfer.files; upload(fs, fs.length === 1 && tr ? S.d.rows[+tr.dataset.i].key : ''); });
  }
})();
</script>"""
PREVIEW_H = "calc(100vh - 404px)"
POST_H = "calc(100vh - 215px)"  # the post preview (picture / video) takes the whole right column


def project_bar():
    with gr.Row(equal_height=True) as row:
        ex_btn = gr.Button("✨ Load example", size="sm", elem_classes="compact-btn")
        open_btn = gr.UploadButton("📂 Open project", file_types=[".json"], size="sm", elem_classes="compact-btn")
        save_btn = gr.Button("💾 Save project", size="sm", elem_classes="compact-btn")
    return dict(ex=ex_btn, open=open_btn, save=save_btn, row=row)


EN_HANDLE = "@logolept AR EN"  # the English tabs' channel handle (English Words, Texts, News)


def style_tab(handle_default="@Ma3loomaFast"):
    with gr.Tab("🎨 Style & sound"):
        with gr.Column(elem_classes="pane"):
            with gr.Row():
                theme = gr.Dropdown(THEME_NAMES, value="Night Sky", label="Theme")
                lang = gr.Radio([("العربية", "ar"), ("English", "en")], value="ar", label="Language of auto texts")
                fps = gr.Radio([30, 60], value=30, label="FPS")
            handle = gr.Textbox(value=handle_default, label="Channel handle (ending)")
            font = font_picker()
            font_file = font["font"]
            with gr.Row():
                music = gr.Dropdown(MOODS, value="Tension", label="Built-in music",
                                    info="Quiz Show, Bright Pop, Lo-fi Chill, Epic, Ambient = real chords and drums")
                music_gain = gr.Slider(0, 2, value=1.0, step=0.05, label="Music volume")
            with gr.Row():
                intro_sound = gr.Dropdown(INTRO_SOUNDS, value="Bass hit", label="Opening sound")
                tick_sound = gr.Dropdown(TICK_SOUNDS, value="Classic", label="Ticking sound")
                tick_gain = gr.Slider(0, 2, value=1.0, step=0.05, label="Ticking volume")
            with gr.Row(equal_height=True):
                listen = gr.Button("🔊 Listen: opening + music + ticking", scale=1, min_width=200)
                demo = gr.Audio(label="Sound preview", autoplay=True, interactive=False, scale=2)
            with gr.Row():
                voice_offset = gr.Number(value=0.5, label="Voice starts at (seconds)")
                voice_gain = gr.Slider(0, 2, value=1.0, step=0.05, label="Voice volume")
            with gr.Row():
                music_file = gr.Audio(type="filepath", label="Or your own music (optional)")
                voice_file = gr.Audio(type="filepath", label="Voiceover (optional)")
    def play(music_, gain_, file_, intro_, tick_, tgain_):
        settings = dict(music=music_, music_gain=gain_, music_file=file_, intro_sound=intro_, tick_sound=tick_,
                        tick_gain=tgain_)
        for old in os.listdir(OUT_DIR):  # keep only the newest sample
            if old.startswith("_sound_preview_"):
                try:
                    os.remove(os.path.join(OUT_DIR, old))
                except OSError:
                    pass
        return sound_demo(settings, os.path.join(OUT_DIR, f"_sound_preview_{_stamp()}.wav"))
    listen.click(play, [music, music_gain, music_file, intro_sound, tick_sound, tick_gain], demo)
    return dict(theme=theme, lang=lang, fps=fps, handle=handle, font_file=font_file, music=music,
                music_gain=music_gain, music_file=music_file, voice_offset=voice_offset, voice_gain=voice_gain,
                voice_file=voice_file, intro_sound=intro_sound, tick_sound=tick_sound, tick_gain=tick_gain)


FONT_HELP = """**Pick a font by clicking its card** — the live preview switches to it. Each card shows the font
writing your own sample text. ✓ عربي / English tell what a font can write; anything it can't (e.g. English words in an
Arabic-only font, or Quran marks) is drawn in Cairo automatically. Add your own fonts: point to your fonts folder
(sub-folders too) and press 🔄, or drop .ttf / .otf files below."""
FONT_SHOW = [("All", "all"), ("Arabic", "arabic"), ("English", "english"), ("My fonts", "mine")]


def font_picker():
    """Font dropdown + a clickable gallery of every font (built-in, added and the user's own folder)."""
    sample_ar0, sample_en0 = "اختبر معلوماتك! ١٢٣", "Test your knowledge 123"
    with gr.Accordion("🔤 Font — preview and pick", open=False):
        gr.Markdown(FONT_HELP)
        font = gr.Dropdown(fontlib.choices(), value="", allow_custom_value=True, label="Font",
                           info="Cairo is the default. Weights (Black, Bold…) come from the font family itself.")
        with gr.Row():
            ar = gr.Textbox(value=sample_ar0, label="Arabic sample", rtl=True)
            en = gr.Textbox(value=sample_en0, label="English sample")
        with gr.Row():
            query = gr.Textbox(label="Search fonts", placeholder="Tajawal, Kufi…", scale=2)
            only = gr.Radio(FONT_SHOW, value="all", label="Show", scale=3)
        gal = gr.Gallery(fontlib.gallery(sample_ar0, sample_en0), columns=2, height=560, object_fit="contain",
                         allow_preview=False, show_label=True, label="Click a font to use it", elem_classes="font-gal")
        with gr.Row(equal_height=True):
            folder = gr.Textbox(value=fontlib.get_folder(), label="My fonts folder (on this computer)",
                                placeholder=r"C:\Users\me\Documents\Fonts", scale=3)
            scan = gr.Button("🔄 Scan folder", scale=1, min_width=130)
        add = gr.File(file_count="multiple", file_types=[".ttf", ".otf"], label="…or add font files (.ttf / .otf)",
                      height=110)
        info = gr.Markdown(f"{len(fontlib.families())} fonts available.")

    def shown(q, only_):
        return [name for _, name in fontlib.gallery("", "", q, only_, limit=60)]

    def refresh(a, e, q, only_, sel):
        return fontlib.gallery(a, e, q, only_, selected=sel or "")

    def pick(q, only_, evt: gr.SelectData):
        names = shown(q, only_)
        name = names[evt.index] if 0 <= evt.index < len(names) else ""
        return "" if name == fontlib.DEFAULT_NAME else name

    def rescan(path, a, e, q, only_, sel):
        path = fontlib.set_folder(path)
        if path and not os.path.isdir(path):
            msg = f"⚠️ Folder not found: `{path}`"
        else:
            fontlib.families(refresh=True)
            mine = sum(1 for f in fontlib.families() if f["source"] == "folder")
            msg = f"✅ {len(fontlib.families())} fonts available" + (f" — {mine} from your folder." if path else ".")
        return gr.update(choices=fontlib.choices()), refresh(a, e, q, only_, sel), msg

    def added(files, a, e, q, only_, sel):
        n = fontlib.add_files(files)
        fontlib.families(refresh=True)
        return (gr.update(choices=fontlib.choices()), refresh(a, e, q, only_, sel),
                f"✅ Added {n} font file{'s' if n != 1 else ''} — they stay in the app (Documents › Video Studio › fonts).",
                None)

    look = [ar, en, query, only, font]
    gr.on(triggers=[ar.change, en.change, query.change, only.change, font.change], fn=refresh, inputs=look,
          outputs=gal, trigger_mode="always_last", show_progress="hidden")
    gal.select(pick, [query, only], font)
    scan.click(rescan, [folder] + look, [font, gal, info])
    folder.submit(rescan, [folder] + look, [font, gal, info])
    add.upload(added, [add] + look, [font, gal, info, add])
    return dict(font=font)


def ending_tab(note="", rtl=True):
    with gr.Tab("🔚 Ending"):
        with gr.Column(elem_classes="pane"):
            gr.Markdown("**Ending card** — teases the next episode" + (f"\n\n{note}" if note else ""))
            e_intro = gr.Textbox(label="Small intro line", rtl=rtl)
            e_q = gr.Textbox(lines=3, max_lines=4, label="Question (1–3 lines, tags allowed)", rtl=rtl)
            e_cta = gr.Textbox(label="Call to action", rtl=rtl)
    return e_intro, e_q, e_cta


def shared_fields(st, ending):
    """Shared controls in SHARED_KEYS order."""
    return [st["theme"], st["lang"], st["music"], st["music_gain"], st["music_file"], st["voice_file"],
            st["voice_offset"], st["voice_gain"], st["handle"], st["font_file"], st["fps"], *ending,
            st["intro_sound"], st["tick_sound"], st["tick_gain"]]


def preview_panel(tpl, posts=False, words_video=False, idiom_cards=False, torn_pad=False):
    """Right column: live picture / video, time slider and all render buttons — always visible. posts=True adds
    the 🖼️ Image posts preview, shown there instead while that sub-tab is open (post_col / video_col);
    words_video=True adds a second full preview for the 🎬 Words video sub-tab (`wv` = its own panel dict, in
    `wv_col`); idiom_cards=True one for the 🃏 Idiom cards sub-tab (`ic`, in `ic_col`); torn_pad=True one for the
    📄 Torn pad sub-tab (`tp`, in `tp_col`)."""
    extra = {}
    with gr.Column(scale=2, min_width=340, elem_classes="preview-col"):
        if posts:
            with gr.Column(visible=False) as post_col:
                with gr.Tabs(selected="pic") as post_tabs:
                    with gr.Tab("🖼️ Post preview", id="pic"):
                        post_img = gr.Image(type="pil", format="png", height=POST_H, show_label=False,
                                            interactive=False)
                    with gr.Tab("🎞️ Video", id="vid"):
                        post_vid = gr.Video(height=POST_H, show_label=False, autoplay=True)
                post_info = gr.Markdown(elem_classes="info-line")
            extra = dict(post_col=post_col, post_img=post_img, post_info=post_info, post_tabs=post_tabs,
                         post_vid=post_vid)
        if words_video:
            with gr.Column(visible=False) as wv_col:
                extra["wv"] = _preview_widgets("wordsvideo")
            extra["wv_col"] = wv_col
        if idiom_cards:
            with gr.Column(visible=False) as ic_col:
                extra["ic"] = _preview_widgets("idiomcards")
            extra["ic_col"] = ic_col
        if torn_pad:
            with gr.Column(visible=False) as tp_col:
                extra["tp"] = _preview_widgets("tornpad")
            extra["tp_col"] = tp_col
        with gr.Column(visible=True) as video_col:
            main = _preview_widgets(tpl)
    return dict(main, video_col=video_col, **extra)


def _preview_widgets(tpl):
    """One set of preview widgets + its actions (live picture, video, time slider, motion / render / stop)."""
    preview, render, save, load, example, clip = make_actions(tpl)
    with gr.Tabs(selected="pic") as out_tabs:
        with gr.Tab("🖼️ Live preview", id="pic"):
            img = gr.Image(label="Preview", type="pil", format="png", height=PREVIEW_H, show_label=False,
                           interactive=False)
        with gr.Tab("🎞️ Video", id="vid"):
            vid = gr.Video(label="Video", height=PREVIEW_H, show_label=False, autoplay=True)
    with gr.Row(equal_height=True, elem_classes="opt-row"):
        safe = gr.Checkbox(value=False, label="Safe zone", container=False, min_width=110)
        auto = gr.Checkbox(value=True, label="Live update", container=False, min_width=110)
        pv_btn = gr.Button("🔄 Refresh", size="sm", min_width=90)
    t = gr.Slider(0, 60, value=3.0, step=0.1, label="Preview time (s)")
    with gr.Row(equal_height=True):
        clip_btn = gr.Button("▶️ Quick motion (6 s)", min_width=130)
        rd_btn = gr.Button("🎬 Render video", variant="primary", min_width=130)
        stop_btn = gr.Button("⏹ Stop", variant="stop", min_width=80, scale=0)
    info = gr.Markdown(elem_classes="info-line")
    busy = gr.State(False)  # True while a clip / video is being made
    return dict(busy=busy, img=img, vid=vid, tabs=out_tabs, t=t, safe=safe, auto=auto, pv=pv_btn, clip=clip_btn, rd=rd_btn,
                stop=stop_btn, info=info, fns=(preview, render, save, load, example, clip))


def wire(proj, pv, fields):
    preview, render, save, load, example, clip = pv["fns"]
    pv_in = [pv["t"], pv["safe"]] + fields
    pv_out = [pv["img"], pv["info"], pv["t"], pv["tabs"]]

    def show_picture(*args):
        return (*preview(*args), gr.update(selected="pic"))

    def auto_preview(on, busy, *args):
        if not on:
            return gr.update(), gr.update(), gr.update(), gr.update()
        try:
            img, msg, slider, tab = show_picture(*args)
        except Exception as e:  # half-typed input: keep the last good picture
            return gr.update(), (gr.update() if busy else f"⚠️ {_msg(e)}"), gr.update(), gr.update()
        if busy:  # keep the video tab and the progress message while rendering
            return img, gr.update(), slider, gr.update()
        return img, msg, slider, tab

    btns = [pv["clip"], pv["rd"]]
    start_out = [pv["busy"], pv["tabs"], *btns, pv["info"]]
    work_out = [pv["vid"], pv["info"], pv["busy"], pv["tabs"], *btns]

    def start(label):
        def fn(request: gr.Request):
            if not _claim(request):  # double-click / second press while a video is being made
                raise gr.Error("Already working on a video — please wait for it to finish.", duration=4)
            return (True, gr.update(selected="vid"), gr.update(interactive=False), gr.update(interactive=False),
                    f"⏳ {label}… You can keep editing; it uses the settings from when you pressed the button.")
        return fn

    def run(fn, request, *args, **kw):
        """Run clip/render; whatever happens, unlock the buttons and say how it went."""
        _bind(request)
        try:
            out, msg = fn(*args, **kw)
            return out, msg, False, gr.update(selected="vid"), gr.update(interactive=True), gr.update(interactive=True)
        except Exception as e:
            if isinstance(e, RenderStopped) or _stop_wanted():
                return (gr.update(), "⏹ Stopped — nothing was saved.", False, gr.update(selected="pic"),
                        gr.update(interactive=True), gr.update(interactive=True))
            gr.Warning(_msg(e))
            return (gr.update(), f"⚠️ {_msg(e)}", False, gr.update(selected="pic"), gr.update(interactive=True),
                    gr.update(interactive=True))
        finally:
            _release(request)

    def do_clip(request: gr.Request, *args):
        return run(clip, request, *args)

    def do_render(request: gr.Request, *args, progress=gr.Progress()):
        return run(render, request, *args, progress=progress)

    # fields marked _no_preview (the ✍️ Paragraphs box, its highlights, aliases) do not change the picture
    live = [c for c in fields if not getattr(c, "_no_preview", False)]
    gr.on(triggers=[c.change for c in [pv["t"], pv["safe"], pv["auto"]] + live], fn=auto_preview,
          inputs=[pv["auto"], pv["busy"]] + pv_in, outputs=pv_out, trigger_mode="always_last", show_progress="hidden")
    proj["ex"].click(example, None, fields)
    proj["open"].upload(load, proj["open"], fields)
    proj["save"].click(save, fields, pv["info"])
    pv["pv"].click(show_picture, pv_in, pv_out)
    # start() answers instantly (no queue) and refuses a second press; the work step always unlocks the buttons.
    pv["clip"].click(start("Making the 6-second motion preview"), None, start_out, queue=False) \
        .success(do_clip, [pv["t"]] + fields, work_out)
    pv["rd"].click(start("Rendering the full video"), None, start_out, queue=False) \
        .success(do_render, fields, work_out)
    # answers at once (no queue): the render sees the request at its next frame and ends cleanly
    pv["stop"].click(stop_job, None, pv["info"], queue=False)


# ------------------------------------------------------------------ Excel batch (Multiple Choice)
COUNT_NOTE = ("Write `{count}` where the number of questions should appear — e.g. "
              "`حصلت عليها من {count}؟` — it becomes 5 in a 5-question video and 3 in a 3-question one. "
              "It also works in the Title and Subtitle.")

BATCH_HELP = """**Make many videos from one spreadsheet.** One question per row with the columns
`Question · Option A–D · Correct · Explanation` and, optionally, `Difficulty` (Easy / Medium / Hard — shows a
badge with stars) and `Question audio · A–D audio · Explanation audio`
(English or Arabic headers — get the **template** on the right). Every video uses the design, timer, music and ending
you set in the other tabs. In the title, `{n}` becomes the video number and `{total}` the number of videos
(leave it empty to use the Title from 📝 Questions)."""


def _template_path():
    path = os.path.join(APP_PROJ_DIR, "questions_template.xlsx")
    if not os.path.isfile(path):
        try:
            items = parse_questions(TEMPLATES["mcq"][2]["mcq"]["questions"])
            batch.write_template(path, [dict(it, n=i) for i, it in enumerate(items, 1)])
        except Exception:  # openpyxl missing: no template button
            return None
    return path


def batch_tab():
    with gr.Row(equal_height=True):
        gr.Markdown(BATCH_HELP)
        tpl = _template_path()
        gr.DownloadButton("⬇️ Excel template", value=tpl, visible=bool(tpl), size="sm", min_width=130, scale=0)
    with gr.Row():
        sheet = gr.File(type="filepath", file_types=[".xlsx", ".xlsm", ".csv"], label="Questions sheet (.xlsx or .csv)",
                        height=120)
        clips = gr.File(file_count="multiple", type="filepath", file_types=["audio"], height=120,
                        label="Audio clips named in the sheet (optional)")
    folder = gr.Textbox(label="…or the folder on this computer that holds the clips (optional)",
                        placeholder=r"C:\quiz\audio")
    tab, start, count = sheet_controls("questions")
    with gr.Row():
        per = gr.Slider(1, batch.MAX_PER_VIDEO, value=5, step=1, label="Questions per video")
        title = gr.Textbox(label="Title of each video (optional)", rtl=True,
                           placeholder="اختبر معلوماتك — الجزء {n} من {total}")
    with gr.Row(equal_height=True):
        info = gr.Markdown("Upload a sheet to see how many videos it makes.")
        go = gr.Button("🎬 Render all videos", variant="primary", interactive=False, min_width=230, scale=0)
    zipb = gr.DownloadButton("📦 Download all (.zip)", visible=False, variant="primary")
    files = gr.File(label="Rendered videos — each one appears here as soon as it finishes", file_count="multiple",
                    visible=False, height=320)
    with gr.Row(equal_height=True):
        part = gr.Dropdown([], label="Preview one video in the editor", scale=2)
        load = gr.Button("📥 Load into editor", scale=1, min_width=120)
    return dict(sheet=sheet, clips=clips, folder=folder, per=per, title=title, info=info, part=part, load=load,
                go=go, files=files, zip=zipb, tab=tab, start=start, count=count)


def sheet_controls(what="questions"):
    """Which tab of the workbook, and which of its rows, a batch uses."""
    one = what[:-1]
    with gr.Row():
        tab = gr.Dropdown([], label="Sheet (tab)", visible=False, scale=2,
                          info="The workbook's tabs — pick the one that holds your " + what + ".")
        start = gr.Number(value=1, precision=0, minimum=1, label=f"Start at {one} #", scale=1,
                          info=f"1 = the first {one} in the tab")
        count = gr.Number(value=0, precision=0, minimum=0, label=f"How many {what}", scale=1,
                          info="0 = all of them (from the start one)")
    return tab, start, count


def fill_tabs(sheet):
    """After an upload: list the workbook's tabs (hidden for a CSV file)."""
    names = batch.sheet_names(sheet) if sheet else []
    return gr.update(choices=names, value=names[0] if names else None, visible=len(names) > 1)


def range_note(items, what, start, count):
    s = max(1, int(start or 1))
    if s == 1 and not int(count or 0):
        return ""
    if not items:
        return f"_Nothing from {what[:-1]} #{s} on._\n\n"
    return f"_Using {what} {s}–{s + len(items) - 1}._\n\n"


def _read_batch(sheet, clips, folder, tab=None, start=1, count=0):
    if not sheet:
        raise ValueError("Upload a questions sheet first.")
    return batch.load_sheet(sheet, clips or [], folder or "", tab, start, count)


def wire_batch(xl, pv, fields, m_qs, m_narr, m_title):
    inputs = [xl["sheet"], xl["clips"], xl["folder"], xl["per"], xl["tab"], xl["start"], xl["count"]]

    def check(sheet, clips, folder, per, tab, start, count):
        off = gr.update(value="🎬 Render all videos", interactive=False)
        if not sheet:
            return "Upload a sheet to see how many videos it makes.", gr.update(choices=[], value=None), off
        try:
            items, problems = _read_batch(sheet, clips, folder, tab, start, count)
        except Exception as e:
            return f"⚠️ {_msg(e)}", gr.update(choices=[], value=None), off
        parts = batch.split(items, per)
        choices = [(f"Video {k} — {len(p)} questions (rows {p[0]['row']}–{p[-1]['row']})", k)
                   for k, p in enumerate(parts, 1)]
        n = len(parts)
        go = gr.update(value=f"🎬 Render all {n} video{'s' if n != 1 else ''}" if n else "🎬 Render all videos",
                       interactive=bool(n))
        return (range_note(items, "questions", start, count) + batch.summary(items, problems, per),
                gr.update(choices=choices, value=1 if choices else None), go)

    def load_part(sheet, clips, folder, per, tab, start, count, k, title_tpl, cur_title):
        try:
            items, _ = _read_batch(sheet, clips, folder, tab, start, count)
            parts = batch.split(items, per)
            k = int(k or 1)
            if not 1 <= k <= len(parts):
                raise ValueError("Pick a video to preview.")
            chunk = parts[k - 1]
            narr = batch.narration_files(chunk, os.path.join(OUT_DIR, "_batch_preview", f"video_{k:02d}"))
        except Exception as e:
            raise gr.Error(_msg(e))
        new_title = batch.fill_title(title_tpl, k, len(parts)) if str(title_tpl or "").strip() else cur_title
        gr.Info(f"Video {k} of {len(parts)} is in the editor. 🎬 Render video makes only this one — "
                f"use 🎬 Render all in 📊 Excel batch for all {len(parts)}.", duration=8)
        return batch.questions_text(chunk), narr or None, new_title

    def start(request: gr.Request):
        if not _claim(request):
            raise gr.Error("Already working on a video — please wait for it to finish.", duration=4)
        return (True, gr.update(selected="vid"), gr.update(interactive=False), gr.update(interactive=False),
                gr.update(interactive=False), "⏳ Rendering all videos… each one appears below as soon as it is done.",
                gr.update(value=None, visible=False), gr.update(value=None, visible=False))

    def render_all(request: gr.Request, sheet, clips, folder, per, tab, start, count, title_tpl, *vals,
                   progress=gr.Progress()):
        def plan():
            items, problems = _read_batch(sheet, clips, folder, tab, start, count)
            parts = batch.split(items, per)
            if not parts:
                raise ValueError("The sheet has no usable questions." + (f" First problem: {problems[0]}" if problems else ""))
            base = values_to_project("mcq", vals)
            out_dir = os.path.join(OUT_DIR, f"batch_{_stamp()}")
            os.makedirs(out_dir, exist_ok=True)
            total = len(parts)
            tpl = title_tpl if str(title_tpl or "").strip() else None

            def jobs():
                taken = set()
                for k, chunk in enumerate(parts, 1):
                    name = batch.video_name(chunk, k, taken)  # the first question's text
                    yield name, batch.part_project(base, chunk, k, total, os.path.join(out_dir, f"{name} audio"), tpl)
            return out_dir, total, jobs()

        yield from _stream_batch(request, plan, progress)

    xl["sheet"].change(fill_tabs, xl["sheet"], xl["tab"], show_progress="hidden")
    gr.on(triggers=[c.change for c in inputs], fn=check, inputs=inputs, outputs=[xl["info"], xl["part"], xl["go"]],
          trigger_mode="always_last", show_progress="hidden")
    xl["load"].click(load_part, inputs + [xl["part"], xl["title"], m_title], [m_qs, m_narr, m_title])
    dep = xl["go"].click(start, None, [pv["busy"], pv["tabs"], pv["clip"], pv["rd"], xl["go"], pv["info"],
                                       xl["files"], xl["zip"]], queue=False)
    dep.success(render_all, inputs + [xl["title"]] + fields,
                [pv["vid"], pv["info"], xl["files"], xl["zip"], pv["busy"], pv["tabs"], pv["clip"], pv["rd"], xl["go"]],
                **_progress_on(dep, pv["vid"]))


# ------------------------------------------------------------------ 🖼️ Quiz Images (its own tab)
QI_DESIGNS = [("Premium Light", "light"), ("Premium Dark", "dark"), ("Islamic", "islamic"),
              ("Game Show", "gameshow"), ("Editorial", "editorial"), ("Corporate Navy", "navy"), ("Bold Band", "band"),
              ("Mesh Gradient", "mesh"), ("Quiz App", "app"), ("Luxury Sand", "luxury"),
              ("Watercolour", "watercolour"), ("Paper Cut", "papercut"), ("Zellige Tiles", "zellige"),
              ("Desert Night", "desert"), ("Explorer Map", "explorer"), ("Golden Ticket", "ticket"),
              ("Sticky Notes", "notes"),
              # the text fills the picture, margin to margin
              ("Colour Blocks", "blocks"), ("Front Page", "frontpage"), ("Highlighter", "highlight"),
              ("Chalkboard", "chalk"), ("Stone", "stone"), ("Manuscript", "manuscript"), ("Colour Wash", "wash"),
              ("Letterpress", "letterpress")]
QI_TURNS = [("Vertical, turned left ⟲", 90), ("Vertical, turned right ⟳", 270), ("Horizontal", 0),
            ("Slanted up ↗", 45), ("Slanted down ↘", 315), ("Upside down", 180)]  # the zoom text's direction
QI_LANGS = [("Automatic (by the question)", "auto"), ("Arabic", "ar"), ("English", "en")]
QI_HELP = """**One picture per question: the question and its options** (no answer, no timer), for Facebook / Instagram
posts and Stories. This tab is separate from the videos: it has its own questions and settings.
Upload an **Excel sheet** (the same template as Multiple Choice → 📊 Excel batch; the Correct column is not needed) or
**type the questions**. The pictures are numbered across all the questions: q01.png, q02.png …
Tick **several designs** in 🎨 Design to share the pictures equally between them."""

# ↑ / ↓ in the Font box (or on its ▲ ▼ buttons): the font before / after, at once (the menu itself waits for Enter).
# The focus moves to the button: the box shows a new value only when the cursor is not in it.
QI_FONT_JS = """<script>
document.addEventListener('keydown', e => {
  if ((e.key !== 'ArrowUp' && e.key !== 'ArrowDown') || !e.target.closest || !e.target.closest('#qi-font-row')) return;
  e.preventDefault();
  e.stopImmediatePropagation();
  let b = document.getElementById(e.key === 'ArrowUp' ? 'qi-font-up' : 'qi-font-down');
  if (b && b.tagName !== 'BUTTON') b = b.querySelector('button');
  if (b) { b.focus(); b.click(); }
}, true);
</script>"""


QI_OWN = "own"  # the Font menu's value for "the design's own font" (Gradio 5 shows an empty value as an empty box)


def _qi_fonts():
    """The tab's font menu: the design's own font first, then the library (Cairo by its name)."""
    rest = fontlib.choices()[1:]
    return [("The design's own font", QI_OWN), ("Cairo · عربي · English", fontlib.DEFAULT_NAME)] + rest


def _qi_step(font, by, rtl):
    """The font before (-1) / after (+1) in the menu, round the ends; for Arabic questions the fonts with no Arabic
    letters are skipped (they would all show Cairo)."""
    arabic = {f["name"] for f in fontlib.families() if f["arabic"]}
    names = [v for _, v in _qi_fonts() if v == QI_OWN or not rtl or v in arabic or v == font]
    k = names.index(font) if font in names else 0
    return names[(k + by) % len(names)]


def quiz_images_tab():
    with gr.Row(equal_height=False):
        with gr.Column(scale=3, min_width=420):
            gr.Markdown(QI_HELP)
            with gr.Tabs():
                with gr.Tab("📊 Excel sheet"):
                    with gr.Column(elem_classes="pane"):
                        with gr.Row(equal_height=True):
                            sheet = gr.File(type="filepath", file_types=[".xlsx", ".xlsm", ".csv"],
                                            label="Questions sheet (.xlsx or .csv)", height=120)
                            tpl = _template_path()
                            gr.DownloadButton("⬇️ Excel template", value=tpl, visible=bool(tpl), size="sm",
                                              min_width=130, scale=0)
                        tab, start, count = sheet_controls("questions")
                with gr.Tab("📝 Type questions"):
                    with gr.Column(elem_classes="pane"):
                        text = gr.Textbox(value=quiz_cards.EXAMPLE, lines=12, max_lines=60, rtl=True,
                                          label="Questions (used when no sheet is uploaded)",
                                          info="Question line, then 2-4 option lines. Optional difficulty line: "
                                               "! easy / ! medium / ! hard (or ! سهل / ! متوسط / ! صعب). Optional "
                                               "explanation line for the zoom text: > … Leave an "
                                               "EMPTY line between questions. Any number of questions.")
                with gr.Tab("🎨 Design"):
                    with gr.Column(elem_classes="pane"):
                        with gr.Row():
                            size = gr.Dropdown(quiz_cards.SIZE_CHOICES, value="facebook", label="Size")
                            lang = gr.Dropdown(QI_LANGS, value="auto", label="Language",
                                               info="Right-to-left, letters أ ب ج د and wording")
                        sharp = gr.Checkbox(value=False, label=f"📐 {quiz_cards.SHARP} px JPG for Facebook",
                                            info="The same picture, bigger: the largest Facebook keeps. The zoom "
                                                 "text stays clear after its compression.")
                        design = gr.CheckboxGroup(QI_DESIGNS, value=["light"], label="Designs",
                                                  info="Tick one, or several: the pictures are shared equally between "
                                                       "them, taking turns (picture 1 = the first ticked, 2 = the next …).")
                        header = gr.CheckboxGroup(quiz_cards.HEADER_PARTS, value=[k for _, k in quiz_cards.HEADER_PARTS],
                                                  label="Show at the top",
                                                  info="Untick what you don't want: its room goes to the question "
                                                       "and options. Many questions = one slim progress line.")
                        with gr.Row(elem_id="qi-font-row", equal_height=True):
                            font = gr.Dropdown(_qi_fonts(), value=QI_OWN, allow_custom_value=True, label="Font", scale=8,
                                               info="↑ ↓ on the keyboard, or ▲ ▼: the next font at once.")
                            with gr.Column(scale=0, min_width=56, elem_id="qi-font-arrows"):
                                f_up = gr.Button("▲", elem_id="qi-font-up", size="sm", min_width=48)
                                f_down = gr.Button("▼", elem_id="qi-font-down", size="sm", min_width=48)
                        with gr.Row():
                            handle = gr.Textbox(value="@Ma3loomaFast", label="Handle (bottom)",
                                                placeholder="empty = none")
                            cta = gr.Textbox(value="", rtl=True, label="Bottom line",
                                             placeholder="اكتب إجابتك في التعليقات",
                                             info="Empty = the usual line in the question's language; one space "
                                                  "= no line")
                        with gr.Row():
                            z_text = gr.Textbox(value="", lines=2, max_lines=4, label="🔍 Zoom text (optional)", scale=3,
                                                placeholder="empty = none",
                                                info="Tiny text seen only by zooming in, in the picture's font; the "
                                                     "design stays as it is. Click the preview where you want it.")
                            z_turn = gr.Dropdown(QI_TURNS, value=90, label="Its direction", scale=2, min_width=150)
                            z_size = gr.Slider(quiz_cards.ZOOM_SIZES[0], quiz_cards.ZOOM_SIZES[1],
                                               value=quiz_cards.ZOOM_SIZES[2], step=1, label="Its size (px)", scale=2,
                                               min_width=150)
                        z_expl = gr.Checkbox(value=False, label="Zoom text from the Excel sheet: each question's "
                                                                "Explanation column",
                                             info="Every picture gets its own explanation. A question with no "
                                                  "explanation gets the text typed above (or none).")
                        peek = gr.Image(type="pil", format="png", label="🔍 The zoom text, enlarged", height=130,
                                        visible=False, interactive=False)
            source = gr.Markdown("**5 questions** from the typed questions")
            go = gr.Button("🖼️ Make all the pictures", variant="primary")
            info = gr.Markdown()
            gal = gr.Gallery(label="Pictures", columns=4, height=420, visible=False, object_fit="contain")
            zp = gr.DownloadButton("📦 Download all pictures (.zip)", visible=False, variant="primary")
        with gr.Column(scale=2, min_width=340, elem_classes="preview-col"):
            gr.Markdown("**🖼️ Preview** — redrawn on every change")
            first, _ = quiz_cards.parse_text(quiz_cards.EXAMPLE)
            try:
                pic0 = quiz_cards.draw_question(first[0], 0, len(first), handle="@Ma3loomaFast", size="facebook")
            except Exception:
                pic0 = None
            img = gr.Image(value=pic0, type="pil", format="png", height=POST_H, show_label=False, interactive=False)
            pick = gr.Slider(1, 5, value=1, step=1, label="Question #")
            pinfo = gr.Markdown(elem_classes="info-line")
    return dict(sharp=sharp, z_text=z_text, z_expl=z_expl, z_turn=z_turn, z_size=z_size, z_at=gr.State(quiz_cards.ZOOM_AT),
                peek=peek, sheet=sheet, tab=tab, start=start, count=count, text=text, size=size, design=design, lang=lang,
                header=header, font=font, f_up=f_up, f_down=f_down, handle=handle, cta=cta, source=source, go=go,
                info=info, gal=gal, zip=zp, img=img, pick=pick, pinfo=pinfo, rtl=gr.State(True))


def _qi_items(sheet, tab, start, count, text):
    """The tab's questions: the sheet when one is uploaded, else the typed text. Returns (items, note)."""
    if sheet:
        items, problems = batch.load_sheet(sheet, (), "", tab, start, count, need_correct=False)
        where = "the Excel sheet" + (f" (tab {tab})" if tab else "")
    else:
        items, problems = quiz_cards.parse_text(text)
        where = "the typed questions"
    if not items:
        raise ValueError("No questions found in " + where + (": " + problems[0] if problems else "."))
    note = f"**{len(items)} question{'s' if len(items) != 1 else ''}** from {where}"
    if problems:
        note += f" · ⚠️ {len(problems)} problem{'s' if len(problems) != 1 else ''}: " + "; ".join(problems[:3])
    return items, note


def _qi_zoom(pic, zoom, sharp=False):
    """(picture with the zoom text, the text enlarged and turned to be read: as it is in the saved picture)."""
    out = quiz_cards.zoom_text(pic, **zoom)
    box = ImageChops.difference(pic, out).getbbox()
    if not box:
        return out, None
    big = quiz_cards.zoom_text(pic, sharp=True, **zoom) if sharp else out
    k = big.height / out.height
    cut = big.crop([round(v * k) for v in (max(0, box[0] - 8), max(0, box[1] - 8), min(out.width, box[2] + 8),
                                           min(out.height, box[3] + 8))])
    if zoom["angle"] % 90 == 0:
        cut = cut.rotate(-zoom["angle"], expand=True)
    return out, cut.resize((round(cut.width * 4 / k), round(cut.height * 4 / k)), Image.BICUBIC)


def _qi_opts(size, design, lang, header, handle, cta, font, z_text, z_turn, z_size, z_at, z_expl, sharp):
    looks = [v for _, v in QI_DESIGNS if v in (design or [])]  # in the menu's order
    if not looks:
        raise ValueError("Tick at least one design in 🎨 Design.")
    return looks, dict(lang=lang, handle=str(handle or "").strip(), size=size, header=header or [],
                       cta=None if cta == "" else cta, own_font=font in ("", None, QI_OWN), sharp=bool(sharp),
                       zoom=dict(text=z_text, angle=z_turn, size=z_size, at=z_at, expl=z_expl))


def wire_quiz_images(ui):
    src = [ui["sheet"], ui["tab"], ui["start"], ui["count"], ui["text"]]
    look = [ui["size"], ui["design"], ui["lang"], ui["header"], ui["handle"], ui["cta"], ui["font"], ui["z_text"],
            ui["z_turn"], ui["z_size"], ui["z_at"], ui["z_expl"], ui["sharp"]]
    shown = [ui["img"], ui["pick"], ui["pinfo"], ui["source"], ui["rtl"], ui["peek"]]

    def preview(k, sheet, tab, start, count, text, size, design, lang, header, handle, cta, font, z_text, z_turn, z_size,
                z_at, z_expl, sharp):
        try:
            items, note = _qi_items(sheet, tab, start, count, text)
            n = len(items)
            k = max(1, min(int(k or 1), n))
            looks, opts = _qi_opts(size, design, lang, header, handle, cta, font, z_text, z_turn, z_size, z_at,
                                   z_expl, sharp)
            zoom, peek = quiz_cards.zoom_for(items[k - 1], opts.pop("zoom")), None
            sharp = opts.pop("sharp")  # the preview itself stays small and quick
            set_font("" if opts["own_font"] else font)
            look = looks[(k - 1) % len(looks)]
            pic = quiz_cards.draw_question(items[k - 1], k - 1, n, look=look, **opts)
            if zoom:
                own = quiz_cards.own_font_file(look) if opts["own_font"] else None
                pic, peek = _qi_zoom(pic, dict(zoom, font=own), sharp)
        except Exception as e:
            return gr.update(), gr.update(), f"⚠️ {_msg(e)}", gr.update(), gr.update(), gr.update()
        w, h = quiz_cards.SIZES[size]
        k2 = quiz_cards.SHARP / max(w, h)
        dims = f"{round(w * k2)}×{round(h * k2)} JPG" if sharp else f"{w}×{h}"
        names = {v: name for name, v in QI_DESIGNS}
        face = f" · {os.path.splitext(os.path.basename(str(font)))[0]}" if not opts["own_font"] else ""
        if len(looks) > 1:
            note += "  \n🎨 " + " · ".join(f"{names[v]} **{len(range(j, n, len(looks)))}**" for j, v in enumerate(looks))
        if z_expl:
            note += f"  \n🔍 Zoom text: **{sum(1 for q in items if q.get('expl'))} of {n}** questions have an explanation"
        return (pic, gr.update(maximum=max(2, n)), f"Question {k} of {n} · {names[look]}{face} · {dims}", note,
                quiz_cards.core.is_rtl(items[k - 1]["q"]), gr.update(value=peek, visible=peek is not None))

    def place(size, evt: gr.SelectData):
        """A click on the preview -> the zoom text's place, as a share of the width and height."""
        w, h = quiz_cards.SIZES[size]
        return evt.index[0] / w, evt.index[1] / h

    def make(sheet, tab, start, count, text, size, design, lang, header, handle, cta, font, z_text, z_turn, z_size, z_at,
             z_expl, sharp, progress=gr.Progress()):
        try:
            items, note = _qi_items(sheet, tab, start, count, text)
            looks, opts = _qi_opts(size, design, lang, header, handle, cta, font, z_text, z_turn, z_size, z_at,
                                   z_expl, sharp)
            set_font("" if opts["own_font"] else font)
            out_dir = os.path.join(OUT_DIR, f"quiz_images_{_stamp()}")
            paths = quiz_cards.make_images(items, out_dir, lambda x: progress(x, desc="Drawing the pictures…"),
                                           looks=looks, **opts)
            path = os.path.join(out_dir, os.path.basename(out_dir) + ".zip")
            with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:  # already compressed
                for p in paths:
                    z.write(p, os.path.basename(p))
        except Exception as e:
            raise gr.Error(_msg(e))
        return (gr.update(value=paths, visible=True), gr.update(value=path, visible=True),
                f"✅ **{len(paths)} pictures** saved in `{_where(out_dir)}`")

    ui["sheet"].change(fill_tabs, ui["sheet"], ui["tab"])
    # the slider by .input (the user's moves only): preview() sets its maximum, which must not call it again
    gr.on(triggers=[ui["pick"].input] + [c.change for c in src + look], fn=preview, inputs=[ui["pick"]] + src + look,
          outputs=shown, trigger_mode="always_last", show_progress="hidden")
    ui["img"].select(place, ui["size"], ui["z_at"], show_progress="hidden")
    for btn, by in ((ui["f_up"], -1), (ui["f_down"], 1)):
        btn.click(lambda f, r, by=by: _qi_step(f, by, r), [ui["font"], ui["rtl"]], ui["font"], queue=False,
                  show_progress="hidden")
    ui["go"].click(make, src + look, [ui["gal"], ui["zip"], ui["info"]])


# ------------------------------------------------------------------ Excel batch (Timeline Collision)
TL_BATCH_HELP = """**One row = one video.** Write 2-5 countries (Arabic or English names) and their areas per row,
plus — optionally — the hook, doubt word («مستحيل؟») and its subtitle, comparison title, reveal, intro (`hook` / `vs`), map style (`auto` / `overlay` / `tiles` / `side`),
guess (`yes` / `no`) and the ending question. Empty hook / reveal cells are written automatically from the numbers.
Every video uses the theme, music, handle and ending you set in the other tabs. Get the **template** (10 ready
comparisons) on the right."""


def _tl_template_path():
    path = os.path.join(APP_PROJ_DIR, "countries_template.xlsx")
    if not os.path.isfile(path):
        try:
            tl_batch.write_template(path)
        except Exception:  # openpyxl missing: no template button
            return None
    return path


def tl_batch_tab():
    with gr.Row(equal_height=True):
        gr.Markdown(TL_BATCH_HELP)
        tpl = _tl_template_path()
        gr.DownloadButton("⬇️ Excel template", value=tpl, visible=bool(tpl), size="sm", min_width=130, scale=0)
    sheet = gr.File(type="filepath", file_types=[".xlsx", ".xlsm", ".csv"], label="Videos sheet (.xlsx or .csv)",
                    height=120)
    tab, start, count = sheet_controls("videos")
    with gr.Row(equal_height=True):
        info = gr.Markdown("Upload a sheet to see how many videos it makes.")
        go = gr.Button("🎬 Render all videos", variant="primary", interactive=False, min_width=230, scale=0)
    zipb = gr.DownloadButton("📦 Download all (.zip)", visible=False, variant="primary")
    files = gr.File(label="Rendered videos — each one appears here as soon as it finishes", file_count="multiple",
                    visible=False, height=320)
    with gr.Row(equal_height=True):
        part = gr.Dropdown([], label="Preview one video in the editor", scale=2)
        load = gr.Button("📥 Load into editor", scale=1, min_width=120)
    return dict(sheet=sheet, info=info, go=go, files=files, zip=zipb, part=part, load=load, tab=tab, start=start,
                count=count)


def wire_tl_batch(xl, pv, fields):
    inputs = [xl["sheet"], xl["tab"], xl["start"], xl["count"]]

    def read(sheet, tab, start, count):
        if not sheet:
            raise ValueError("Upload a videos sheet first.")
        return tl_batch.load_sheet(sheet, tab, start, count)

    def check(sheet, tab, start, count):
        off = gr.update(value="🎬 Render all videos", interactive=False)
        if not sheet:
            return "Upload a sheet to see how many videos it makes.", gr.update(choices=[], value=None), off
        try:
            specs, problems = read(sheet, tab, start, count)
        except Exception as e:
            return f"⚠️ {_msg(e)}", gr.update(choices=[], value=None), off
        choices = [(f"Video {k} — row {sp['row']}: {tl_batch.file_name(sp, k)[3:].replace('_', ' ')}", k)
                   for k, sp in enumerate(specs, 1)]
        n = len(specs)
        go = gr.update(value=f"🎬 Render all {n} video{'s' if n != 1 else ''}" if n else "🎬 Render all videos",
                       interactive=bool(n))
        return (range_note(specs, "videos", start, count) + tl_batch.summary(specs, problems),
                gr.update(choices=choices, value=1 if choices else None), go)

    def load_part(sheet, tab, start, count, k, *vals):
        try:
            specs, _ = read(sheet, tab, start, count)
            k = int(k or 1)
            if not 1 <= k <= len(specs):
                raise ValueError("Pick a video to preview.")
            project = tl_batch.to_project(values_to_project("timeline", vals), specs[k - 1])
        except Exception as e:
            raise gr.Error(_msg(e))
        gr.Info(f"Video {k} of {len(specs)} is in the editor. 🎬 Render video makes only this one — "
                f"use 🎬 Render all in 📊 Excel batch for all {len(specs)}.", duration=8)
        return project_to_values(project, "timeline")

    def start(request: gr.Request):
        if not _claim(request):
            raise gr.Error("Already working on a video — please wait for it to finish.", duration=4)
        return (True, gr.update(selected="vid"), gr.update(interactive=False), gr.update(interactive=False),
                gr.update(interactive=False), "⏳ Rendering all videos… each one appears below as soon as it is done.",
                gr.update(value=None, visible=False), gr.update(value=None, visible=False))

    def render_all(request: gr.Request, sheet, tab, start, count, *vals, progress=gr.Progress()):
        def plan():
            specs, problems = read(sheet, tab, start, count)
            if not specs:
                raise ValueError("The sheet has no usable rows." + (f" First problem: {problems[0]}" if problems else ""))
            base = values_to_project("timeline", vals)
            lang = base.get("settings", {}).get("language") or "ar"
            out_dir = os.path.join(OUT_DIR, f"batch_timeline_{_stamp()}")
            os.makedirs(out_dir, exist_ok=True)
            jobs = ((tl_batch.file_name(sp, k, lang), tl_batch.to_project(base, sp)) for k, sp in enumerate(specs, 1))
            return out_dir, len(specs), jobs

        yield from _stream_batch(request, plan, progress)

    xl["sheet"].change(fill_tabs, xl["sheet"], xl["tab"], show_progress="hidden")
    gr.on(triggers=[c.change for c in inputs], fn=check, inputs=inputs, outputs=[xl["info"], xl["part"], xl["go"]],
          trigger_mode="always_last", show_progress="hidden")
    xl["load"].click(load_part, inputs + [xl["part"]] + fields, fields)
    dep = xl["go"].click(start, None, [pv["busy"], pv["tabs"], pv["clip"], pv["rd"], xl["go"], pv["info"],
                                       xl["files"], xl["zip"]], queue=False)
    dep.success(render_all, inputs + fields,
                [pv["vid"], pv["info"], xl["files"], xl["zip"], pv["busy"], pv["tabs"], pv["clip"], pv["rd"], xl["go"]],
                **_progress_on(dep, pv["vid"]))


# ------------------------------------------------------------------ English Words
VC_ITEMS_HELP = """**One item per block, an empty line between items** (max 10). Start each line with a key:
`type:` word / guess / reverse / mistake / proverb / idiom / list (optional — worked out from the lines) ·
`word:` the word, phrase, proverb or idiom (`right:` the correct sentence of a mistake) · `ipa:` /prəˈnʌnsiˈeɪʃn/ ·
`pos:` noun • اسم · `meaning:` · `example:` (put \\*stars\\* around words to choose what is highlighted) ·
`example_ar:` · `also:` similar words, comma separated · `wrong:` the wrong sentence · `literal:` the literal meaning ·
`equivalent:` the Arabic proverb · `note:` · `question:` your own question · `recap:` short meaning for the recap ·
`group:` an item from another group (mixed videos).
Guess options are lines starting with `-`; put `*` after the correct one.
**Word list** (several words on one page, read one after another): `type: list`, optional `title:` / `subtitle:`,
then one line per word (up to 6): `- Airport = مطار` or `- Airport = /ˈeəpɔːt/ = مطار`; an optional
`example: …` line right under a word = its sample sentence (shown after the word: 📃 Word list → Sample sentences)."""
VC_AUDIO_HELP = """**Your own audio per item.** Name each clip after its item: `w1` = item 1 (the word, proverb or
correct sentence — it plays when it appears and the 🔊 icon animates) · `w1e` = item 1's example sentence ·
`w1_1`, `w1_2` … = word 1, word 2 … of a word list in item 1 (each word lights up while its clip plays) ·
`w1_1e`, `w1_2e` … = the sample sentence of that word.
Any audio type works (mp3, wav, m4a…). The item waits for its clips, and the music gets quieter while they play.
A voiceover for the whole video is in 🎨 Style & sound."""
VC_BATCH_HELP = """**Make many videos from one spreadsheet.** One item per row: `Group · Type · Word / Phrase · IPA ·
Part of speech · Meaning · Example · Example (Arabic) · Similar words · Option A–D · Correct · Wrong sentence ·
Literal meaning · Arabic equivalent · Note · Question · Recap · Audio · Example audio · Page title · Page subtitle`
(English or Arabic headers — get
the **template** on the right, it has an example of every group and type). Every video uses the design, timing,
music and ending you set in the other tabs, and the colour and theme of its own group. In the title, `{n}` becomes the
video number and `{total}` the number of videos (empty = automatic title per group)."""


def _vc_template_path():
    path = os.path.join(APP_PROJ_DIR, "words_template.xlsx")
    if not os.path.isfile(path):
        try:
            vocab_batch.write_template(path)
        except Exception:  # openpyxl missing: no template button
            return None
    return path


def vc_batch_tab():
    with gr.Row(equal_height=True):
        gr.Markdown(VC_BATCH_HELP)
        tpl = _vc_template_path()
        gr.DownloadButton("⬇️ Excel template", value=tpl, visible=bool(tpl), size="sm", min_width=130, scale=0)
    with gr.Row():
        sheet = gr.File(type="filepath", file_types=[".xlsx", ".xlsm", ".csv"], label="Words sheet (.xlsx or .csv)",
                        height=120)
        clips = gr.File(file_count="multiple", type="filepath", file_types=["audio"], height=120,
                        label="Audio clips named in the sheet (optional)")
    folder = gr.Textbox(label="…or the folder on this computer that holds the clips (optional)",
                        placeholder=r"C:\english\audio")
    tab, start, count = sheet_controls("items")
    with gr.Row():
        per = gr.Slider(1, vocab_batch.MAX_ITEMS, value=5, step=1, label="Items per video",
                        info="A word-list page counts as one item")
        lsize = gr.Slider(1, vocab_batch.LIST_MAX, value=4, step=1, label="Words per list page",
                          info="Type = list rows: one word per row, this many words on one page")
    split = gr.Radio(vocab_batch.SPLIT_MODES, value="group", label="Split")
    with gr.Row():
        title = gr.Textbox(label="Title of each video (optional)", placeholder="5 Political Words — Part {n}")
        lesson0 = gr.Number(value=1, precision=0, label="First lesson number (English Lesson #{n})")
    with gr.Row(equal_height=True):
        info = gr.Markdown("Upload a sheet to see how many videos it makes.")
        go = gr.Button("🎬 Render all videos", variant="primary", interactive=False, min_width=230, scale=0)
    zipb = gr.DownloadButton("📦 Download all (.zip)", visible=False, variant="primary")
    files = gr.File(label="Rendered videos — each one appears here as soon as it finishes (a cover picture is saved "
                          "next to each)", file_count="multiple", visible=False, height=320)
    with gr.Row(equal_height=True):
        part = gr.Dropdown([], label="Preview one video in the editor", scale=2)
        load = gr.Button("📥 Load into editor", scale=1, min_width=120)
    return dict(sheet=sheet, clips=clips, folder=folder, per=per, lsize=lsize, split=split, title=title, lesson0=lesson0,
                info=info,
                go=go, files=files, zip=zipb, part=part, load=load, tab=tab, start=start, count=count)


def wire_vc_batch(xl, pv, fields):
    inputs = [xl["sheet"], xl["clips"], xl["folder"], xl["per"], xl["split"], xl["tab"], xl["start"], xl["count"],
              xl["lsize"]]

    def read(sheet, clips, folder, per, split, tab, start, count, lsize, vals):
        if not sheet:
            raise ValueError("Upload a words sheet first.")
        items, problems = vocab_batch.load_sheet(sheet, clips or [], folder or "", tab, start, count, lsize or 4)
        base = values_to_project("vocab", vals)
        g = base["vocab"].get("group") or "general"
        videos = vocab_batch.split(items, per, split or "group", g)
        return items, problems, videos, base

    def check(sheet, clips, folder, per, split, tab, start, count, lsize, *vals):
        off = gr.update(value="🎬 Render all videos", interactive=False)
        if not sheet:
            return "Upload a sheet to see how many videos it makes.", gr.update(choices=[], value=None), off
        try:
            items, problems, videos, base = read(sheet, clips, folder, per, split, tab, start, count, lsize, vals)
        except Exception as e:
            return f"⚠️ {_msg(e)}", gr.update(choices=[], value=None), off
        g, gname = base["vocab"].get("group") or "general", base["vocab"].get("group_name") or ""
        choices = [(f"Video {k} — {vocab_batch.group_label(v, g, gname)}, {len(v['items'])} items "
                    f"(rows {v['items'][0]['row']}–{v['items'][-1].get('row_end', v['items'][-1]['row'])})", k)
                   for k, v in enumerate(videos, 1)]
        n = len(videos)
        go = gr.update(value=f"🎬 Render all {n} video{'s' if n != 1 else ''}" if n else "🎬 Render all videos",
                       interactive=bool(n))
        return (range_note(items, "items", start, count) + vocab_batch.summary(items, problems, videos, g, gname),
                gr.update(choices=choices, value=1 if choices else None), go)

    def load_part(sheet, clips, folder, per, split, tab, start, count, lsize, k, title_tpl, lesson0, *vals):
        try:
            items, problems, videos, base = read(sheet, clips, folder, per, split, tab, start, count, lsize, vals)
            k = int(k or 1)
            if not 1 <= k <= len(videos):
                raise ValueError("Pick a video to preview.")
            proj = vocab_batch.part_project(base, videos[k - 1], k, len(videos),
                                            os.path.join(OUT_DIR, "_batch_preview", f"words_{k:02d}"),
                                            lesson_n=int(lesson0 or 1) + k - 1, title=title_tpl or None)
        except Exception as e:
            raise gr.Error(_msg(e))
        gr.Info(f"Video {k} of {len(videos)} is in the editor. 🎬 Render video makes only this one — "
                f"use 🎬 Render all in 📊 Excel batch for all {len(videos)}.", duration=8)
        return project_to_values(proj, "vocab")

    def start(request: gr.Request):
        if not _claim(request):
            raise gr.Error("Already working on a video — please wait for it to finish.", duration=4)
        return (True, gr.update(selected="vid"), gr.update(interactive=False), gr.update(interactive=False),
                gr.update(interactive=False), "⏳ Rendering all videos… each one appears below as soon as it is done.",
                gr.update(value=None, visible=False), gr.update(value=None, visible=False))

    def render_all(request: gr.Request, sheet, clips, folder, per, split, tab, start, count, lsize, title_tpl, lesson0,
                   *vals, progress=gr.Progress()):
        def plan():
            items, problems, videos, base = read(sheet, clips, folder, per, split, tab, start, count, lsize, vals)
            if not videos:
                raise ValueError("The sheet has no usable rows." + (f" First problem: {problems[0]}" if problems else ""))
            g, gname = base["vocab"].get("group") or "general", base["vocab"].get("group_name") or ""
            out_dir = os.path.join(OUT_DIR, f"batch_words_{_stamp()}")
            os.makedirs(out_dir, exist_ok=True)
            total = len(videos)
            first = int(lesson0 or 1)

            def jobs():
                taken = set()
                for k, video in enumerate(videos, 1):
                    name = vocab_batch.video_name(video, k, g, gname, taken)
                    yield name, vocab_batch.part_project(base, video, k, total, os.path.join(out_dir, f"{name} audio"),
                                                         lesson_n=first + k - 1, title=title_tpl or None)
            return out_dir, total, jobs()

        yield from _stream_batch(request, plan, progress)

    xl["sheet"].change(fill_tabs, xl["sheet"], xl["tab"], show_progress="hidden")
    gr.on(triggers=[c.change for c in inputs], fn=check, inputs=inputs + fields,
          outputs=[xl["info"], xl["part"], xl["go"]], trigger_mode="always_last", show_progress="hidden")
    xl["load"].click(load_part, inputs + [xl["part"], xl["title"], xl["lesson0"]] + fields, fields)
    dep = xl["go"].click(start, None, [pv["busy"], pv["tabs"], pv["clip"], pv["rd"], xl["go"], pv["info"],
                                       xl["files"], xl["zip"]], queue=False)
    dep.success(render_all, inputs + [xl["title"], xl["lesson0"]] + fields,
                [pv["vid"], pv["info"], xl["files"], xl["zip"], pv["busy"], pv["tabs"], pv["clip"], pv["rd"], xl["go"]],
                **_progress_on(dep, pv["vid"]))


# ------------------------------------------------------------------ English Words: 📃 Word list from Excel + ElevenLabs
WL_IMPORT_HELP = ("**📥 Words from Excel** — one word per row: **English | Arabic | IPA | Sample sentence | Title | "
                  "Subtitle | English meaning** (all but English and Arabic optional; headers in English or "
                  "Arabic, or none: A–F in this order). With a sentence, it is shown after the word (📃 Sample sentences style), the word "
                  "highlighted, read aloud too. A **Title** (+ Subtitle) written once goes on to the next pages until "
                  "a new one; a page takes the one in effect at its first word. Any number of words: they are cut "
                  "into pages, and the pages into videos — or into 🖼️ image posts (below). An **English "
                  "meaning** column (English meaning / Definition / التعريف) puts the meaning in English on the "
                  "posts too, under the word or idiom. Several Arabic meanings in one cell: split them with "
                  "**|** (متين | مُعمّر | دائم) — the posts show a bar between them.")

POSTS_HELP = ("**🖼️ Image posts** — every page of a words sheet as a **square 1080×1080 picture** (Instagram / "
              "Facebook post, carousel slide): the words, their IPA, English meaning and Arabic meaning. The same "
              "Excel as 📃 Word list (template tab **Image posts**): **English | Arabic | IPA | English meaning | "
              "Title | Subtitle**; several Arabic meanings in one cell split by **|**. With English meanings, 3–4 "
              "idioms per post read best.")


def _wl_template_path():
    path = os.path.join(APP_PROJ_DIR, "word_list_template.xlsx")
    if not os.path.isfile(path):
        try:
            word_import.write_template(path)
        except Exception:  # openpyxl missing: no template button
            return None
    return path


def wl_import_ui():
    gr.Markdown("---")
    with gr.Row(equal_height=True):
        gr.Markdown(WL_IMPORT_HELP)
        tpl = _wl_template_path()
        gr.DownloadButton("⬇️ Excel template", value=tpl, visible=bool(tpl), size="sm", min_width=130, scale=0)
    sheet = gr.File(type="filepath", file_types=[".xlsx", ".xlsm", ".csv"], label="Words sheet (.xlsx or .csv)",
                    height=110)
    tab = gr.Dropdown([], label="Sheet (tab)", visible=False, info="The workbook's tabs — pick the one with the words.")
    with gr.Row():
        per = gr.Slider(1, vocab_batch.LIST_MAX, value=5, step=1, label="Words per page")
        pages = gr.Slider(1, vocab_batch.MAX_ITEMS, value=4, step=1, label="Pages per video",
                          info="Pages are filled in order: only the last page / video gets what is left")
    with gr.Row():
        title = gr.Textbox(label="Page title (optional)", placeholder="Words in the News",
                           info="For pages without a Title in the sheet · {n} = the page number · empty = the "
                                "title of the group")
        sub = gr.Textbox(label="Page subtitle (optional)", placeholder="كلمات من الأخبار", rtl=True)
    voice = gr.Checkbox(value=True, label="🎙️ Make the voice of every word with my ElevenLabs voice",
                        info="Uses 🔑 ElevenLabs voice in 📖 English Texts → ✍️ Paragraphs. Each word costs credits "
                             "only once (it is kept on this computer).")
    info = gr.Markdown("Upload a sheet to see how many pages and videos it makes.")
    with gr.Row(equal_height=True):
        part = gr.Dropdown([], label="Video to put in the editor", scale=2)
        load = gr.Button("📥 Put it in the editor", scale=1, min_width=150)
        go = gr.Button("🎬 Render all videos", variant="primary", interactive=False, scale=1, min_width=200)
    zipb = gr.DownloadButton("📦 Download all (.zip)", visible=False, variant="primary")
    files = gr.File(label="Rendered videos — each one appears here as soon as it finishes", file_count="multiple",
                    visible=False, height=260)
    return dict(sheet=sheet, tab=tab, per=per, pages=pages, title=title, sub=sub, voice=voice, info=info, part=part,
                load=load, go=go, zip=zipb, files=files)


def posts_ui():
    """🖼️ Image posts sub-tab (English Words): its own projects and sheet, then the pictures (the post designs) and the
    same pictures as videos."""
    with gr.Row(elem_classes="pj-row"):
        pj_name = gr.Dropdown(pj_names(), value=None, allow_custom_value=True, label="My project", scale=3,
                              info="Write a name + 💾, or pick a saved one + 📂: the sheet and every setting come back")
        pj_save = gr.Button("💾 Save project", min_width=130, scale=1)
        pj_open = gr.Button("📂 Open project", min_width=130, scale=1)
    with gr.Row():
        sheet = gr.File(type="filepath", file_types=[".xlsx", ".xlsm", ".csv"], label="Words sheet (.xlsx or .csv)",
                        height=110, scale=2)
        # allow_custom_value: for a moment a new workbook still comes with the old one's tab — not an error
        tab = gr.Dropdown([], label="Sheet (tab)", visible=False, scale=1, allow_custom_value=True,
                          info="The workbook's tabs — pick the one with the words.")
    with gr.Tabs():
        with gr.Tab("🖼️ Pictures"):
            with gr.Row(equal_height=True):
                gr.Markdown(POSTS_HELP)
                tpl = _wl_template_path()
                gr.DownloadButton("⬇️ Excel template", value=tpl, visible=bool(tpl), size="sm", min_width=130, scale=0)
            with gr.Row():
                title = gr.Textbox(label="Post title (optional)", placeholder="Everyday Idioms",
                                   info="For posts without a Title in the sheet · {n} = the post number")
                sub = gr.Textbox(label="Post subtitle (optional)", placeholder="تعابير يومية", rtl=True)
            with gr.Row():
                p_style = gr.Dropdown(word_posts.STYLES, value=word_posts.STYLES[0][1], label="Design",
                                      info="📱 = like a top learning app: Word list = one clean list · Study cards = term | "
                                           "meaning · Lesson = coloured buttons + progress bar · Translate = two panes · "
                                           "Playlist · Dictionary · Daily words = calm, centred · Flashcards = coloured "
                                           "cards — then Highlighter = marker + red-pen loop · Swoosh = "
                                           "brush-pen underline · Washi tape · Soft highlight = app-style tint · "
                                           "Pencil = coloured-pencil shading · Document = the words on one page "
                                           "(page-icon look) · Sky cards = light-blue rows (best with Sky page colours) · "
                                           "Swiss = strict grid, big numbers · Chat = a messaging-app screen · "
                                           "Torn paper = blue torn edges, red Arabic, centred · Colour match = every word on its own "
                                           "colour mark (pastel, watercolour, crayon, paper tape, ink wash), its Arabic in "
                                           "the same colour")
                p_pal = gr.Dropdown(word_posts.palette_choices(), value="own", label="Colours",
                                    info="✨ = the whole picture in new colours: page, English, highlight and Arabic · "
                                         "the others recolour the marks (marker, strokes, tape, torn paper, clouds)")
            with gr.Row():
                p_font = gr.Dropdown(word_posts.FONT_CHOICES, value=0, label="Fonts",
                                     info="10 ready English + Arabic pairs (all included, free to use) — or each design's "
                                          "own fonts. The pronunciation (IPA) keeps its own font.")
                p_lay = gr.Dropdown(word_posts.LAYOUTS, value="side", label="Arrangement",
                                    info="Side by side, or each word centred with its meaning under it. Long idioms switch "
                                         "to stacked rows by themselves (bigger type). Torn paper / Clouds / Daily words / "
                                         "Flashcards are always stacked; Chat keeps its bubbles")
            en_menu, ar_menu = word_posts.font_menus()
            with gr.Row():
                p_fen = gr.Dropdown(en_menu, value="", label="English font (any)",
                                    info="Any font of your library — also the ones added in 🎨 Style & sound → 🔤 Font "
                                         "(restart the app to see new ones)")
                p_far = gr.Dropdown(ar_menu, value="", label="Arabic font (any)",
                                    info="Any library font that writes Arabic")
            p_hl = gr.Dropdown(word_posts.WORD_HIGHLIGHTS, value="glow", label="Word highlight (Clouds · Torn paper)",
                               info="How the English word is marked: soft glow, marker, watercolour brush, solid label, "
                                    "swoosh, underline, outline box, pen circle — or none")
            with gr.Row():
                p_per = gr.Slider(1, word_posts.POST_MAX, value=4, step=1, label="Words per post")
                p_handle = gr.Textbox(label="Your handle (optional)", placeholder="@yourpage",
                                      info="Written at the bottom of every post, with the post number (1 / 5)")
            with gr.Row():
                p_prev = gr.Button("👁️ Preview the first post", min_width=150)
                p_go = gr.Button("🖼️ Make all posts", variant="primary", min_width=150)
            p_info = gr.Markdown()
            p_gal = gr.Gallery(label="Posts", columns=4, height=420, visible=False, object_fit="contain")
            p_zip = gr.DownloadButton("📦 Download all posts (.zip)", visible=False, variant="primary")
        with gr.Tab("🎬 Videos with my voice") as vid_tab:
            vid = post_videos_ui()
    return dict(pj_name=pj_name, pj_save=pj_save, pj_open=pj_open,
                sheet=sheet, tab=tab, title=title, sub=sub, p_style=p_style, p_pal=p_pal, p_per=p_per,
                p_font=p_font, p_lay=p_lay, p_fen=p_fen, p_far=p_far, p_hl=p_hl, p_handle=p_handle, p_prev=p_prev,
                p_go=p_go, p_info=p_info, p_gal=p_gal, p_zip=p_zip, vid=dict(vid, tab=vid_tab))


PV_HELP = ("**The pictures as videos**, in the design of 🖼️ Pictures: the text moves while your voice reads it. "
           "**1** pick a voice and press *Make voices* · **2** listen and approve · **3** make the videos. "
           "▶ plays a word exactly as the video does, pause included; ✏️ lets the voice say the word, its meaning or its "
           "Arabic in other words (the picture stays).")


def post_videos_ui():
    """🎬 Videos with my voice (inside 🖼️ Image posts): the table of words + this page's own sound settings. Nothing
    here is shared with the other pages."""
    s = pvoice.load(DATA_DIR)["settings"]
    gr.Markdown(PV_HELP)
    with gr.Accordion("🔑 ElevenLabs — only for this page, saved on this computer", open=not s["api_key"]) as acc:
        with gr.Row(equal_height=True):
            key = gr.Textbox(value=s["api_key"], type="password", label="ElevenLabs API key", scale=3,
                             info="elevenlabs.io → your profile → API keys")
            load_v = gr.Button("🔄 Load my voices", min_width=150, scale=1)
        with gr.Row():
            model = gr.Dropdown(el.model_choices(DATA_DIR, s["model"]), value=s["model"], allow_custom_value=True,
                                label="Model")
            speed = gr.Slider(0.7, 1.2, value=s["speed"], step=0.05, label="Speed")
        with gr.Row():
            stab = gr.Slider(0, 1, value=s["stability"], step=0.05, label="Stability",
                             info="Lower = more expressive, higher = steadier")
            sim = gr.Slider(0, 1, value=s["similarity"], step=0.05, label="Similarity to the voice")
    with gr.Row(equal_height=True, elem_classes="opt-row"):
        gr.Markdown("**The voice reads**", elem_classes="pv-lab")
        read = gr.CheckboxGroup(pvoice.PARTS, value=s["read"], container=False, show_label=False, scale=6)
        inner = gr.Slider(0, 3, value=post_video.GAP, step=0.1, label="Pause word → meaning (s)", elem_id="pv-gap", scale=4,
                          min_width=230)
    gr.HTML('<div id="pv-tab"></div>')
    data = gr.HTML(elem_id="pv-data", elem_classes="nw-hide")
    ops = gr.Textbox(elem_id="pv-ops", elem_classes="nw-hide", show_label=False, container=False)
    slow = gr.Textbox(elem_id="pv-make", elem_classes="nw-hide", show_label=False, container=False)
    gr.Markdown("**🎬 The videos**")
    with gr.Row():
        size = gr.Dropdown(post_video.SIZES, value="square", label="Size",
                           info="Square = just the picture · portrait = Facebook feed · vertical = Reels, Shorts, TikTok")
        per = gr.Number(value=1, precision=0, minimum=0, label="Posts per video",
                        info="1 = a video for every post · 0 = all posts in one video")
        motion = gr.Dropdown(post_video.MOTIONS, value="pulse", label="Movement",
                             info="What happens to the text while it is being read")
    with gr.Row():
        change = gr.Dropdown(page_moves.MOVES, value="slide", label="From page to page",
                             info="For videos with several posts")
        stay = gr.Slider(0, 5, value=1.5, step=0.1, label="Page stays after its voice (s)",
                         info="A page lasts as long as its voice + this")
        gap = gr.Slider(0, 3, value=0.6, step=0.1, label="Pause between words (s)",
                        info="On a page with several words")
    with gr.Row():
        again = gr.Dropdown(post_video.REPEATS, value="1", label="Read the audio",
                            info="Twice = the same voice again, with the pause between words in between")
        v_gain = gr.Slider(0, 2, value=1.0, step=0.05, label="Voice volume")
        sounds = gr.Checkbox(value=True, label="Soft sounds (a page moves, a word appears)")
    with gr.Row():
        music = gr.Dropdown(post_video.MUSIC, value="None", label="Background music",
                            info="It goes down by itself while the voice speaks")
        m_gain = gr.Slider(0, 2, value=1.0, step=0.05, label="Music volume")
        m_file = gr.File(type="filepath", file_types=["audio"], label="Or your own music", height=90)
    with gr.Row(elem_classes="pj-row"):
        folder = gr.Textbox(label="Put the finished videos in this folder (optional)", placeholder=r"D:\My videos",
                            scale=4, info="They land there by themselves, ready to upload — nothing to unzip")
        pick = gr.Button("📂 Choose folder", min_width=150, scale=1)
    note = gr.Markdown()
    with gr.Row():
        prev = gr.Button("▶️ Try the first video", min_width=150)
        go = gr.Button("🎬 Make the videos", variant="primary", interactive=False, min_width=200)
        halt = gr.Button("⏹ Stop", variant="stop", min_width=80, scale=0)
    zipb = gr.DownloadButton("📦 Download all (.zip)", visible=False, variant="primary")
    files = gr.File(label="Your videos — each one appears here as soon as it is ready", file_count="multiple",
                    visible=False, height=260)
    return dict(acc=acc, key=key, load_v=load_v, model=model, speed=speed, stab=stab, sim=sim, read=read, inner=inner, data=data,
                ops=ops, slow=slow, size=size, per=per, motion=motion, change=change, stay=stay, gap=gap, v_gain=v_gain,
                sounds=sounds, music=music, m_gain=m_gain, m_file=m_file, again=again, folder=folder, pick=pick, note=note,
                prev=prev, go=go, halt=halt, zip=zipb, files=files)


def wire_wl_import(ui, pv, fields, items_box, audio_box):
    inputs = [ui["sheet"], ui["tab"], ui["per"], ui["pages"]]

    def read(sheet, tab, per, pages):
        if not sheet:
            raise ValueError("Upload a words sheet first.")
        words, problems = word_import.read_words(sheet, tab or None)
        return words, problems, word_import.plan(words, per, pages)

    def first_page(videos, k):
        return 1 + sum(len(v) for v in videos[:k - 1])

    def check(sheet, tab, per, pages, voice):
        off = gr.update(value="🎬 Render all videos", interactive=False)
        if not sheet:
            return "Upload a sheet to see how many pages and videos it makes.", gr.update(choices=[], value=None), off
        try:
            words, problems, videos = read(sheet, tab, per, pages)
        except Exception as e:
            return f"⚠️ {_msg(e)}", gr.update(choices=[], value=None), off
        msg = word_import.summary(words, problems, videos, int(per or 5))
        if voice and words:
            ok, why = word_import.voice_ready(DATA_DIR)
            msg += "\n\n" + ("" if ok else "⚠️ ") + why
        choices = [(f"Video {k} — {sum(len(p) for p in v)} word{'s' if sum(len(p) for p in v) != 1 else ''} "
                    f"({word_import._rows(v)})", k)
                   for k, v in enumerate(videos, 1)]
        n = len(videos)
        go = gr.update(value=f"🎬 Render all {n} video{'s' if n != 1 else ''}" if n else "🎬 Render all videos",
                       interactive=bool(n))
        return msg, gr.update(choices=choices, value=1 if choices else None), go

    def load_part(sheet, tab, per, pages, k, title, sub, voice, progress=gr.Progress()):
        try:
            words, problems, videos = read(sheet, tab, per, pages)
            k = int(k or 1)
            if not 1 <= k <= len(videos):
                raise ValueError("Pick a video first.")
            text = word_import.video_items(videos[k - 1], title, sub, first_page(videos, k))
            clips = []
            if voice:
                clips = word_import.voice_clips(videos[k - 1], DATA_DIR,
                                                os.path.join(MEDIA_DIR, f"word_list_voice_{_stamp()}"),
                                                lambda x, d: progress(x, desc=d))
        except Exception as e:
            raise gr.Error(_msg(e))
        gr.Info(f"Video {k} of {len(videos)} is in the editor (📝 Items" + (" + 🎙️ Audio" if clips else "") + ")."
                + (f" Use 🎬 Render all for all {len(videos)}." if len(videos) > 1 else ""), duration=8)
        return text, clips

    def start(request: gr.Request):
        if not _claim(request):
            raise gr.Error("Already working on a video — please wait for it to finish.", duration=4)
        return (True, gr.update(selected="vid"), gr.update(interactive=False), gr.update(interactive=False),
                gr.update(interactive=False), "⏳ Making the voices and rendering… each video appears below when done.",
                gr.update(value=None, visible=False), gr.update(value=None, visible=False))

    def render_all(request: gr.Request, sheet, tab, per, pages, title, sub, voice, *vals, progress=gr.Progress()):
        def plan():
            words, problems, videos = read(sheet, tab, per, pages)
            if not videos:
                raise ValueError("The sheet has no usable rows." + (f" First problem: {problems[0]}" if problems else ""))
            if voice:
                ok, why = word_import.voice_ready(DATA_DIR)
                if not ok:
                    raise ValueError(why)
            base = values_to_project("vocab", vals)
            out_dir = os.path.join(OUT_DIR, f"word_lists_{_stamp()}")
            os.makedirs(out_dir, exist_ok=True)
            total = len(videos)
            try:
                lesson0 = int(float(base["vocab"].get("lesson_n") or 1))
            except (TypeError, ValueError):
                lesson0 = 1

            def jobs():
                for k, vid in enumerate(videos, 1):
                    name = f"Word list {k:02d} of {total:02d}"
                    proj = copy.deepcopy(base)
                    proj["vocab"]["items"] = word_import.video_items(vid, title, sub, first_page(videos, k))
                    proj["vocab"]["lesson_n"] = lesson0 + k - 1
                    proj["vocab"]["audio"] = []
                    if voice:
                        proj["vocab"]["audio"] = word_import.voice_clips(
                            vid, DATA_DIR, os.path.join(out_dir, f"{name} audio"),
                            lambda x, d, k=k: (check_stop(),  # ⏹ Stop works while the voices are made too
                                               progress((k - 1 + 0.15 * x) / total, desc=f"Video {k} of {total}: {d}")))
                    yield name, proj
            return out_dir, total, jobs()

        yield from _stream_batch(request, plan, progress)

    ui["sheet"].change(fill_tabs, ui["sheet"], ui["tab"], show_progress="hidden")
    gr.on(triggers=[c.change for c in inputs + [ui["voice"]]], fn=check, inputs=inputs + [ui["voice"]],
          outputs=[ui["info"], ui["part"], ui["go"]], trigger_mode="always_last", show_progress="hidden")
    ui["load"].click(load_part, inputs + [ui["part"], ui["title"], ui["sub"], ui["voice"]], [items_box, audio_box])
    dep = ui["go"].click(start, None, [pv["busy"], pv["tabs"], pv["clip"], pv["rd"], ui["go"], pv["info"],
                                       ui["files"], ui["zip"]], queue=False)
    dep.success(render_all, inputs + [ui["title"], ui["sub"], ui["voice"]] + fields,
                [pv["vid"], pv["info"], ui["files"], ui["zip"], pv["busy"], pv["tabs"], pv["clip"], pv["rd"], ui["go"]],
                **_progress_on(dep, pv["vid"]))


PJ = "imageposts"  # 🖼️ Image posts: projects/imageposts_<name>.json + its sheet and music in media/imageposts_<name>/


def _pj_clean(name):
    """A project's name as it can stand in a file name (any language)."""
    return re.sub(r'[\\/:*?"<>|\s\x00-\x1f]+', " ", str(name or "")).strip(" .")[:80].strip(" .")


def _pj_path(name):
    return os.path.join(PROJ_DIR, f"{PJ}_{name}.json")


def pj_names():
    """The saved projects, the newest first."""
    try:
        files = [f for f in os.listdir(PROJ_DIR) if f.startswith(PJ + "_") and f.endswith(".json")]
        files.sort(key=lambda f: -os.path.getmtime(os.path.join(PROJ_DIR, f)))
    except OSError:
        return []
    return [f[len(PJ) + 1:-5] for f in files]


def wire_posts_project(ui, pv):
    """💾 / 📂 of 🖼️ Image posts: the sheet, every setting of Pictures and of Videos with my voice, and the voices picked
    there. Never the API key. (The voices themselves — takes, approvals — are kept by word, see post_voices.)"""
    v = ui["vid"]
    fields = dict(sheet=ui["sheet"], tab=ui["tab"], per=ui["p_per"], title=ui["title"], subtitle=ui["sub"],
                  style=ui["p_style"], palette=ui["p_pal"], handle=ui["p_handle"], fonts=ui["p_font"], layout=ui["p_lay"],
                  en_font=ui["p_fen"], ar_font=ui["p_far"], highlight=ui["p_hl"],
                  model=v["model"], speed=v["speed"], stability=v["stab"], similarity=v["sim"], read=v["read"],
                  size=v["size"], posts_per_video=v["per"], motion=v["motion"], change=v["change"], stay=v["stay"],
                  gap=v["gap"], inner=v["inner"], again=v["again"], voice_gain=v["v_gain"], sounds=v["sounds"], music=v["music"],
                  music_gain=v["m_gain"], music_file=v["m_file"], folder=v["folder"])
    first = {k: c.value for k, c in fields.items()}  # a setting an older project does not know: as on a fresh page
    voice = ("model", "speed", "stability", "similarity", "read")

    def keep(path, where):
        """The project's own copy of a file (the sheet on the desktop may change or go)."""
        if not path or not os.path.isfile(path):
            return ""
        os.makedirs(where, exist_ok=True)
        dst = os.path.join(where, os.path.basename(path))
        if not (os.path.exists(dst) and os.path.samefile(path, dst)):
            shutil.copyfile(path, dst + ".part")
            os.replace(dst + ".part", dst)
        return dst

    def save(name, *vals):
        d = dict(zip(fields, vals))
        name = _pj_clean(name) or _pj_clean(d["title"]) or \
            _pj_clean(os.path.splitext(os.path.basename(d["sheet"] or ""))[0]) or "My posts"
        there = os.path.isfile(_pj_path(name))
        try:
            for k in ("sheet", "music_file"):
                d[k] = keep(d[k], os.path.join(MEDIA_DIR, f"{PJ}_{name}"))
            s = pvoice.load(DATA_DIR)["settings"]
            d.update(voice=s["voice"], ar_voice=s["ar_voice"])
            with open(_pj_path(name) + ".part", "w", encoding="utf-8") as f:
                json.dump({"template": PJ, PJ: d}, f, ensure_ascii=False, indent=2)
            os.replace(_pj_path(name) + ".part", _pj_path(name))
        except OSError as e:
            gr.Warning(f"Could not save the project: {_msg(e)}")
            return gr.update(), gr.update()
        msg = f"💾 Project “{name}” {'updated' if there else 'saved'}"
        gr.Info(msg, duration=5)
        return gr.update(choices=pj_names(), value=name), msg

    def load(name):
        name = _pj_clean(name)
        try:
            if not name:
                raise ValueError("Pick one of your saved projects first.")
            if not os.path.isfile(_pj_path(name)):
                raise ValueError(f"There is no saved project “{name}” — pick one from the list.")
            with open(_pj_path(name), encoding="utf-8") as f:
                d = {**first, **json.load(f)[PJ]}
        except (OSError, ValueError, KeyError, TypeError) as e:  # a notice: a gr.Error would mark all 30 fields
            gr.Warning(_msg(e) if not isinstance(e, (KeyError, TypeError, json.JSONDecodeError))
                       else f"The project file of “{name}” is damaged and could not be opened.")
            return [gr.update()] * (len(fields) + 2)
        gone = []
        for k, what in (("sheet", "words sheet"), ("music_file", "music file")):
            had, d[k] = d[k], userdata.find_media(d[k], MEDIA_DIR)
            if not d[k] or not os.path.isfile(d[k]):
                d[k] = None
                gone += [what] if had else []
        pvoice.save_settings(DATA_DIR, voice=d.get("voice") or None, ar_voice=d.get("ar_voice"),
                             **{k: d[k] for k in voice})
        out = []
        for k, c in fields.items():
            x = d[k]
            if k == "tab":
                x = keep_tab(d["sheet"], x)
            elif isinstance(c, gr.Dropdown) and not c.allow_custom_value and x not in [o[1] for o in c.choices]:
                x = first[k]  # a design or font this version no longer has
            out.append(x)
        msg = f"📂 Project “{name}” is open" + (f" — ⚠️ its {' and '.join(gone)} could not be found" if gone else "")
        (gr.Warning if gone else gr.Info)(msg, duration=5)
        return [gr.update(choices=pj_names(), value=name), msg, *out]

    info = pv["post_info"]
    ui["pj_save"].click(save, [ui["pj_name"]] + list(fields.values()), [ui["pj_name"], info], show_progress="hidden")
    ui["pj_open"].click(load, ui["pj_name"], [ui["pj_name"], info] + list(fields.values()), show_progress="hidden")


def keep_tab(sheet, tab):
    """fill_tabs, but the tab that is picked stays when the workbook has it (an opened project, a newer copy of the
    same workbook)."""
    up = fill_tabs(sheet)
    if tab in up["choices"]:
        up["value"] = tab
    return up


def wire_posts(ui, pv):
    """🖼️ Image posts: the sheet cut into posts of p_per words, previewed and saved as PNGs + a zip."""
    p_inputs = [ui["sheet"], ui["tab"], ui["p_per"], ui["title"], ui["sub"]]

    def post_pages(sheet, tab, per, title, sub):
        if not sheet:
            raise gr.Error("Upload a words sheet first.")
        try:
            words, problems = word_import.read_words(sheet, tab or None)
        except Exception as e:
            raise gr.Error(_msg(e))
        if not words:
            raise gr.Error("The sheet has no usable rows." + (f" First problem: {problems[0]}" if problems else ""))
        return word_posts.pages(words, per, title, sub), problems

    def post_preview(sheet, tab, per, title, sub, style, pal, handle, font, lay, fen, far, hl):
        pgs, problems = post_pages(sheet, tab, per, title, sub)
        img = word_posts.post(pgs[0], style, pal, handle, 1, len(pgs), font, lay, fen, far, hl)
        note = f"Post 1 of **{len(pgs)}**" + (f" · ⚠️ {len(problems)} row(s) left out: {problems[0]}" if problems else "")
        return img, note

    def post_all(sheet, tab, per, title, sub, style, pal, handle, font, lay, fen, far, hl,
                 progress=gr.Progress()):
        pgs, problems = post_pages(sheet, tab, per, title, sub)
        out_dir = os.path.join(OUT_DIR, f"word_posts_{_stamp()}")
        paths, zpath = word_posts.make_posts(pgs, out_dir, style, pal, handle,
                                             lambda x, d: progress(x, desc=d), fonts=font, layout=lay,
                                             en_font=fen, ar_font=far, hl=hl)
        n = len(paths)
        note = (f"✅ **{n} post{'s' if n != 1 else ''}** saved in `{out_dir}`"
                + (f" · ⚠️ {len(problems)} row(s) left out: {problems[0]}" if problems else ""))
        return gr.update(value=paths, visible=True), gr.update(value=zpath, visible=True), note

    p_look = [ui["p_style"], ui["p_pal"], ui["p_handle"], ui["p_font"], ui["p_lay"], ui["p_fen"], ui["p_far"],
              ui["p_hl"]]
    ui["p_prev"].click(post_preview, p_inputs + p_look, [pv["post_img"], pv["post_info"]])
    ui["p_go"].click(post_all, p_inputs + p_look, [ui["p_gal"], ui["p_zip"], ui["p_info"]])

    def live(*vals):  # the preview follows every change once a sheet is in (silent without one)
        if not vals[0]:
            return gr.update(), gr.update()
        try:
            return post_preview(*vals)
        except Exception as e:
            return gr.update(), f"⚠️ {_msg(e)}"

    # .upload, not .change: 📂 Open project sets the sheet and its tab itself
    ui["sheet"].upload(keep_tab, [ui["sheet"], ui["tab"]], ui["tab"], show_progress="hidden")
    ui["sheet"].clear(lambda: fill_tabs(None), None, ui["tab"], show_progress="hidden")
    gr.on(triggers=[c.change for c in p_inputs + p_look], fn=live, inputs=p_inputs + p_look,
          outputs=[pv["post_img"], pv["post_info"]], trigger_mode="always_last")
    wire_post_videos(ui["vid"], pv, p_inputs, p_look, post_pages)
    wire_posts_project(ui, pv)


_pv_sheets = {}                       # the words of the sheet on screen: a click must not read the Excel again
_pv_clock, _pv_lock = [0], threading.Lock()
_pv_made = {}                         # the videos made last in each browser tab: 📂 Choose folder puts them there
_pv_done = {}                         # the actions already carried out (some Gradio versions send each one twice)


def _pv_put(request, paths, folder):
    """The finished videos into the chosen folder -> what to add to the message."""
    _pv_made[_job_key(request)] = list(paths)
    try:
        n = save_to.put(paths, folder)
    except ValueError as e:  # the videos themselves are fine, in outputs
        return f" — ⚠️ {_msg(e)}"
    return f" and put in `{save_to.clean(folder)}`" if n else ""


def _pv_words(sheet, tab):
    if not sheet or not os.path.isfile(sheet):
        return []
    key, stamp = (sheet, tab or None), os.path.getmtime(sheet)
    if _pv_sheets.get(key, (None,))[0] != stamp:
        if len(_pv_sheets) > 20:
            _pv_sheets.clear()
        _pv_sheets[key] = (stamp, word_import.read_words(sheet, tab or None)[0])
    return _pv_sheets[key][1]


def _pv_heard(path):
    try:
        return post_video.heard(path)
    except Exception:  # a recording that cannot be read: the table says so when it is played
        return path


def _pv_state(sheet, tab, per, acks=(), msg=""):
    """The table as the JSON that PV_JS draws, and its rows. Every answer is numbered before it reads the state, so the
    browser can tell the newest one."""
    with _pv_lock:
        v = _pv_clock[0] = max(_pv_clock[0] + 1, time.time_ns() // 1000)
    try:
        words = _pv_words(sheet, tab)
    except Exception as e:
        words, msg = [], f"⚠️ {_msg(e)}"
    rows, st = pvoice.rows(words, DATA_DIR), pvoice.load(DATA_DIR)
    per = max(1, int(per or 1))
    # ▶ plays every clip as the videos do (post_video.heard), from its file (Gradio serves the data folder: launch_kwargs)
    with ThreadPoolExecutor(4) as pool:
        plays = dict(zip((f for r in rows for f in r["files"]), pool.map(_pv_heard, [f for r in rows for f in r["files"]])))
    url = lambda f: "/gradio_api/file=" + urllib.parse.quote(f.replace(os.sep, "/"), safe="/:")  # noqa: E731
    shown = [dict({k: x for k, x in r.items() if k != "files"}, en=w["en"], ar=w["ar"], post=i // per,
                  urls=[url(plays[f]) for f in r["files"]], **{"def": w.get("def") or ""}) for i, (w, r) in enumerate(zip(words, rows))]
    s = st["settings"]
    if not msg and not s["api_key"] and any(r["state"] == "none" for r in rows):
        msg = "Add your ElevenLabs API key above (🔑) — or drop your own recordings on the table."
    d = dict(v=v, acks=list(acks), rows=shown, voices=st["voices"], main=s["voice"], ar=s["ar_voice"], read=s["read"],
             gap=post_video.GAP, edge=post_video.LEAD + post_video.TAIL, key=bool(s["api_key"]), msg=msg, making=pvoice.making(),
             sheet=hashlib.md5(f"{sheet}|{tab}".encode("utf-8")).hexdigest())
    return f'<div class="pv-d" data-v="{v}">{html.escape(json.dumps(d, ensure_ascii=False))}</div>', rows


def _pv_add_files(op, words, rows):
    """Your own recordings, dropped on the table: on one word, or many at once (told apart by their names)."""
    from gradio.utils import get_upload_folder
    full = lambda x: os.path.normcase(os.path.realpath(x))  # noqa: E731
    home = full(get_upload_folder()) + os.sep  # only files the browser has just uploaded
    paths = [str(x) for x in op.get("paths") or [] if full(str(x)).startswith(home) and os.path.isfile(str(x))]
    names = [str(x) for x in op.get("names") or []]
    if len(names) != len(paths):
        names = [os.path.basename(x) for x in paths]
    if not paths:
        return "⚠️ The recordings did not arrive — try again."
    if op.get("k"):
        pvoice.add_own(op["k"], paths[0], DATA_DIR, names[0])
        return ""
    found, left = pvoice.match_files(names, words, [i for i, r in enumerate(rows)
                                                     if r["own"] or r["state"] == "ok"])  # never over an approved voice
    bad = []
    for f, i, _ in found:
        try:
            pvoice.add_own(rows[i]["key"], paths[f], DATA_DIR, names[f])
        except Exception:
            bad.append(names[f])
    how = {h: sum(x[2] == h for x in found) for h in ("name", "number", "order")}
    words_ = {"name": "by the word in the file name", "number": "by the number in the file name",
              "order": "in order — listen that each is on the right word"}
    n = len(found) - len(bad)
    msg = f"{n} recording{'s' if n != 1 else ''} added: " + ", ".join(f"{c} {words_[h]}" for h, c in how.items() if c) + "."
    if left:
        msg += f" Left over: {', '.join(names[f] for f in left[:3])} — drop it on its word."
    if bad:
        msg += f" ⚠️ Could not be read: {', '.join(bad[:3])}."
    return msg


def wire_post_videos(ui, pv, p_inputs, p_look, post_pages):
    """🎬 Videos with my voice: the table (PV_JS) ↔ post_voices, and the approved words → post_video."""
    src = p_inputs[:3] + [ui["per"]]  # sheet, tab, words per post, posts per video
    table = [ui["data"], ui["go"], ui["note"]]

    def show(sheet, tab, per, vper, acks=(), msg=""):
        """The table + what 🎬 would make now: a video is ready when all its words are approved."""
        js, rows = _pv_state(sheet, tab, per, acks, msg)
        per = max(1, int(per or 1))
        posts = [rows[i:i + per] for i in range(0, len(rows), per)]
        vids = [all(r["state"] == "ok" for p, _ in g for r in p) for g in post_video.groups(posts, vper)] if rows else []
        n, ready = len(vids), sum(vids)
        label = ("🎬 Make the video" + ("s" if n != 1 else "") if not ready else f"🎬 Make {ready} of {n} videos"
                 if ready < n else f"🎬 Make all {n} videos" if n > 1 else "🎬 Make the video")
        note = ("" if not n or ready == n else "A video can be made when all its words are approved ✓ in the table"
                + (f" — **{ready} of {n}** are ready." if ready else "."))
        return js, gr.update(value=label, interactive=ready > 0), note

    def read_ops(raw):
        try:
            ops = [o for o in json.loads(raw or "[]") if isinstance(o, dict)]
        except ValueError:
            return []
        with _pv_lock:
            ops = [o for o in ops if o.get("n") not in _pv_done]
            _pv_done.update(dict.fromkeys(o.get("n") for o in ops))
            for n in list(_pv_done)[:-1000]:
                del _pv_done[n]
        return ops

    def quick(raw, *where):
        """Everything that needs no new voice: answered at once."""
        ops, msg = read_ops(raw), ""
        if not ops:
            return (gr.update(),) * 3
        for o in ops:
            kind, k = o.get("op"), o.get("k") or ""
            try:
                words = _pv_words(*where[:2])
                rows = pvoice.rows(words, DATA_DIR)
                if kind in ("ok", "open"):
                    pvoice.approve(words, [k], DATA_DIR, kind == "ok")
                elif kind == "okall":
                    pvoice.approve(words, [r["key"] for r in rows if not r["busy"]], DATA_DIR)
                elif kind == "take":
                    pvoice.step_take(dict(zip(pvoice.keys(words), words))[k], k, int(o.get("by") or 1), DATA_DIR)
                elif kind == "set":
                    pvoice.save_settings(DATA_DIR, **{"voice" if o.get("key") == "main" else "ar_voice": o.get("voice")})
                elif kind == "halt":
                    pvoice.stop()
                elif kind == "files":
                    msg = _pv_add_files(o, words, rows)
            except Exception as e:
                msg = f"⚠️ {_msg(e)}"
        return show(*where, [o.get("n") for o in ops], msg)

    def slow(raw, *where):
        """ElevenLabs reads: one word (another voice, a new take, other words to say) or all that are missing."""
        ops, msg, acks = read_ops(raw), "", []
        for o in ops:
            kind, k = o.get("op"), o.get("k") or ""
            try:
                words = _pv_words(*where[:2])
                if kind == "all":
                    for _ in pvoice.make_all(words, DATA_DIR):
                        yield show(*where, [o.get("n")])
                else:
                    w = dict(zip(pvoice.keys(words), words))[k]
                    if kind == "voice":
                        pvoice.set_voice(k, str(o.get("voice") or "").strip(), DATA_DIR)
                    elif kind == "say":
                        pvoice.set_say(k, o.get("say") or {}, DATA_DIR)
                    pvoice.make(w, k, DATA_DIR, new=kind == "new")
            except Exception as e:  # one word: its own row says what went wrong
                msg = f"⚠️ {_msg(e)}" if kind == "all" or isinstance(e, KeyError) else ""
            acks.append(o.get("n"))
        yield show(*where, acks, msg) if ops else (gr.update(),) * 3

    def settings(model, speed, stab, sim, read, *where):
        pvoice.save_settings(DATA_DIR, model=model, speed=float(speed), stability=float(stab), similarity=float(sim),
                             read=[p for _, p in pvoice.PARTS if p in (read or [])] or ["en"])
        return show(*where)

    def voices(key, model, *where):
        key = (key or "").strip()
        if not key:
            raise gr.Error("Paste your ElevenLabs API key first.")
        try:
            n = pvoice.load_voices(DATA_DIR, key)
        except Exception as e:
            raise gr.Error(_msg(e))
        gr.Info(f"{n} voices found in your account.", duration=4)
        ms = pvoice.load(DATA_DIR)["models"] or el.model_choices(DATA_DIR, model)
        return (gr.update(open=False), gr.update(choices=ms, value=model), *show(*where))

    def opened(*where):
        """The tab is opened: the voices of the account come by themselves the first time."""
        st = pvoice.load(DATA_DIR)
        if st["settings"]["api_key"] and len(st["voices"]) < 2:
            try:
                pvoice.load_voices(DATA_DIR, st["settings"]["api_key"])
            except Exception:  # 🔄 says what is wrong
                pass
        return show(*where)

    hidden = dict(trigger_mode="multiple", show_progress="hidden")
    ui["ops"].change(quick, [ui["ops"]] + src, table, queue=False, **hidden)
    ui["slow"].change(slow, [ui["slow"]] + src, table, concurrency_limit=6, **hidden)
    gr.on(triggers=[c.change for c in src], fn=show, inputs=src, outputs=table, trigger_mode="always_last",
          show_progress="hidden")
    p_inputs[0].clear(lambda: show(None, None, 1, 1), None, table, show_progress="hidden")  # the sheet was taken away
    voice_set = [ui["model"], ui["speed"], ui["stab"], ui["sim"], ui["read"]]
    gr.on(triggers=[c.change for c in voice_set], fn=settings, inputs=voice_set + src, outputs=table,
          trigger_mode="always_last", show_progress="hidden")
    gr.on(triggers=[ui["load_v"].click, ui["key"].submit], fn=voices, inputs=[ui["key"], ui["model"]] + src,
          outputs=[ui["acc"], ui["model"]] + table)
    ui["key"].blur(lambda key, *where: (pvoice.save_settings(DATA_DIR, api_key=(key or "").strip()), show(*where))[1],
                   [ui["key"]] + src, table, show_progress="hidden")  # pasted: ready at once, 🔄 or not
    ui["tab"].select(opened, src, table, show_progress="hidden")

    # ---------------------------------------------------------------- the videos
    opts = [ui["size"], ui["motion"], ui["change"], ui["stay"], ui["gap"], ui["music"], ui["m_file"], ui["m_gain"],
            ui["v_gain"], ui["sounds"], ui["again"], ui["inner"]]
    out = [pv["post_vid"], pv["post_info"], ui["files"], ui["zip"], ui["prev"], ui["go"]]

    def start(request: gr.Request):
        if not _claim(request):
            raise gr.Error("Already working on a video — please wait for it to finish.", duration=4)
        return (gr.update(selected="vid"), "⏳ Making the video…", gr.update(interactive=False),
                gr.update(interactive=False))

    def make(first, request, vals, progress):
        _bind(request)
        on = (gr.update(interactive=True),) * 2
        done, out_dir, folder = {}, OUT_DIR, vals[len(p_inputs + p_look) + 1]
        try:
            sheet, tab, per, title, sub, style, pal, handle, font, lay, fen, far, hl, vper, _, *o = vals
            pgs, _ = post_pages(sheet, tab, per, title, sub)
            words = _pv_words(sheet, tab)
            rows, clips = pvoice.rows(words, DATA_DIR), pvoice.voices_of(words, DATA_DIR)
            said = pvoice.load(DATA_DIR)["settings"]["read"]
            posts, i = [], 0
            for pg in pgs:
                n = len(pg["words"])
                posts.append((pg, clips[i:i + n], all(r["state"] == "ok" for r in rows[i:i + n])))
                i += n
            vids = list(enumerate(post_video.groups(posts, vper), 1))
            vids = vids[:1] if first else [(k, g) for k, g in vids if all(p[2] for p, _ in g)]
            if not vids:
                raise ValueError("Approve the voices first: a video is made when all its words are approved.")
            look = dict(style=style, palette=pal, handle=handle, fonts=font, layout=lay, en_font=fen, ar_font=far, hl=hl)
            opt = dict(zip(("size", "motion", "change", "stay", "gap", "music", "music_file", "music_gain", "voice_gain",
                            "sounds", "again", "inner"), o))
            if not first:
                save_to.clean(folder)  # a folder that cannot be one: said now, not after the videos
                out_dir = os.path.join(OUT_DIR, f"post_videos_{_stamp()}")
                os.makedirs(out_dir, exist_ok=True)
            part = dict.fromkeys((k for k, _ in vids), 0.0)

            def work(k, g):
                _bind(request)  # ⏹ Stop reaches this thread too
                check_stop()
                name = "_post_preview" if first else post_video.video_name(k, [w for p, _ in g for w in p[0]["words"]])
                path = os.path.join(out_dir, name + ".mp4")
                plan = [(p[0], [{x: post_video.load_clip(f, said) for x, f in v.items()} for v in p[1]], n, len(pgs))
                        for p, n in g]
                post_video.make_video(plan, path, look, cover=not first, progress=lambda x: part.update({k: x}), **opt)
                part[k] = 1.0
                return path

            total = len(vids)
            with ThreadPoolExecutor(min(total, 3, max(1, (os.cpu_count() or 2) // 2))) as pool:
                todo = {pool.submit(work, k, g): k for k, g in vids}
                try:
                    while todo:
                        ready, _ = wait(todo, timeout=0.3, return_when=FIRST_COMPLETED)
                        progress(sum(part.values()) / total, desc="Making the video…" if total == 1 else
                                 f"{len(done)} of {total} videos ready…")
                        check_stop()
                        for f in ready:
                            done[todo.pop(f)] = f.result()
                        if ready and todo:
                            paths = [done[k] for k in sorted(done)]
                            yield (paths[-1], f"✅ {len(done)} of {total} ready…", gr.update(value=paths, visible=True),
                                   gr.update(), gr.update(), gr.update())
                except BaseException:  # ⏹ Stop or an error: the other videos end at their next frame
                    with _jobs_lock:
                        _stop_asked.add(_job_key(request))
                    for f in todo:
                        f.cancel()
                    raise
            paths = [done[k] for k in sorted(done)]
            if first:
                yield paths[0], "▶️ The first video, as it will be made (not saved).", gr.update(), gr.update(), *on
                return
            yield (paths[0], f"✅ {total} video{'s' if total != 1 else ''} saved in `{_where(out_dir)}`"
                   + _pv_put(request, paths, folder),
                   gr.update(value=paths, visible=True), _zip_update(paths, out_dir), *on)
        except Exception as e:
            stopped = isinstance(e, RenderStopped)
            if not stopped:
                gr.Warning(_msg(e))
            paths = [done[k] for k in sorted(done)]
            yield (gr.update(), ("⏹ Stopped" if stopped else f"⚠️ {_msg(e)}")
                   + (f" — {len(paths)} finished, in `{_where(out_dir)}`" + _pv_put(request, paths, folder)
                      if paths and not first else ""),
                   gr.update(value=paths, visible=True) if paths and not first else gr.update(),
                   _zip_update(paths, out_dir) if paths and not first else gr.update(), *on)
        finally:
            _release(request)

    def make_first(request: gr.Request, *vals, progress=gr.Progress()):
        yield from make(True, request, vals, progress)

    def make_videos(request: gr.Request, *vals, progress=gr.Progress()):
        yield from make(False, request, vals, progress)

    for btn, fn in ((ui["prev"], make_first), (ui["go"], make_videos)):
        dep = btn.click(start, None, [pv["post_tabs"], pv["post_info"], ui["prev"], ui["go"]], queue=False)
        dep.success(fn, p_inputs + p_look + [ui["per"], ui["folder"]] + opts, out, **_progress_on(dep, pv["post_vid"]))
    ui["halt"].click(stop_job, None, pv["post_info"], queue=False)

    def into(folder, request):
        """The folder is picked: the videos made last go there now, the next ones by themselves."""
        paths = [p for p in _pv_made.get(_job_key(request), []) if os.path.isfile(p)]
        try:
            folder = save_to.clean(folder)
            n = save_to.put(paths, folder)
        except ValueError as e:
            gr.Warning(_msg(e))
            return gr.update(), gr.update()
        if not folder:
            return folder, ""
        return folder, (f"📂 {n} video{'s' if n != 1 else ''} put in `{folder}`" if n else
                        f"📂 Your next videos go to `{folder}`")

    def choose(folder, request: gr.Request):
        try:
            got = save_to.choose(str(folder or "").strip().strip('"'))
        except ValueError as e:
            gr.Warning(_msg(e))
            got = ""
        return into(got, request) if got else (gr.update(), gr.update())

    def typed(folder, request: gr.Request):
        return into(folder, request)

    ui["pick"].click(choose, ui["folder"], [ui["folder"], pv["post_info"]], show_progress="hidden", concurrency_limit=4)
    ui["folder"].submit(typed, ui["folder"], [ui["folder"], pv["post_info"]], show_progress="hidden")


# ------------------------------------------------------------------ English Words: 🎬 Words video
WV_HELP = ("**🎬 Words video** — any number of words float on screen as glass bubbles; one after another a bubble "
           "is picked, flies to the centre and **pops** into a decorated card: the word dropping in letter by letter, "
           "its IPA, the Arabic meaning written in from the right, the English meaning and an example sentence "
           "(the word on a highlight). The card folds back into its bubble (✓), then a recap list and the 🔚 Ending. "
           "The preview on the right is this video's own.")
WV_WORDS_HELP = ("One word, idiom or expression per line: `English | Arabic | IPA | English meaning | example "
                 "sentence` — all but the English optional. The highlight in the sentence is found by itself, in any "
                 "form and person (bite off more than you can chew ≈ I bit off more than I could chew); `*stars*` "
                 "choose it yourself.")
WV_AUDIO_HELP = ("Optional voice: clips named **w1** (word 1), **w1e** (its sentence), **w2**, **w2e** … — the card "
                 "waits for them. 📥 below can make them with your ElevenLabs voice.")


def words_video_ui():
    """🎬 Words video sub-tab (English Words): its own project, words, design and sheet import."""
    with gr.Row(equal_height=True):
        gr.Markdown(WV_HELP)
    proj = project_bar()
    with gr.Row():
        title = gr.Textbox(label="Title", placeholder="{count} Words to Sound Smarter",
                           info="{count} = the number of words")
        sub = gr.Textbox(label="Subtitle (optional)", rtl=True, placeholder="كلمات إنجليزية ستبهر بها الجميع")
    words = gr.Textbox(lines=10, max_lines=60, label="Words, idioms or expressions", info=WV_WORDS_HELP)
    kind = gr.Dropdown(wvid.KINDS, value="auto", label="These are…",
                       info="Sets the labels: IDIOM 2 OF 6 · ENGLISH · 6 IDIOMS (and the title when it is empty)")
    with gr.Row():
        design = gr.Dropdown(wvid.DESIGN_CHOICES, value="paper", label="Design",
                             info="Clean light background with white cards; Slate = a little dark")
        ar_menu = [(f"{wvid.AR_DEFAULT} (default)", "")] + [c for c in word_posts.font_menus()[1][1:]
                                                            if c[1] != wvid.AR_DEFAULT]
        ar_font = gr.Dropdown(ar_menu, value="", label="Arabic font",
                              info="Any font of your library that writes Arabic")
    with gr.Row():
        ar_style = gr.Dropdown(wvid.AR_STYLES, value="brush", label="Arabic meaning effect",
                               info="How the Arabic meaning arrives on the card — word by word, right to left")
        ex_reveal = gr.Dropdown(wvid.EX_REVEALS, value="redbold", label="Example sentence",
                                info="Every word is timed to the voice (w1e clip): exactly when it is spoken")
    with gr.Row():
        pace = gr.Radio([("Calm", "calm"), ("Normal", "normal"), ("Fast", "fast")], value="normal", label="Pace",
                        info="How long each card stays (with voice clips the card waits for them)")
    with gr.Row():
        pick = gr.Dropdown(wvid.PICKS, value="roulette", label="Picking the next word")
        pop_fx = gr.Dropdown(wvid.POP_FX, value="confetti", label="Card pop effect",
                             info="What happens around the card when it pops open")
        recap = gr.Checkbox(value=True, label="Recap list at the end")
    bubble_style = gr.Radio(wvid.BUBBLES, value="pill", label="Bubble style",
                            info="How the floating words look")
    touches = gr.CheckboxGroup(wvid.TOUCHES, value=list(wvid.TOUCH_DEFAULT), label="Design touches",
                               info="Small details that make it feel premium — untick any you don't want")
    voice = gr.Checkbox(value=True, label="🎙️ Make the voice of every word and sentence with my ElevenLabs voice",
                        info="Ticked: 🎬 Render video (and ▶️ Quick motion) first makes the voices that are missing. "
                             "Uses 🔑 ElevenLabs voice in 📖 English Texts → ✍️ Paragraphs; each clip costs credits "
                             "only once")
    audio = gr.File(file_count="multiple", type="filepath", file_types=["audio"], height=120,
                    label="Voice clips (made for you when the box is ticked — or your own: w1, w1e, w2 …)")
    gr.Markdown(WV_AUDIO_HELP)
    with gr.Row(equal_height=True):
        v_status = gr.Markdown("")
        v_make = gr.Button("🎙️ Make the voices", min_width=170, scale=0)
    gain = gr.Slider(0, 2, value=1.0, step=0.05, label="Voice volume")
    gr.Markdown("---\n**📥 Words from Excel** — the 📃 Word list sheet: **English | Arabic | IPA | Sample sentence | "
                "English meaning** (any number of rows). They are cut into videos of *Words per video*; "
                "**🎬 Render all** makes every video (voices included when 🎙️ is ticked). **Titles:** with the Title / "
                "Subtitle boxes empty (or holding what 📥 copied from the sheet) each video takes its own sheet Title / "
                "Subtitle; text you type yourself is used for every video — **{n}** = the video number, **{total}** = "
                "how many (Words Part {n}/{total}).")
    with gr.Row():
        sheet = gr.File(type="filepath", file_types=[".xlsx", ".xlsm", ".csv"], label="Words sheet (.xlsx or .csv)",
                        height=110)
        tab = gr.Dropdown([], label="Sheet (tab)", visible=False)
    with gr.Row():
        start = gr.Number(value=1, precision=0, minimum=1, label="Start at word #")
        count = gr.Number(value=0, precision=0, minimum=0, label="How many words", info="0 = all of them")
        per = gr.Slider(1, 20, value=6, step=1, label="Words per video",
                        info="The words are cut in order into videos of this many (the last gets what is left)")
    info = gr.Markdown("Upload a sheet to see how many videos it makes.")
    with gr.Row(equal_height=True):
        part = gr.Dropdown([], label="Video to put in the editor", scale=2)
        load = gr.Button("📥 Put it in the editor", min_width=170, scale=1)
        go = gr.Button("🎬 Render all videos", variant="primary", interactive=False, min_width=200, scale=1)
    zipb = gr.DownloadButton("📦 Download all (.zip)", visible=False, variant="primary")
    files = gr.File(label="Rendered videos — each one appears here as soon as it finishes", file_count="multiple",
                    visible=False, height=260)
    return dict(proj=proj, title=title, sub=sub, words=words, design=design, ar_font=ar_font, ar_style=ar_style, kind=kind, ex_reveal=ex_reveal, pop_fx=pop_fx, touches=touches, bubble_style=bubble_style, pace=pace, pick=pick,
                recap=recap,
                audio=audio, gain=gain, v_status=v_status, v_make=v_make, sheet=sheet, tab=tab, start=start, count=count, voice=voice, info=info,
                load=load, per=per, part=part, go=go, zip=zipb, files=files)


def wv_fields(ui):
    """The Words video's own fields in WV_KEYS order."""
    return [ui["title"], ui["sub"], ui["words"], ui["design"], ui["pace"], ui["pick"], ui["recap"], ui["audio"],
            ui["gain"], ui["voice"], ui["ar_font"], ui["ar_style"], ui["kind"], ui["ex_reveal"], ui["pop_fx"], ui["touches"], ui["bubble_style"]]


def wire_words_video(ui, pv, fields):
    def picked(sheet, tab, start, count):
        if not sheet:
            raise ValueError("Upload a words sheet first.")
        words, problems = word_import.read_words(sheet, tab or None)
        if not words:
            raise ValueError("The sheet has no usable rows." + (f" First problem: {problems[0]}" if problems else ""))
        a = max(1, int(start or 1)) - 1
        n = int(count or 0)
        part = words[a:a + n] if n > 0 else words[a:]
        if not part:
            raise ValueError(f"The sheet has {len(words)} words — 'Start at' is past the end.")
        return words, part, problems

    def groups(part, per):
        per = max(1, int(per or 6))
        return [part[i:i + per] for i in range(0, len(part), per)]

    def check(sheet, tab, start, count, per):
        off = gr.update(value="🎬 Render all videos", interactive=False)
        if not sheet:
            return "Upload a sheet to see how many videos it makes.", gr.update(choices=[], value=None), off
        try:
            words, part, problems = picked(sheet, tab, start, count)
        except Exception as e:
            return f"⚠️ {_msg(e)}", gr.update(choices=[], value=None), off
        vids = groups(part, per)
        a = max(1, int(start or 1))
        sizes = [len(g) for g in vids]
        how = (f"{len(vids)} video{'s' if len(vids) != 1 else ''} of {sizes[0]} word{'s' if sizes[0] != 1 else ''}"
               if len(set(sizes)) == 1 else f"{len(vids)} videos ({' + '.join(map(str, sizes))} words)")
        msg = (f"The sheet has **{len(words)}** words — words #{a}–#{a + len(part) - 1} make **{how}**."
               + (f" ⚠️ {len(problems)} row(s) left out: {problems[0]}" if problems else ""))
        choices = [(f"Video {k} — {g[0]['en']} … {g[-1]['en']} ({len(g)} words)", k) for k, g in enumerate(vids, 1)]
        n = len(vids)
        return msg, gr.update(choices=choices, value=1), gr.update(
            value=f"🎬 Render all {n} video{'s' if n != 1 else ''}", interactive=True)

    def load(sheet, tab, start, count, per, k, voice, title, sub, progress=gr.Progress()):
        try:
            words, part, problems = picked(sheet, tab, start, count)
            vids = groups(part, per)
            k = int(k or 1)
            if not 1 <= k <= len(vids):
                raise ValueError("Pick a video first.")
            grp = vids[k - 1]
            clips = gr.update()
            if voice:
                clips = word_import.word_voices(grp, DATA_DIR, os.path.join(MEDIA_DIR, f"words_video_voice_{_stamp()}"),
                                                lambda x, d: progress(x, desc=d))
        except Exception as e:
            raise gr.Error(_msg(e))
        title = title or grp[0].get("title") or ""
        sub = sub or grp[0].get("sub") or ""
        gr.Info(f"Video {k} of {len(vids)} ({len(grp)} words) is in the editor"
                + (" with its voices." if voice else ".") + (f" 🎬 Render all makes all {len(vids)}." if len(vids) > 1 else ""),
                duration=7)
        return wvid.words_text(grp), clips, title, sub

    def start(request: gr.Request):
        if not _claim(request):
            raise gr.Error("Already working on a video — please wait for it to finish.", duration=4)
        return (True, gr.update(selected="vid"), gr.update(interactive=False), gr.update(interactive=False),
                gr.update(interactive=False), "⏳ Making the voices and rendering… each video appears below when done.",
                gr.update(value=None, visible=False), gr.update(value=None, visible=False))

    def render_all(request: gr.Request, sheet, tab, start_at, count, per, *vals, progress=gr.Progress()):
        def plan():
            words, part, problems = picked(sheet, tab, start_at, count)
            vids = groups(part, per)
            base = values_to_project("wordsvideo", vals)
            if base["wordsvideo"].get("voice_on"):
                ok, why = word_import.voice_ready(DATA_DIR)
                if not ok:
                    raise ValueError("🎙️ The voices are ticked but cannot be made: " + why)
            out_dir = os.path.join(OUT_DIR, f"words_videos_{_stamp()}")
            os.makedirs(out_dir, exist_ok=True)
            total = len(vids)

            def jobs():
                for k, grp in enumerate(vids, 1):
                    proj = copy.deepcopy(base)
                    d = proj["wordsvideo"]
                    d["words"] = wvid.words_text(grp)
                    d["audio"] = []  # this video's own voices
                    d["title"], d["subtitle"] = _batch_titles(d, grp, part, k, total)
                    _wv_voices(proj, lambda x, desc, k=k: (check_stop(), progress((k - 1 + 0.15 * x) / total,
                                                                                  desc=f"Video {k} of {total}: {desc}")))
                    yield f"Words video {k:02d} of {total:02d}", proj
            return out_dir, total, jobs()

        yield from _stream_batch(request, plan, progress)

    def voices_status(text, clips, on=True):
        """What the video will sound like: which words have a voice clip (w<k> / w<k>e), and what 🎬 Render does."""
        words = wvid.parse_words(text)
        if not words:
            return ""
        have = {vocab_clip_key(c) for c in clips or []} - {None}
        nw = sum(1 for i in range(len(words)) if (i + 1, "w") in have)
        nx = sum(1 for w in words if w["ex"])
        ne = sum(1 for i, w in enumerate(words) if w["ex"] and (i + 1, "e") in have)
        miss = len(words) - nw + nx - ne
        if not miss:
            return f"🎙️ ✅ All **{len(words)} words** and **{nx} sentences** have a voice"
        if on:
            ok, why = word_import.voice_ready(DATA_DIR)
            if not ok:
                return "⚠️ " + why
            return (f"🎙️ **Voices on** — 🎬 Render video first makes the {miss} missing voice clip"
                    f"{'s' if miss != 1 else ''} (each costs credits only once). {why}")
        return (f"⚠️ **{miss} voice clip{'s' if miss != 1 else ''} missing** and the 🎙️ box is unticked — those "
                "words will have no voice (only music and sound effects).")

    def make_voices(text, progress=gr.Progress()):
        words = wvid.parse_words(text)
        if not words:
            raise gr.Error("Write or import the words first.")
        ok, why = word_import.voice_ready(DATA_DIR)
        if not ok:
            raise gr.Error(why)
        try:
            clips = word_import.word_voices(words, DATA_DIR, os.path.join(MEDIA_DIR, f"words_video_voice_{_stamp()}"),
                                            lambda x, d: progress(x, desc=d))
        except Exception as e:
            raise gr.Error(_msg(e))
        gr.Info(f"🎙️ {len(clips)} voice clips are ready.", duration=5)
        return clips

    ui["v_make"].click(make_voices, ui["words"], ui["audio"])
    gr.on(triggers=[ui["words"].change, ui["audio"].change, ui["voice"].change], fn=voices_status,
          inputs=[ui["words"], ui["audio"], ui["voice"]],
          outputs=ui["v_status"], trigger_mode="always_last", show_progress="hidden")

    ui["sheet"].change(fill_tabs, ui["sheet"], ui["tab"], show_progress="hidden")
    src = [ui["sheet"], ui["tab"], ui["start"], ui["count"], ui["per"]]
    gr.on(triggers=[c.change for c in src], fn=check, inputs=src, outputs=[ui["info"], ui["part"], ui["go"]],
          trigger_mode="always_last", show_progress="hidden")
    ui["load"].click(load, src + [ui["part"], ui["voice"], ui["title"], ui["sub"]],
                     [ui["words"], ui["audio"], ui["title"], ui["sub"]])
    dep = ui["go"].click(start, None, [pv["busy"], pv["tabs"], pv["clip"], pv["rd"], ui["go"], pv["info"],
                                       ui["files"], ui["zip"]], queue=False)
    dep.success(render_all, src + fields,
                [pv["vid"], pv["info"], ui["files"], ui["zip"], pv["busy"], pv["tabs"], pv["clip"], pv["rd"], ui["go"]],
                **_progress_on(dep, pv["vid"]))



# ------------------------------------------------------------------ English Words: 🃏 Idiom cards
IC_HELP = ("**🃏 Idiom cards** — a felt board with a white band: each idiom lands on a yellow highlighter, its Arabic "
           "name pops in under it and the meaning writes in from the right in red. A punchy hook opens the video "
           "(the band snaps open, the title words slam in), every card arrives with a cinematic move (whip pan, "
           "slice, 3D flip, zoom punch) and the 🔚 Ending closes it on the band. Made for Facebook / Reels: keep it "
           "under 60 s (about 12 cards). The preview on the right is this video's own.")
IC_ITEMS_HELP = ("One card per line: the English idiom or word, then any of an **[Arabic name]**, an **English meaning** "
                 "and the **Arabic meaning** — told apart by their language: `Achilles' heel | كعب أخيل | نقطة الضعف "
                 "القاتلة` · `Resilient | able to recover quickly | مَرِن` · `Break the ice | كسر الجليد | to make people "
                 "relax | بدء الحديث` · `Grateful | ممتنّ`.")


def _ic_template_path():
    path = os.path.join(APP_PROJ_DIR, "idioms_template.xlsx")
    if not os.path.isfile(path):
        try:
            icards.write_template(path)
        except Exception:  # openpyxl missing: no template button
            return None
    return path


def _saved_voice_label(s):
    return f"My saved voice — {s['voice_name'] or s['voice_id'] or 'none yet'} (🔑 ElevenLabs voice in English Texts)"


def idiom_cards_ui():
    """🃏 Idiom cards sub-tab (English Words): its own project, cards, design and sheet import."""
    with gr.Row(equal_height=True):
        gr.Markdown(IC_HELP)
    proj = project_bar()
    with gr.Row():
        title = gr.Textbox(label="Hook title (empty = no title, the first card opens the video)",
                           placeholder="{count} Idioms from Greek Myths",
                           info="{count} = the number of cards. 🎬 Render all from Excel: empty = each video's own sheet "
                                "Title; typed here = the same for every video")
        sub = gr.Textbox(label="Subtitle (optional)", rtl=True, placeholder="تعابير إنجليزية أصلها أساطير يونانية")
    items = gr.Textbox(lines=10, max_lines=60, label="Cards", info=IC_ITEMS_HELP)
    with gr.Row():
        transition = gr.Dropdown(icards.TRANSITIONS, value="mix", label="Transition between cards",
                                 info="Mix = whip pan, slice, 3D flip and zoom punch in turn")
        pace = gr.Radio([("Calm", "calm"), ("Normal", "normal"), ("Fast", "fast")], value="normal", label="Pace",
                        info="How long a card stays (with a voice clip it waits for it)")
    with gr.Row():
        look = gr.Dropdown(icards.LOOK_CHOICES, value="green", label="Board")
        marker = gr.Dropdown(icards.MARKER_CHOICES, value="yellow", label="Highlighter")
        ar_menu = [(f"{icards.AR_DEFAULT} (default)", "")] + [c for c in word_posts.font_menus()[1][1:]
                                                             if c[1] != icards.AR_DEFAULT]
        ar_font = gr.Dropdown(ar_menu, value="", label="Arabic font", info="Any font of your library that writes "
                                                                            "Arabic")
    touches = gr.CheckboxGroup(icards.TOUCHES, value=list(icards.TOUCH_DEFAULT), label="Touches",
                               info="Small details that keep eyes on the screen — untick any you don't want")
    voice = gr.Checkbox(value=False, label="🎙️ Read every idiom (and its English meaning) aloud with my ElevenLabs voice",
                        info="Ticked: 🎬 Render video (and ▶️ Quick motion) first makes the missing clips. Uses 🔑 "
                             "ElevenLabs voice in 📖 English Texts → ✍️ Paragraphs; each clip costs credits only once")
    audio = gr.File(file_count="multiple", type="filepath", file_types=["audio"], height=110,
                    label="Voice clips (made for you when the box is ticked — or your own: w1, w2 … = card 1, 2 …; "
                          "w1e = card 1's English meaning)")
    with gr.Row(equal_height=True):
        v_status = gr.Markdown("")
        v_make = gr.Button("🎙️ Make the voices", min_width=170, scale=0)
    with gr.Accordion("🎧 Listen to the voices before rendering — and redo the ones you don't like", open=True):
        sv = el.load_settings(DATA_DIR)
        with gr.Row(equal_height=True):
            v_voice = gr.Dropdown([(_saved_voice_label(sv), "")], value="", allow_custom_value=True, scale=3,
                                  label="Voice of this video",
                                  info="Saved with the project (English Texts / Words video keep theirs). 🔄 lists "
                                       "every voice in your ElevenLabs account — or paste a voice ID")
            v_load = gr.Button("🔄 Load my voices", min_width=150, scale=1)
            v_hear = gr.Button("▶ Hear this voice", min_width=150, scale=1)
        with gr.Row(equal_height=True):
            v_pick = gr.Dropdown([], label="Clip", scale=3,
                                 info="✅ = in the video · ⏳ = not made yet (🎙️ Make the voices)")
            v_new = gr.Button("🔄 New take", min_width=130, scale=1)
            v_back = gr.Button("↩️ Previous take", min_width=130, scale=1)
        v_play = gr.Audio(type="filepath", interactive=False, show_label=False, autoplay=True)
        v_note = gr.Markdown("")
    gain = gr.Slider(0, 2, value=1.0, step=0.05, label="Voice volume")
    with gr.Row(equal_height=True):
        gr.Markdown("---\n**📥 Idioms from Excel** — columns **English idiom / word | Arabic name | English meaning | "
                    "Arabic meaning** (the name or the English meaning may be empty; + optional **Title | Subtitle**: a "
                    "title goes on until the next one). They are cut into videos "
                    "of *Cards per video*; **🎬 Render all** makes every video. **Titles:** with the Title / Subtitle "
                    "boxes empty (or holding what 📥 copied from the sheet) each video takes its own Title / Subtitle "
                    "from the sheet; text you type yourself is used for every video — **{n}** = the video number, "
                    "**{total}** = how many (Idioms Part {n}/{total}). ▶️ Preview and 🎬 Render video use the boxes.")
        tpl = _ic_template_path()
        gr.DownloadButton("⬇️ Excel template", value=tpl, visible=bool(tpl), size="sm", min_width=130, scale=0)
    with gr.Row():
        sheet = gr.File(type="filepath", file_types=[".xlsx", ".xlsm", ".csv"], label="Idioms sheet (.xlsx or .csv)",
                        height=110)
        tab = gr.Dropdown([], label="Sheet (tab)", visible=False)
    with gr.Row():
        start = gr.Number(value=1, precision=0, minimum=1, label="Start at idiom #")
        count = gr.Number(value=0, precision=0, minimum=0, label="How many idioms", info="0 = all of them")
        per = gr.Slider(1, 15, value=7, step=1, label="Cards per video",
                        info="Cut in order into videos of this many (the last gets what is left)")
    info = gr.Markdown("Upload a sheet to see how many videos it makes.")
    with gr.Row(equal_height=True):
        part = gr.Dropdown([], label="Video to put in the editor", scale=2)
        load = gr.Button("📥 Put it in the editor", min_width=170, scale=1)
        go = gr.Button("🎬 Render all videos", variant="primary", interactive=False, min_width=200, scale=1)
    zipb = gr.DownloadButton("📦 Download all (.zip)", visible=False, variant="primary")
    files = gr.File(label="Rendered videos — each one appears here as soon as it finishes", file_count="multiple",
                    visible=False, height=260)
    return dict(proj=proj, title=title, sub=sub, items=items, look=look, marker=marker, transition=transition,
                pace=pace, touches=touches, ar_font=ar_font, audio=audio, gain=gain, voice=voice, v_status=v_status,
                v_make=v_make, v_voice=v_voice, v_load=v_load, v_hear=v_hear, v_pick=v_pick, v_new=v_new, v_back=v_back, v_play=v_play, v_note=v_note, sheet=sheet, tab=tab, start=start, count=count, per=per, info=info, part=part,
                load=load, go=go, zip=zipb, files=files)


def ic_fields(ui):
    """The Idiom cards' own fields in IC_KEYS order."""
    return [ui["title"], ui["sub"], ui["items"], ui["look"], ui["marker"], ui["transition"], ui["pace"],
            ui["touches"], ui["ar_font"], ui["audio"], ui["gain"], ui["voice"], ui["v_voice"]]


def wire_idiom_cards(ui, pv, fields):
    def picked(sheet, tab, start, count):
        if not sheet:
            raise ValueError("Upload an idioms sheet first.")
        rows, problems = icards.read_sheet(sheet, tab or None)
        if not rows:
            raise ValueError("The sheet has no usable rows." + (f" First problem: {problems[0]}" if problems else ""))
        a = max(1, int(start or 1)) - 1
        n = int(count or 0)
        part = rows[a:a + n] if n > 0 else rows[a:]
        if not part:
            raise ValueError(f"The sheet has {len(rows)} idioms — 'Start at' is past the end.")
        return rows, part, problems

    def groups(part, per):
        per = max(1, int(per or 7))
        return [part[i:i + per] for i in range(0, len(part), per)]

    def check(sheet, tab, start, count, per):
        off = gr.update(value="🎬 Render all videos", interactive=False)
        if not sheet:
            return "Upload a sheet to see how many videos it makes.", gr.update(choices=[], value=None), off
        try:
            rows, part, problems = picked(sheet, tab, start, count)
        except Exception as e:
            return f"⚠️ {_msg(e)}", gr.update(choices=[], value=None), off
        vids = groups(part, per)
        a = max(1, int(start or 1))
        sizes = [len(g) for g in vids]
        how = (f"{len(vids)} video{'s' if len(vids) != 1 else ''} of {sizes[0]} card{'s' if sizes[0] != 1 else ''}"
               if len(set(sizes)) == 1 else f"{len(vids)} videos ({' + '.join(map(str, sizes))} cards)")
        msg = (f"The sheet has **{len(rows)}** idioms — #{a}–#{a + len(part) - 1} make **{how}**."
               + (f" ⚠️ {len(problems)} row(s) left out: {problems[0]}" if problems else ""))
        choices = [(f"Video {k} — {g[0]['en']} … {g[-1]['en']} ({len(g)} cards)", k) for k, g in enumerate(vids, 1)]
        n = len(vids)
        return msg, gr.update(choices=choices, value=1), gr.update(
            value=f"🎬 Render all {n} video{'s' if n != 1 else ''}", interactive=True)

    def load(sheet, tab, start, count, per, k, title, sub):
        try:
            rows, part, problems = picked(sheet, tab, start, count)
            vids = groups(part, per)
            k = int(k or 1)
            if not 1 <= k <= len(vids):
                raise ValueError("Pick a video first.")
            grp = vids[k - 1]
        except Exception as e:
            raise gr.Error(_msg(e))
        title = title or grp[0].get("title") or ""
        sub = sub or grp[0].get("sub") or ""
        gr.Info(f"Video {k} of {len(vids)} ({len(grp)} cards) is in the editor."
                + (f" 🎬 Render all makes all {len(vids)}." if len(vids) > 1 else ""), duration=7)
        # this video's own clips: the old ones belong to other cards
        return icards.items_text(grp), None, title, sub

    def start(request: gr.Request):
        if not _claim(request):
            raise gr.Error("Already working on a video — please wait for it to finish.", duration=4)
        return (True, gr.update(selected="vid"), gr.update(interactive=False), gr.update(interactive=False),
                gr.update(interactive=False), "⏳ Rendering… each video appears below when it is done.",
                gr.update(value=None, visible=False), gr.update(value=None, visible=False))

    def render_all(request: gr.Request, sheet, tab, start_at, count, per, *vals, progress=gr.Progress()):
        def plan():
            rows, part, problems = picked(sheet, tab, start_at, count)
            vids = groups(part, per)
            base = values_to_project("idiomcards", vals)
            if base["idiomcards"].get("voice_on"):
                ok, why = word_import.voice_ready(DATA_DIR)
                if not ok:
                    raise ValueError("🎙️ The voices are ticked but cannot be made: " + why)
            out_dir = os.path.join(OUT_DIR, f"idiom_cards_{_stamp()}")
            os.makedirs(out_dir, exist_ok=True)
            total = len(vids)

            def jobs():
                for k, grp in enumerate(vids, 1):
                    proj = copy.deepcopy(base)
                    d = proj["idiomcards"]
                    d["items"] = icards.items_text(grp)
                    d["audio"] = []  # this video's own voices
                    d["title"], d["subtitle"] = _batch_titles(d, grp, part, k, total)
                    _ic_voices(proj, lambda x, desc, k=k: (check_stop(), progress((k - 1 + 0.15 * x) / total,
                                                                                  desc=f"Video {k} of {total}: {desc}")))
                    yield f"Idiom cards {k:02d} of {total:02d}", proj
            return out_dir, total, jobs()

        yield from _stream_batch(request, plan, progress)

    def voices_status(text, clips, on, voice=""):
        items = icards.parse_items(text)
        if not items:
            return ""
        have = {vocab_clip_key(c) for c in clips or []} - {None}
        miss = _ic_missing(items, have)
        if not miss:
            nd = sum(1 for it in items if it.get("df"))
            return f"🎙️ ✅ All **{len(items)} idioms**" + (f" and **{nd} English meanings**" if nd else "") + " have a voice"
        if on:
            ok, why = word_import.voice_ready(DATA_DIR)
            if not ok:
                return "⚠️ " + why
            if voice:
                why = "🎙️ Voice: **the one picked in 🎧 below** (this video's own)"
            return (f"🎙️ **Voices on** — 🎬 Render video first makes the {miss} missing clip{'s' if miss != 1 else ''} "
                    f"(each costs credits only once). {why}")
        if not have:
            return "No voice: music and sound effects only (tick 🎙️ or add clips w1, w2 … to read the idioms aloud)."
        return f"⚠️ **{miss} voice clip{'s' if miss != 1 else ''} missing** (the 🎙️ box is unticked)."

    def make_voices(text, clips, voice, progress=gr.Progress()):
        items = icards.parse_items(text)
        if not items:
            raise gr.Error("Write or import the idioms first.")
        ok, why = word_import.voice_ready(DATA_DIR)
        if not ok:
            raise gr.Error(why)
        try:
            made = word_import.phrase_voices(items, DATA_DIR,
                                           os.path.join(MEDIA_DIR, f"idiom_cards_voice_{_stamp()}"),
                                           lambda x, d: progress(x, desc=d), voice or None)
        except Exception as e:
            raise gr.Error(_msg(e))
        gr.Info(f"🎙️ {len(made)} voice clips are ready.", duration=5)
        return made

    def clip_map(clips):
        """{'w3' / 'w3e': path} of the clips in the list (your own and the made ones)."""
        out = {}
        for c in clips or []:
            key = vocab_clip_key(c)
            if key and key[1] in ("w", "e"):
                out[f"w{key[0]}" + ("e" if key[1] == "e" else "")] = c
        return out

    def clip_choices(text, clips, cur):
        """The Clip menu: every clip the cards need, ✅ when it is in the video, ⏳ when not made yet."""
        items = icards.parse_items(text)
        have = clip_map(clips)
        choices = []
        for clip, _, label, _, _ in word_import.phrase_jobs(items):
            n = clip[1:].rstrip("e")
            what = f"{n}. {label}" if not clip.endswith("e") else f"{n}. ↳ meaning: {items[int(n) - 1]['df']}"
            choices.append((("✅ " if clip in have else "⏳ ") + what, clip))
        keys = [c for _, c in choices]
        return gr.update(choices=choices, value=cur if cur in keys else (keys[0] if keys else None))

    def take_note(clip, own, prev, done=""):
        if own:
            return ("🎤 **This clip from the list is used in the video** (your own, or another take) — 🔄 New take "
                    "replaces it with your ElevenLabs voice" + (", ↩️ Previous take with the kept take." if prev else "."))
        return ((done + " — " if done else "") + "✅ This take is used in the video"
                + (" · ↩️ the previous take is kept (free to switch back)" if prev else "") + ".")

    def listen(clip, text, clips, voice):
        """Play the clip: the one in the list, else the cached take (never calls ElevenLabs)."""
        if not clip:
            return None, ""
        have = clip_map(clips)
        items = icards.parse_items(text)
        try:
            cached, prev = word_import.phrase_take(items, clip, DATA_DIR, None, "listen", voice or None)
        except Exception as e:
            return None, f"⚠️ {_msg(e)}"
        if clip in have:
            if cached is None:  # nothing made for this text: your recording, or a take of text you changed since
                return have[clip], ("🎤 **This clip from the list is used in the video** (your own, or made before "
                                    "the text was changed) — 🔄 New take reads the current text with your voice.")
            own = os.path.getsize(cached) != os.path.getsize(have[clip])
            return have[clip], take_note(clip, own, prev)
        if cached:
            return cached, "Made before but not in the clip list yet — 🎬 Render video adds it (no credits)."
        return None, "⏳ Not made yet — press **🎙️ Make the voices** (or 🔄 New take for just this one)."

    def take(mode):
        def fn(clip, text, clips, voice, progress=gr.Progress()):
            if not clip:
                raise gr.Error("Pick a clip first.")
            items = icards.parse_items(text)
            try:
                path, prev = word_import.phrase_take(items, clip, DATA_DIR,
                                                     os.path.join(MEDIA_DIR, f"idiom_cards_voice_{_stamp()}"), mode,
                                                     voice or None)
            except Exception as e:
                raise gr.Error(_msg(e))
            new_list = [c for c in clips or [] if clip_map([c]).get(clip) is None] + [path]
            done = "🔄 New take" if mode == "new" else "↩️ Switched to the other take"
            return new_list, path, take_note(clip, False, prev, done)
        return fn

    ui["v_make"].click(make_voices, [ui["items"], ui["audio"], ui["v_voice"]], ui["audio"])
    gr.on(triggers=[ui["items"].change, ui["audio"].change], fn=clip_choices,
          inputs=[ui["items"], ui["audio"], ui["v_pick"]], outputs=ui["v_pick"], trigger_mode="always_last",
          show_progress="hidden")
    ui["v_pick"].input(listen, [ui["v_pick"], ui["items"], ui["audio"], ui["v_voice"]], [ui["v_play"], ui["v_note"]],
                       show_progress="hidden")
    for btn, mode in ((ui["v_new"], "new"), (ui["v_back"], "back")):
        btn.click(take(mode), [ui["v_pick"], ui["items"], ui["audio"], ui["v_voice"]],
                  [ui["audio"], ui["v_play"], ui["v_note"]])

    def load_voices(cur):
        sv = el.load_settings(DATA_DIR)
        if not sv["api_key"]:
            raise gr.Error(word_import.voice_ready(DATA_DIR)[1])
        try:
            vs = el.list_voices(sv["api_key"])
        except Exception as e:
            raise gr.Error(_msg(e))
        choices = [(_saved_voice_label(sv), "")] + vs
        gr.Info(f"{len(vs)} voices found in your account — pick one, then ▶ Hear this voice.", duration=5)
        return gr.update(choices=choices, value=cur if any(i == cur for _, i in choices) else "")

    def hear(voice, text):
        """The first idiom in this voice (made once and cached: making the voices later reuses it, no extra cost)."""
        items = icards.parse_items(text)
        if not items:
            raise gr.Error("Write or import the idioms first.")
        try:
            path, _ = word_import.phrase_take(items, "w1", DATA_DIR, None, "make", voice or None)
        except Exception as e:
            raise gr.Error(_msg(e))
        return path, (f"▶ “{items[0]['en']}” in this voice — like it? Keep it picked and press 🎙️ Make the voices "
                      "(this clip is reused, no extra cost).")

    def voice_changed(voice, text, clips):
        """Another voice: the made clips in the list are swapped for that voice's takes (when made before, free) or
        taken out (made again by 🎙️ Make the voices / 🎬 Render video); your own recordings stay."""
        items = icards.parse_items(text)
        out_dir = os.path.join(MEDIA_DIR, f"idiom_cards_voice_{_stamp()}")
        keep = [c for c in clips or [] if clip_map([c]) and not word_import.is_made_clip(c, DATA_DIR)]  # your own
        own = clip_map(keep)
        made = 0
        for clip, *_ in word_import.phrase_jobs(items):
            if clip in own:
                continue
            path, _ = word_import.phrase_take(items, clip, DATA_DIR, None, "listen", voice or None)
            if path:  # made in this voice before: free, under its clip name (w3.mp3) so the video finds it
                os.makedirs(out_dir, exist_ok=True)
                dst = os.path.join(out_dir, clip + ".mp3")
                shutil.copyfile(path, dst)
                keep.append(dst)
                made += 1
        out = sum(1 for clip, *_ in word_import.phrase_jobs(items) if clip not in clip_map(keep))
        note = "🗣️ Voice changed" + (f" — {made} clip{'s' if made != 1 else ''} already made in this voice (free)"
                                      if made else "") + (
            f" — **{out} clip{'s' if out != 1 else ''} to make**: press 🎙️ Make the voices (or 🎬 Render video does it)"
            if out else " — every clip is ready") + "."
        return keep, None, note

    ui["v_load"].click(load_voices, ui["v_voice"], ui["v_voice"])
    ui["v_hear"].click(hear, [ui["v_voice"], ui["items"]], [ui["v_play"], ui["v_note"]])
    ui["v_voice"].input(voice_changed, [ui["v_voice"], ui["items"], ui["audio"]],
                        [ui["audio"], ui["v_play"], ui["v_note"]])
    gr.on(triggers=[ui["items"].change, ui["audio"].change, ui["voice"].change, ui["v_voice"].change],
          fn=voices_status, inputs=[ui["items"], ui["audio"], ui["voice"], ui["v_voice"]], outputs=ui["v_status"],
          trigger_mode="always_last", show_progress="hidden")
    ui["sheet"].change(fill_tabs, ui["sheet"], ui["tab"], show_progress="hidden")
    src = [ui["sheet"], ui["tab"], ui["start"], ui["count"], ui["per"]]
    gr.on(triggers=[c.change for c in src], fn=check, inputs=src, outputs=[ui["info"], ui["part"], ui["go"]],
          trigger_mode="always_last", show_progress="hidden")
    ui["load"].click(load, src + [ui["part"], ui["title"], ui["sub"]],
                     [ui["items"], ui["audio"], ui["title"], ui["sub"]])
    dep = ui["go"].click(start, None, [pv["busy"], pv["tabs"], pv["clip"], pv["rd"], ui["go"], pv["info"],
                                       ui["files"], ui["zip"]], queue=False)
    dep.success(render_all, src + fields,
                [pv["vid"], pv["info"], ui["files"], ui["zip"], pv["busy"], pv["tabs"], pv["clip"], pv["rd"], ui["go"]],
                **_progress_on(dep, pv["vid"]))


# ------------------------------------------------------------------ English Words: 📄 Torn pad
TP_HELP = ("**📄 Torn pad** — every word on its own sheet of torn paper, like a tear-off pad: the word rises in while "
           "**Voice 1** says it, a red pen circles it while **Voice 2** says it, the Arabic meaning writes in from the "
           "right, the sentence appears word by word as it is read (the word gets a yellow marker), its Arabic follows, "
           "and the sheet is ripped off to show the next word. The 🔚 Ending is the last sheet. The preview on the "
           "right is this video's own. **Music** (built-in or your own file, and its volume): the **🎨 Style & sound** "
           "tab — it gets quieter by itself while a voice speaks. **💾 Save project** below keeps everything (words, "
           "voices and their clips, design, music); **📂 Open project** brings it all back.")
TP_WORDS_HELP = ("One sheet per line: `English | Arabic meaning | English sentence | Arabic sentence` — e.g. "
                 "`Sanity | السلامة العقلية / العقلانية | He relied on meditation to preserve his sanity. | اعتمد على "
                 "التأمل للحفاظ على صحته العقلية.` Two meanings: split them with ` / ` (a red bar between them). The word "
                 "is found in the sentence by itself (also tragedy → tragedies); or mark it with *stars*.")


def _tp_template_path():
    path = os.path.join(APP_PROJ_DIR, "torn_pad_template.xlsx")
    if not os.path.isfile(path):
        try:
            tpad.write_template(path)
        except Exception:  # openpyxl missing: no template button
            return None
    return path


def torn_pad_ui():
    """📄 Torn pad sub-tab (English Words): its own project, words, two voices and sheet import."""
    with gr.Row(equal_height=True):
        gr.Markdown(TP_HELP)
    proj = project_bar()
    with gr.Row():
        title = gr.Textbox(label="Title over the pad (optional)", placeholder="{count} Words to Sound Smarter",
                           info="{count} = the number of words. 🎬 Render all from Excel: empty = each video's own sheet "
                                "Title; typed here = the same for every video")
        sub = gr.Textbox(label="Subtitle (optional)", rtl=True, placeholder="كلمات إنجليزية راقية")
    words = gr.Textbox(lines=10, max_lines=60, label="Words", info=TP_WORDS_HELP)
    with gr.Row():
        look = gr.Dropdown(tpad.LOOK_CHOICES, value="sage", label="Paper colour")
        ar_menu = [(f"{tpad.AR_DEFAULT} (default)", "")] + [c for c in word_posts.font_menus()[1][1:]
                                                           if c[1] != tpad.AR_DEFAULT]
        ar_font = gr.Dropdown(ar_menu, value="", label="Arabic font", info="Any font of your library that writes Arabic")
        brand = gr.Dropdown(tpad.BRANDS, value="handle", label="Brand under the pad",
                            info="The handle comes from 🎨 Style & sound. Facebook / Reels already show your page logo "
                                 "next to its name — a second logo in the video looks doubled")
    gr.Markdown("**🗣️ Two voices** — pick them from your ElevenLabs account (🔄 Load my voices). Empty = the saved "
                "voice (🔑 ElevenLabs voice in 📖 English Texts → ✍️ Paragraphs).")
    sv = el.load_settings(DATA_DIR)
    with gr.Row(equal_height=True):
        v1 = gr.Dropdown([(_saved_voice_label(sv), "")], value="", allow_custom_value=True, label="Voice 1", scale=3,
                         info="Or paste a voice ID")
        v1_hear = gr.Button("▶ Hear Voice 1", min_width=130, scale=1)
    with gr.Row(equal_height=True):
        v2 = gr.Dropdown([(_saved_voice_label(sv), "")], value="", allow_custom_value=True, label="Voice 2", scale=3,
                         info="Pick a different voice (e.g. a man and a woman)")
        v2_hear = gr.Button("▶ Hear Voice 2", min_width=130, scale=1)
    with gr.Row(equal_height=True):
        v_load = gr.Button("🔄 Load my voices", min_width=150, scale=0)
        word_by = gr.Dropdown(tpad.READERS, value="12", label="Word read by")
        sent_by = gr.Dropdown(tpad.READERS, value="12", label="Sentence read by")
    voice = gr.Checkbox(value=True, label="🎙️ Read the words and sentences aloud with these voices",
                        info="Ticked: 🎬 Render video (and ▶️ Quick motion) first makes the missing clips; each clip "
                             "costs credits only once")
    audio = gr.File(file_count="multiple", type="filepath", file_types=["audio"], height=110,
                    label="Voice clips (made for you when the box is ticked — or your own: w1 = word 1 by Voice 1, "
                          "w1e = its sentence; w1_v2 / w1e_v2 = the same by Voice 2)")
    with gr.Row(equal_height=True):
        v_status = gr.Markdown("")
        v_make = gr.Button("🎙️ Make the voices", min_width=170, scale=0)
    with gr.Accordion("🎧 Listen to the voices before rendering — and redo the ones you don't like", open=True):
        with gr.Row(equal_height=True):
            v_pick = gr.Dropdown([], label="Clip", scale=3,
                                 info="✅ = in the video · ⏳ = not made yet (🎙️ Make the voices)")
            v_new = gr.Button("🔄 New take", min_width=130, scale=1)
            v_back = gr.Button("↩️ Previous take", min_width=130, scale=1)
        v_play = gr.Audio(type="filepath", interactive=False, show_label=False, autoplay=True)
        v_note = gr.Markdown("")
    gain = gr.Slider(0, 2, value=1.0, step=0.05, label="Voice volume")
    with gr.Accordion("🎵 Background music", open=True):
        gr.Markdown("The same setting as in 🎨 Style & sound (either place changes both), saved with the project. The "
                    "music gets quieter by itself while a voice speaks.")
        with gr.Row():
            m_music = gr.Dropdown(MOODS, value="Lo-fi Chill", label="Built-in music", info="None = no music")
            m_gain = gr.Slider(0, 2, value=0.5, step=0.05, label="Music volume")
        m_file = gr.Audio(type="filepath", label="Or your own music file (replaces the built-in music)")
    with gr.Row(equal_height=True):
        gr.Markdown("---\n**📥 Words from Excel** — columns **English | Arabic meaning | English sentence | Arabic "
                    "sentence** (several meanings in one cell: split them with |; + optional **Title | Subtitle**: a "
                    "title goes on until the next one). They are cut into videos of *Words per video*; **🎬 Render "
                    "all** makes every video, each with its own voices. **Titles:** with the Title / Subtitle boxes "
                    "empty (or holding what 📥 copied from the sheet) each video takes its own from the sheet; text you "
                    "type yourself is used for every video — **{n}** = the video number, **{total}** = how many.")
        tpl = _tp_template_path()
        gr.DownloadButton("⬇️ Excel template", value=tpl, visible=bool(tpl), size="sm", min_width=130, scale=0)
    with gr.Row():
        sheet = gr.File(type="filepath", file_types=[".xlsx", ".xlsm", ".csv"], label="Words sheet (.xlsx or .csv)",
                        height=110)
        tab = gr.Dropdown([], label="Sheet (tab)", visible=False)
    with gr.Row():
        start = gr.Number(value=1, precision=0, minimum=1, label="Start at word #")
        count = gr.Number(value=0, precision=0, minimum=0, label="How many words", info="0 = all of them")
        per = gr.Slider(1, 12, value=4, step=1, label="Words per video",
                        info="Cut in order into videos of this many (the last gets what is left). With both voices "
                             "reading every sentence a word takes about 14 s: 4 words keep a video under 60 s")
    info = gr.Markdown("Upload a sheet to see how many videos it makes.")
    with gr.Row(equal_height=True):
        part = gr.Dropdown([], label="Video to put in the editor", scale=2)
        load = gr.Button("📥 Put it in the editor", min_width=170, scale=1)
        go = gr.Button("🎬 Render all videos", variant="primary", interactive=False, min_width=200, scale=1)
    zipb = gr.DownloadButton("📦 Download all (.zip)", visible=False, variant="primary")
    files = gr.File(label="Rendered videos — each one appears here as soon as it finishes", file_count="multiple",
                    visible=False, height=260)
    return dict(proj=proj, title=title, sub=sub, words=words, look=look, ar_font=ar_font, brand=brand, v1=v1, v2=v2,
                v1_hear=v1_hear, v2_hear=v2_hear, v_load=v_load, word_by=word_by, sent_by=sent_by, voice=voice,
                audio=audio, v_status=v_status, v_make=v_make, v_pick=v_pick, v_new=v_new, v_back=v_back,
                v_play=v_play, v_note=v_note, gain=gain, sheet=sheet, tab=tab, start=start, count=count, per=per,
                info=info, part=part, load=load, go=go, zip=zipb, files=files, m_music=m_music, m_gain=m_gain,
                m_file=m_file)


def mirror_music(tp, st):
    """📄 Torn pad's 🎵 Background music = a second view of 🎨 Style & sound's music fields: what you change in one
    is copied to the other (user edits only, so the two never bounce), and a loaded project / example updates both."""
    same = lambda v: v  # noqa: E731
    for a, b in ((tp["m_music"], st["music"]), (tp["m_gain"], st["music_gain"])):
        a.input(same, a, b, queue=False, show_progress="hidden")
        b.change(same, b, a, queue=False, show_progress="hidden")
    tp["m_file"].upload(same, tp["m_file"], st["music_file"], queue=False, show_progress="hidden")
    tp["m_file"].clear(lambda: None, None, st["music_file"], queue=False, show_progress="hidden")
    st["music_file"].change(same, st["music_file"], tp["m_file"], queue=False, show_progress="hidden")


def tp_fields(ui):
    """The Torn pad's own fields in TP_KEYS order."""
    return [ui["title"], ui["sub"], ui["words"], ui["look"], ui["word_by"], ui["sent_by"], ui["voice"], ui["v1"],
            ui["v2"], ui["audio"], ui["gain"], ui["ar_font"], ui["brand"]]


def wire_torn_pad(ui, pv, fields):
    def picked(sheet, tab, start, count):
        if not sheet:
            raise ValueError("Upload a words sheet first.")
        rows, problems = tpad.read_sheet(sheet, tab or None)
        if not rows:
            raise ValueError("The sheet has no usable rows." + (f" First problem: {problems[0]}" if problems else ""))
        a = max(1, int(start or 1)) - 1
        n = int(count or 0)
        part = rows[a:a + n] if n > 0 else rows[a:]
        if not part:
            raise ValueError(f"The sheet has {len(rows)} words — 'Start at' is past the end.")
        return rows, part, problems

    def groups(part, per):
        per = max(1, int(per or 4))
        return [part[i:i + per] for i in range(0, len(part), per)]

    def check(sheet, tab, start, count, per):
        off = gr.update(value="🎬 Render all videos", interactive=False)
        if not sheet:
            return "Upload a sheet to see how many videos it makes.", gr.update(choices=[], value=None), off
        try:
            rows, part, problems = picked(sheet, tab, start, count)
        except Exception as e:
            return f"⚠️ {_msg(e)}", gr.update(choices=[], value=None), off
        vids = groups(part, per)
        a = max(1, int(start or 1))
        sizes = [len(g) for g in vids]
        how = (f"{len(vids)} video{'s' if len(vids) != 1 else ''} of {sizes[0]} word{'s' if sizes[0] != 1 else ''}"
               if len(set(sizes)) == 1 else f"{len(vids)} videos ({' + '.join(map(str, sizes))} words)")
        msg = (f"The sheet has **{len(rows)}** words — #{a}–#{a + len(part) - 1} make **{how}**."
               + (f" ⚠️ {len(problems)} row(s) left out: {problems[0]}" if problems else ""))
        choices = [(f"Video {k} — {g[0]['en']} … {g[-1]['en']} ({len(g)} words)", k) for k, g in enumerate(vids, 1)]
        n = len(vids)
        return msg, gr.update(choices=choices, value=1), gr.update(
            value=f"🎬 Render all {n} video{'s' if n != 1 else ''}", interactive=True)

    def load(sheet, tab, start, count, per, k, title, sub):
        try:
            rows, part, problems = picked(sheet, tab, start, count)
            vids = groups(part, per)
            k = int(k or 1)
            if not 1 <= k <= len(vids):
                raise ValueError("Pick a video first.")
            grp = vids[k - 1]
        except Exception as e:
            raise gr.Error(_msg(e))
        gr.Info(f"Video {k} of {len(vids)} ({len(grp)} words) is in the editor."
                + (f" 🎬 Render all makes all {len(vids)}." if len(vids) > 1 else ""), duration=7)
        # this video's own clips: the old ones belong to other words
        return (tpad.words_text(grp), None, title or grp[0].get("title") or "", sub or grp[0].get("sub") or "")

    def start(request: gr.Request):
        if not _claim(request):
            raise gr.Error("Already working on a video — please wait for it to finish.", duration=4)
        return (True, gr.update(selected="vid"), gr.update(interactive=False), gr.update(interactive=False),
                gr.update(interactive=False), "⏳ Rendering… each video appears below when it is done.",
                gr.update(value=None, visible=False), gr.update(value=None, visible=False))

    def render_all(request: gr.Request, sheet, tab, start_at, count, per, *vals, progress=gr.Progress()):
        def plan():
            rows, part, problems = picked(sheet, tab, start_at, count)
            vids = groups(part, per)
            base = values_to_project("tornpad", vals)
            if base["tornpad"].get("voice_on"):
                ok, why = word_import.voice_ready(DATA_DIR)
                if not ok:
                    raise ValueError("🎙️ The voices are ticked but cannot be made: " + why)
            out_dir = os.path.join(OUT_DIR, f"torn_pad_{_stamp()}")
            os.makedirs(out_dir, exist_ok=True)
            total = len(vids)

            def jobs():
                for k, grp in enumerate(vids, 1):
                    proj = copy.deepcopy(base)
                    d = proj["tornpad"]
                    d["words"] = tpad.words_text(grp)
                    d["audio"] = []  # this video's own voices
                    d["title"], d["subtitle"] = _batch_titles(d, grp, part, k, total)
                    _tp_voices(proj, lambda x, desc, k=k: (check_stop(), progress((k - 1 + 0.15 * x) / total,
                                                                                  desc=f"Video {k} of {total}: {desc}")))
                    yield f"Torn pad {k:02d} of {total:02d}", proj
            return out_dir, total, jobs()

        yield from _stream_batch(request, plan, progress)

    def jobs_of(text, wby, sby):
        items = tpad.parse_words(text)
        return items, word_import.pad_jobs(items, wby, sby)

    def voices_status(text, clips, on, v1, v2, wby, sby):
        items, jobs = jobs_of(text, wby, sby)
        if not items:
            return ""
        have = _tp_clip_map(clips)
        miss = sum(1 for j in jobs if j[0] not in have)
        same = ("" if "1" not in str(wby) + str(sby) or "2" not in str(wby) + str(sby) or (v1 or "") != (v2 or "")
                else " ⚠️ Voice 1 and Voice 2 are the same voice — pick two different ones.")
        if not miss:
            return f"🎙️ ✅ All **{len(jobs)} clips** of the {len(items)} words are ready." + same
        if on:
            ok, why = word_import.voice_ready(DATA_DIR)
            if not ok:
                return "⚠️ " + why
            return (f"🎙️ **Voices on** — 🎬 Render video first makes the {miss} missing clip{'s' if miss != 1 else ''} "
                    f"(each costs credits only once)." + same)
        if not have:
            return "No voice: music and sound effects only (tick 🎙️ or add clips w1, w1e … to read the words aloud)."
        return f"⚠️ **{miss} voice clip{'s' if miss != 1 else ''} missing** (the 🎙️ box is unticked)."

    def make_voices(text, clips, v1, v2, wby, sby, progress=gr.Progress()):
        items = tpad.parse_words(text)
        if not items:
            raise gr.Error("Write or import the words first.")
        ok, why = word_import.voice_ready(DATA_DIR)
        if not ok:
            raise gr.Error(why)
        have = _tp_clip_map(clips)
        try:
            made = word_import.pad_voices(items, DATA_DIR, os.path.join(MEDIA_DIR, f"torn_pad_voice_{_stamp()}"),
                                          _tp_ids(v1, v2), wby, sby, set(have), lambda x, d: progress(x, desc=d))
        except Exception as e:
            raise gr.Error(_msg(e))
        gr.Info(f"🎙️ {len(made)} voice clip{'s' if len(made) != 1 else ''} made — every clip is ready.", duration=5)
        return list(have.values()) + made

    def clip_choices(text, clips, cur, wby, sby):
        """The Clip menu: every clip the video reads, ✅ when it is in the video, ⏳ when not made yet."""
        items, jobs = jobs_of(text, wby, sby)
        have = _tp_clip_map(clips)
        choices = []
        for clip, _, label, _, _, voice_n in jobs:
            k = int(clip[1:].split("_")[0].rstrip("e"))
            what = f"{k}. {items[k - 1]['en']}" + (" — sentence" if "e" in clip.split("_")[0] else "")
            choices.append((("✅ " if clip in have else "⏳ ") + f"{what} · Voice {voice_n}", clip))
        keys = [c for _, c in choices]
        return gr.update(choices=choices, value=cur if cur in keys else (keys[0] if keys else None))

    def take_note(own, prev, done=""):
        if own:
            return ("🎤 **This clip from the list is used in the video** (your own, or another take) — 🔄 New take "
                    "replaces it with the ElevenLabs voice" + (", ↩️ Previous take with the kept take." if prev else "."))
        return ((done + " — " if done else "") + "✅ This take is used in the video"
                + (" · ↩️ the previous take is kept (free to switch back)" if prev else "") + ".")

    def listen(clip, text, clips, v1, v2, wby, sby):
        """Play the clip: the one in the list, else the cached take (never calls ElevenLabs)."""
        if not clip:
            return None, ""
        have = _tp_clip_map(clips)
        items = tpad.parse_words(text)
        try:
            cached, prev = word_import.pad_take(items, clip, DATA_DIR, None, "listen", _tp_ids(v1, v2), wby, sby)
        except Exception as e:
            return None, f"⚠️ {_msg(e)}"
        if clip in have:
            if cached is None:
                return have[clip], ("🎤 **This clip from the list is used in the video** (your own, or made before "
                                    "the text or the voice was changed) — 🔄 New take reads the current text.")
            return have[clip], take_note(os.path.getsize(cached) != os.path.getsize(have[clip]), prev)
        if cached:
            return cached, "Made before but not in the clip list yet — 🎬 Render video adds it (no credits)."
        return None, "⏳ Not made yet — press **🎙️ Make the voices** (or 🔄 New take for just this one)."

    def take(mode):
        def fn(clip, text, clips, v1, v2, wby, sby, progress=gr.Progress()):
            if not clip:
                raise gr.Error("Pick a clip first.")
            items = tpad.parse_words(text)
            try:
                path, prev = word_import.pad_take(items, clip, DATA_DIR,
                                                  os.path.join(MEDIA_DIR, f"torn_pad_voice_{_stamp()}"), mode,
                                                  _tp_ids(v1, v2), wby, sby)
            except Exception as e:
                raise gr.Error(_msg(e))
            have = _tp_clip_map(clips)
            have[clip] = path
            done = "🔄 New take" if mode == "new" else "↩️ Switched to the other take"
            return list(have.values()), path, take_note(False, prev, done)
        return fn

    def load_voices(c1, c2):
        sv = el.load_settings(DATA_DIR)
        if not sv["api_key"]:
            raise gr.Error(word_import.voice_ready(DATA_DIR)[1])
        try:
            vs = el.list_voices(sv["api_key"])
        except Exception as e:
            raise gr.Error(_msg(e))
        choices = [(_saved_voice_label(sv), "")] + vs
        ids = {i for _, i in choices}
        gr.Info(f"{len(vs)} voices found in your account — pick Voice 1 and Voice 2, then ▶ Hear them.", duration=5)
        return (gr.update(choices=choices, value=c1 if c1 in ids else ""),
                gr.update(choices=choices, value=c2 if c2 in ids else ""))

    def hear(n):
        def fn(text, v1, v2, wby, sby):
            """Word 1 in this voice (made once and cached: making the voices later reuses it, no extra cost)."""
            items = tpad.parse_words(text)
            if not items:
                raise gr.Error("Write or import the words first.")
            clip = tpad.clip_name(1, "w", n)
            try:  # with the readers asked for, else (this voice reads no word) word 1 in it all the same
                job_by = str(wby) if str(n) in str(wby) else str(n)
                path, _ = word_import.pad_take(items, clip, DATA_DIR, None, "make", _tp_ids(v1, v2), job_by, sby)
            except Exception as e:
                raise gr.Error(_msg(e))
            return path, (f"▶ “{items[0]['en']}” in Voice {n} — like it? Press 🎙️ Make the voices (this clip is "
                          "reused, no extra cost).")
        return fn

    def voices_changed(v1, v2, text, clips, wby, sby):
        """Another voice: the made clips in the list are swapped for that voice's takes (when made before, free) or
        taken out (made again by 🎙️ Make the voices / 🎬 Render video); your own recordings stay."""
        items, jobs = jobs_of(text, wby, sby)
        out_dir = os.path.join(MEDIA_DIR, f"torn_pad_voice_{_stamp()}")
        own = {k: c for k, c in _tp_clip_map(clips).items() if not word_import.is_made_clip(c, DATA_DIR)}
        keep, made = dict(own), 0
        for job in jobs:
            clip = job[0]
            if clip in own:
                continue
            path, _ = word_import.pad_take(items, clip, DATA_DIR, None, "listen", _tp_ids(v1, v2), wby, sby)
            if path:  # made in this voice before: free, under its clip name so the video finds it
                os.makedirs(out_dir, exist_ok=True)
                dst = os.path.join(out_dir, clip + ".mp3")
                shutil.copyfile(path, dst)
                keep[clip] = dst
                made += 1
        out = sum(1 for j in jobs if j[0] not in keep)
        note = "🗣️ Voice changed" + (f" — {made} clip{'s' if made != 1 else ''} already made in this voice (free)"
                                      if made else "") + (
            f" — **{out} clip{'s' if out != 1 else ''} to make**: press 🎙️ Make the voices (or 🎬 Render video does it)"
            if out else " — every clip is ready") + "."
        return list(keep.values()), None, note

    vin = [ui["v1"], ui["v2"], ui["word_by"], ui["sent_by"]]
    ui["v_make"].click(make_voices, [ui["words"], ui["audio"]] + vin, ui["audio"])
    gr.on(triggers=[ui["words"].change, ui["audio"].change, ui["word_by"].change, ui["sent_by"].change],
          fn=clip_choices, inputs=[ui["words"], ui["audio"], ui["v_pick"], ui["word_by"], ui["sent_by"]],
          outputs=ui["v_pick"], trigger_mode="always_last", show_progress="hidden")
    ui["v_pick"].input(listen, [ui["v_pick"], ui["words"], ui["audio"]] + vin, [ui["v_play"], ui["v_note"]],
                       show_progress="hidden")
    for btn, mode in ((ui["v_new"], "new"), (ui["v_back"], "back")):
        btn.click(take(mode), [ui["v_pick"], ui["words"], ui["audio"]] + vin,
                  [ui["audio"], ui["v_play"], ui["v_note"]])
    ui["v_load"].click(load_voices, [ui["v1"], ui["v2"]], [ui["v1"], ui["v2"]])
    ui["v1_hear"].click(hear(1), [ui["words"]] + vin, [ui["v_play"], ui["v_note"]])
    ui["v2_hear"].click(hear(2), [ui["words"]] + vin, [ui["v_play"], ui["v_note"]])
    for dd in (ui["v1"], ui["v2"]):
        dd.input(voices_changed, [ui["v1"], ui["v2"], ui["words"], ui["audio"], ui["word_by"], ui["sent_by"]],
                 [ui["audio"], ui["v_play"], ui["v_note"]])
    gr.on(triggers=[ui["words"].change, ui["audio"].change, ui["voice"].change, ui["v1"].change, ui["v2"].change,
                    ui["word_by"].change, ui["sent_by"].change],
          fn=voices_status, inputs=[ui["words"], ui["audio"], ui["voice"]] + vin, outputs=ui["v_status"],
          trigger_mode="always_last", show_progress="hidden")
    ui["sheet"].change(fill_tabs, ui["sheet"], ui["tab"], show_progress="hidden")
    src = [ui["sheet"], ui["tab"], ui["start"], ui["count"], ui["per"]]
    gr.on(triggers=[c.change for c in src], fn=check, inputs=src, outputs=[ui["info"], ui["part"], ui["go"]],
          trigger_mode="always_last", show_progress="hidden")
    ui["load"].click(load, src + [ui["part"], ui["title"], ui["sub"]],
                     [ui["words"], ui["audio"], ui["title"], ui["sub"]])
    dep = ui["go"].click(start, None, [pv["busy"], pv["tabs"], pv["clip"], pv["rd"], ui["go"], pv["info"],
                                       ui["files"], ui["zip"]], queue=False)
    dep.success(render_all, src + fields,
                [pv["vid"], pv["info"], ui["files"], ui["zip"], pv["busy"], pv["tabs"], pv["clip"], pv["rd"], ui["go"]],
                **_progress_on(dep, pv["vid"]))


# ------------------------------------------------------------------ English Texts
TX_WORDS_HELP = ("One spoken word per line, like columns B–F of the sheet: `word | start | end | highlighted | arabic` "
                 "(times in seconds). Something in *highlighted* makes the word fly into the Word Bank; the same "
                 "several-word text on neighbouring lines (e.g. `chase away`) flies as one phrase.")
TX_BATCH_HELP = """**Every tab of the workbook = one video.** One spoken word per row:
`B word · C start · D end · E highlighted words · F arabic translation` (the word timings from ElevenLabs), plus a
**title** column (and optionally **subtitle**) with the text in its first cell. Upload the recordings: each goes to the tab
whose reading length it matches (or name it like the tab, `paragraph1.mp3`); the list below shows the match. The design, music and ending come from the other tabs."""


def _tx_template_path():
    path = os.path.join(APP_PROJ_DIR, "texts_template.xlsx")
    if not os.path.isfile(path):
        try:
            text_batch.write_template(path)
        except Exception:  # openpyxl missing: no template button
            return None
    return path


def tx_batch_tab():
    with gr.Row(equal_height=True):
        gr.Markdown(TX_BATCH_HELP)
        tpl = _tx_template_path()
        gr.DownloadButton("⬇️ Excel template", value=tpl, visible=bool(tpl), size="sm", min_width=130, scale=0)
    with gr.Row():
        sheet = gr.File(type="filepath", file_types=[".xlsx", ".xlsm", ".csv"], label="Paragraphs workbook (.xlsx)",
                        height=120)
        clips = gr.File(file_count="multiple", type="filepath", file_types=["audio"], height=120,
                        label="Recordings — one per tab (any names)")
    folder = gr.Textbox(label="…or the folder on this computer that holds the recordings (optional)",
                        placeholder=r"C:\english\readings")
    with gr.Row(equal_height=True):
        part = gr.Dropdown([], label="Tab to preview in the editor", scale=2)
        load = gr.Button("📥 Load into editor", scale=1, min_width=120)
    with gr.Row(equal_height=True):
        info = gr.Markdown("Upload a workbook to see its paragraphs.")
        go = gr.Button("🎬 Render all videos", variant="primary", interactive=False, min_width=230, scale=0)
    zipb = gr.DownloadButton("📦 Download all (.zip)", visible=False, variant="primary")
    files = gr.File(label="Rendered videos — each one appears here as soon as it finishes (a cover picture is saved "
                          "next to each)", file_count="multiple", visible=False, height=320)
    return dict(sheet=sheet, clips=clips, folder=folder, part=part, load=load, info=info, go=go, zip=zipb, files=files)


def wire_tx_batch(xl, pv, fields):
    inputs = [xl["sheet"], xl["clips"], xl["folder"]]

    def read(sheet, clips, folder):
        if not sheet:
            raise ValueError("Upload the paragraphs workbook first.")
        return text_batch.load_book(sheet, clips or [], folder or "")

    def check(sheet, clips, folder):
        off = gr.update(value="🎬 Render all videos", interactive=False)
        if not sheet:
            return "Upload a workbook to see its paragraphs.", gr.update(choices=[], value=None), off
        try:
            pars = read(sheet, clips, folder)
        except Exception as e:
            return f"⚠️ {_msg(e)}", gr.update(choices=[], value=None), off
        choices = [(f"{p['tab'] or 'Sheet'} — {p['title'] or '(no title)'}", k) for k, p in enumerate(pars) if p["rows"]]
        n = sum(1 for p in pars if p["rows"] and p["audio"])  # tabs without a recording are skipped
        go = gr.update(value=f"🎬 Render all {n} video{'s' if n != 1 else ''}" if n else "🎬 Render all videos",
                       interactive=bool(n))
        return text_batch.summary(pars), gr.update(choices=choices, value=choices[0][1] if choices else None), go

    def load_part(sheet, clips, folder, k, *vals):
        try:
            pars = read(sheet, clips, folder)
            if k is None or not 0 <= int(k) < len(pars) or not pars[int(k)]["rows"]:
                raise ValueError("Pick a tab to preview.")
            proj = text_batch.part_project(values_to_project("text", vals), pars[int(k)])
        except Exception as e:
            raise gr.Error(_msg(e))
        gr.Info("The paragraph is in the editor (📝 Text). 🎬 Render video makes only this one — "
                "🎬 Render all makes every tab.", duration=6)
        return project_to_values(proj, "text")

    def start(request: gr.Request):
        if not _claim(request):
            raise gr.Error("Already working on a video — please wait for it to finish.", duration=4)
        return (True, gr.update(selected="vid"), gr.update(interactive=False), gr.update(interactive=False),
                gr.update(interactive=False), "⏳ Rendering all videos… each one appears below as soon as it is done.",
                gr.update(value=None, visible=False), gr.update(value=None, visible=False))

    def render_all(request: gr.Request, sheet, clips, folder, *vals, progress=gr.Progress()):
        def plan():
            pars = [p for p in read(sheet, clips, folder) if p["rows"]]
            if not pars:
                raise ValueError("The workbook has no tabs with words.")
            silent = [p["tab"] for p in pars if not p["audio"]]
            pars = [p for p in pars if p["audio"]]
            if not pars:
                raise ValueError("No recordings found — upload the MP3s in 📊 Excel sheet (one per tab).")
            if silent:
                gr.Warning("Skipped (no recording): " + ", ".join(f"'{t}'" for t in silent[:6]), duration=8)
            base = values_to_project("text", vals)
            out_dir = os.path.join(OUT_DIR, f"batch_texts_{_stamp()}")
            os.makedirs(out_dir, exist_ok=True)

            def jobs():
                taken = set()
                for k, par in enumerate(pars, 1):
                    yield text_batch.video_name(par, k, taken), text_batch.part_project(base, par)
            return out_dir, len(pars), jobs()

        yield from _stream_batch(request, plan, progress)

    gr.on(triggers=[c.change for c in inputs], fn=check, inputs=inputs, outputs=[xl["info"], xl["part"], xl["go"]],
          trigger_mode="always_last", show_progress="hidden")
    xl["load"].click(load_part, inputs + [xl["part"]] + fields, fields)
    dep = xl["go"].click(start, None, [pv["busy"], pv["tabs"], pv["clip"], pv["rd"], xl["go"], pv["info"],
                                       xl["files"], xl["zip"]], queue=False)
    dep.success(render_all, inputs + fields,
                [pv["vid"], pv["info"], xl["files"], xl["zip"], pv["busy"], pv["tabs"], pv["clip"], pv["rd"], xl["go"]],
                **_progress_on(dep, pv["vid"]))


# ------------------------------------------------------------------ English Texts: ✍️ Paragraphs (ElevenLabs inside)
PARA_HELP = """**Paste paragraphs → click the words to highlight → ElevenLabs reads them → render.** One paragraph =
one video; leave an empty line between paragraphs; an optional first line `# Title`. Design, logo, music and ending
come from the other tabs."""
PARA_PASTE_HELP = ("An empty line between paragraphs. Start a paragraph with a line `# Its title` (else the title from "
                   "📝 Text is used).")


def _store(js):
    try:
        st = json.loads(js or "{}")
        return st if isinstance(st, dict) else {}
    except ValueError:
        return {}


def para_tab():
    s = el.load_settings(DATA_DIR)
    gr.Markdown(PARA_HELP)
    with gr.Accordion("🔑 ElevenLabs voice — saved on this computer only, never in projects or videos",
                      open=not s["api_key"]):
        key = gr.Textbox(value=s["api_key"], type="password", label="ElevenLabs API key",
                         info="elevenlabs.io → your profile → API keys")
        with gr.Row(equal_height=True):
            voice = gr.Dropdown([(s["voice_name"] or s["voice_id"], s["voice_id"])], value=s["voice_id"],
                                allow_custom_value=True, label="Voice", scale=3,
                                info="🔄 lists every voice in your account — or paste a voice ID")
            load_v = gr.Button("🔄 Load my voices + models", scale=1, min_width=150)
        with gr.Row():
            model = gr.Dropdown(el.model_choices(DATA_DIR, s["model"]), value=s["model"], allow_custom_value=True,
                                label="Model", info="🔄 lists the models of your account — or paste a model ID")
            speed = gr.Slider(0.7, 1.2, value=s["speed"], step=0.05, label="Speed")
        with gr.Row():
            stab = gr.Slider(0, 1, value=s["stability"], step=0.05, label="Stability",
                             info="Lower = more expressive, higher = steadier")
            sim = gr.Slider(0, 1, value=s["similarity"], step=0.05, label="Similarity to the voice")
        with gr.Row(equal_height=True):
            save_k = gr.Button("💾 Save voice settings", min_width=150)
            listen = gr.Button("▶ Listen (first sentence)", min_width=150)
            sample = gr.Audio(label="Sample", interactive=False, autoplay=True, scale=2)
    text = gr.Textbox(lines=10, max_lines=40, label="Paragraphs", info=PARA_PASTE_HELP,
                      placeholder="# The Climate Summit\nDelegates from around the world gather in Antalya …")
    meter = gr.Markdown()
    with gr.Row(equal_height=True):
        pick = gr.Dropdown([], label="Paragraph to highlight", scale=3)
        join = gr.Checkbox(value=True, label="Click the next word to make a phrase", scale=2)
    with gr.Row(equal_height=True):
        p_audio = gr.Audio(label="🔊 Voice of this paragraph — listen before rendering", interactive=False,
                           type="filepath", scale=3)
        with gr.Column(scale=2, min_width=220):
            p_listen = gr.Button("▶ Listen (makes the voice if needed)")
            p_regen = gr.Button("🔄 Regenerate voice (new take)")
            p_prev = gr.Button("↩️ Previous take")
    p_vinfo = gr.Markdown()
    ht = gr.HighlightedText([], label="👆 Click words to highlight them (click again to remove)",
                            combine_adjacent=False, show_legend=False, interactive=False)
    with gr.Row(equal_height=True):
        sug = gr.Button("✨ Suggest hard words", min_width=150)
        n_sug = gr.Slider(1, 10, value=5, step=1, label="How many", scale=2)
        clr = gr.Button("🧹 Clear highlights", min_width=140)
    words = gr.Markdown()
    alias = gr.Textbox(lines=2, max_lines=10, label="🗣️ Say it differently (optional)",
                       placeholder="COP29 = cop twenty-nine\nDr. = doctor",
                       info="The screen shows the left side, the voice reads the right side")
    gr.Markdown("**🌐 Arabic meanings** — download the sheet, write the Arabic, upload it back. Uploading a "
                "sheet also fills an empty paragraph box (tab *paragraphs*: title + English paragraph) and "
                "highlights the words of tab *words* in the text — written as in the text or in dictionary "
                "form (*go by the board*, *give (something) a wide berth*); the Word Bank then shows that form.")
    with gr.Row(equal_height=True):
        mk_xl = gr.Button("⬇️ Make the words sheet (Excel)", min_width=200)
        up_xl = gr.UploadButton("⬆️ Upload the filled sheet", file_types=[".xlsx"], min_width=200)
    xl_file = gr.File(label="Words sheet — fill column D (and the 'paragraphs' tab for full translations)",
                      visible=False, height=90)
    with gr.Row(equal_height=True):
        gen = gr.Button("🎙️ Generate voices", min_width=160)
        load = gr.Button("📥 Load this paragraph into the editor", min_width=200)
        go = gr.Button("🎬 Render all videos", variant="primary", min_width=180)
    info = gr.Markdown()
    zipb = gr.DownloadButton("📦 Download all (.zip)", visible=False, variant="primary")
    files = gr.File(label="Rendered videos (a cover picture is saved next to each)", file_count="multiple",
                    visible=False, height=260)
    store = gr.Textbox(value="{}", visible=False)
    for c in (text, store, alias):  # editing these never changes the video preview on the right
        c._no_preview = True
    return dict(key=key, voice=voice, load_v=load_v, model=model, speed=speed, stab=stab, sim=sim, save_k=save_k,
                listen=listen, sample=sample, text=text, meter=meter, pick=pick, join=join, ht=ht, sug=sug,
                n_sug=n_sug, clr=clr, words=words, alias=alias, mk_xl=mk_xl, up_xl=up_xl, xl_file=xl_file, gen=gen,
                load=load, go=go, info=info, zip=zipb, files=files, store=store, p_audio=p_audio,
                p_listen=p_listen, p_regen=p_regen, p_prev=p_prev, p_vinfo=p_vinfo)


def wire_paragraphs(ui, pv, fields):
    voice_in = [ui["key"], ui["voice"], ui["model"], ui["speed"], ui["stab"], ui["sim"]]

    def settings(key, voice, model, speed, stab, sim):
        s = el.load_settings(DATA_DIR)
        s.update(api_key=(key or "").strip(), voice_id=(voice or "").strip(), model=model or s["model"],
                 speed=float(speed), stability=float(stab), similarity=float(sim))
        return s

    def current(text, pick):
        paras = para.parse(text)
        k = int(pick) if pick is not None and str(pick).isdigit() and int(pick) < len(paras) else 0
        return paras, k

    def views(text, st_js, pick):
        paras, k = current(text, pick)
        st = _store(st_js)
        if not paras:
            return [], "_Paste a paragraph above._"
        return para.view(paras[k], st), para.words_md(paras[k], st)

    def on_text(text, pick):
        """New paragraph list; the paragraph you picked stays picked (only reset when it no longer exists)."""
        paras = para.parse(text)
        choices = [(para.label(i, p), str(i)) for i, p in enumerate(paras)]
        ok = pick is not None and str(pick).isdigit() and int(pick) < len(paras)
        if ok:
            return gr.update(choices=choices)
        return gr.update(choices=choices, value="0" if paras else None)

    def show_meter(text, st_js, alias, *rest):
        vi, vals = rest[:6], rest[6:]
        try:
            return para.meter(para.parse(text), _store(st_js), values_to_project("text", vals),
                              para.parse_aliases(alias), DATA_DIR, settings(*vi))
        except Exception as e:
            return f"⚠️ {_msg(e)}"

    def click(text, st_js, pick, join, evt: gr.SelectData):
        paras, k = current(text, pick)
        if not paras:
            return gr.update(), gr.update(), gr.update()
        st = para.toggle(paras[k], _store(st_js), int(evt.index), bool(join))
        return json.dumps(st, ensure_ascii=False), para.view(paras[k], st), para.words_md(paras[k], st)

    def do_suggest(text, st_js, pick, n):
        paras, k = current(text, pick)
        if not paras:
            raise gr.Error("Paste a paragraph first.")
        st = para.suggest(paras[k], _store(st_js), int(n))
        return json.dumps(st, ensure_ascii=False), para.view(paras[k], st), para.words_md(paras[k], st)

    def do_clear(text, st_js, pick):
        paras, k = current(text, pick)
        if not paras:
            return gr.update(), gr.update(), gr.update()
        st = para.clear(paras[k], _store(st_js))
        return json.dumps(st, ensure_ascii=False), para.view(paras[k], st), para.words_md(paras[k], st)

    def make_sheet(text, st_js):
        paras = para.parse(text)
        if not paras:
            raise gr.Error("Paste paragraphs first.")
        path = os.path.join(OUT_DIR, f"words_for_translation_{_stamp()}.xlsx")
        para.export_xlsx(paras, _store(st_js), path)
        return gr.update(value=path, visible=True)

    def read_sheet(file, text, st_js, pick):
        """The words sheet back: fills meanings / translations, highlights its words in the text and adds the
        paragraphs the paste box does not have yet (an empty box gets them all)."""
        path = file if isinstance(file, str) else getattr(file, "name", None)
        try:
            st, new_text, msg = para.import_xlsx(path, para.parse(text), _store(st_js), text)
        except Exception as e:
            raise gr.Error(f"Could not read the sheet: {_msg(e)}")
        gr.Info(msg, duration=10)
        paras, k = current(new_text if new_text is not None else text, pick)
        return (json.dumps(st, ensure_ascii=False), gr.update() if new_text is None else new_text,
                para.view(paras[k], st) if paras else [], para.words_md(paras[k], st) if paras else gr.update())

    def save_voice(*vi):
        s = settings(*vi)
        el.save_settings(DATA_DIR, **s)
        gr.Info("Voice settings saved on this computer.", duration=4)

    def load_voices(key, voice, model):
        key = (key or "").strip()
        try:
            vs = el.list_voices(key)
        except Exception as e:
            raise gr.Error(_msg(e))
        name = next((n for n, i in vs if i == voice), None)
        if name:
            el.save_settings(DATA_DIR, voice_name=name.split(" — ")[0])
        try:  # the models: a failure here keeps the menu as it was (the voices are still loaded)
            ms = el.list_models(key)
        except Exception as e:
            ms = []
            gr.Warning(f"Could not read the models of your account: {_msg(e)}", duration=6)
        if ms:
            el.save_models(DATA_DIR, ms)
        gr.Info(f"{len(vs)} voices" + (f" and {len(ms)} models" if ms else "") + " found in your account.",
                duration=4)
        return (gr.update(choices=vs, value=voice if any(i == voice for _, i in vs) else (vs[0][1] if vs else voice)),
                gr.update(choices=el.model_choices(DATA_DIR, model), value=model))

    def do_listen(text, alias, *vi):
        paras = para.parse(text)
        first = " ".join(paras[0]["words"]) if paras else "Hello! This is how your videos will sound."
        m = re.search(r"^.*?[.!?](\s|$)", first)
        p = dict(title="", words=(m.group(0) if m else first).split()[:40], key="sample")
        s = settings(*vi)
        try:
            mp3, _ = para.voice_for(p, para.parse_aliases(alias), DATA_DIR, s)
        except Exception as e:
            raise gr.Error(_msg(e))
        el.save_settings(DATA_DIR, **s)
        return mp3

    def generate(text, alias, *vi, progress=gr.Progress()):
        paras = para.parse(text)
        if not paras:
            raise gr.Error("Paste paragraphs first.")
        s = settings(*vi)
        al = para.parse_aliases(alias)
        made = 0
        for k, p in enumerate(paras):
            progress(k / len(paras), desc=f"Voice {k + 1} of {len(paras)}…")
            if para.voice_for(p, al, DATA_DIR, s, make=False) is None:
                try:
                    para.voice_for(p, al, DATA_DIR, s)
                except Exception as e:
                    raise gr.Error(f"Paragraph {k + 1}: {_msg(e)}")
                made += 1
        el.save_settings(DATA_DIR, **s)
        return f"✅ Voices ready — {made} new, {len(paras) - made} already made (no credits used for those)."

    def load_one(text, st_js, pick, alias, *rest):
        vi, vals = rest[:6], rest[6:]
        paras, k = current(text, pick)
        if not paras:
            raise gr.Error("Paste paragraphs first.")
        try:
            mp3, times = para.voice_for(paras[k], para.parse_aliases(alias), DATA_DIR, settings(*vi))
        except Exception as e:
            raise gr.Error(_msg(e))
        proj = para.project_for(values_to_project("text", vals), paras[k], _store(st_js), mp3, times)
        gr.Info(f"Paragraph {k + 1} is in the editor (📝 Text) with its voice — check the preview, 🎬 Render video "
                "makes only this one.", duration=7)
        return project_to_values(proj, "text")

    def voice_note(p, al, s, made=None):
        hit = para.voice_for(p, al, DATA_DIR, s, make=False)
        if not hit:
            return f"🎙️ Not made yet — ▶ Listen makes it ({len(para.spoken(p, al)[0])} characters of your credits)."
        prev = " · ↩️ a previous take is kept" if para.has_previous(p, al, DATA_DIR, s) else ""
        return (made or "✅ This voice is used in the video") + f" ({hit[1][-1][1]:.1f} s){prev}."

    def show_voice(text, pick, alias, *vi):
        """The paragraph's voice if it is already made (never calls ElevenLabs)."""
        paras, k = current(text, pick)
        if not paras:
            return None, ""
        s, al = settings(*vi), para.parse_aliases(alias)
        hit = para.voice_for(paras[k], al, DATA_DIR, s, make=False)
        return (hit[0] if hit else None), voice_note(paras[k], al, s)

    def voice_action(kind):
        def fn(text, pick, alias, *vi):
            paras, k = current(text, pick)
            if not paras:
                raise gr.Error("Paste paragraphs first.")
            s, al = settings(*vi), para.parse_aliases(alias)
            try:
                if kind == "listen":
                    mp3, _ = para.voice_for(paras[k], al, DATA_DIR, s)
                    note = None
                elif kind == "regen":
                    mp3, _ = para.regenerate(paras[k], al, DATA_DIR, s)
                    note = "🔄 New take — this one is now used in the video"
                else:
                    mp3, _ = para.swap_takes(paras[k], al, DATA_DIR, s)
                    note = "↩️ Back to the other take — this one is now used in the video"
            except Exception as e:
                raise gr.Error(_msg(e))
            el.save_settings(DATA_DIR, **s)
            return mp3, voice_note(paras[k], al, s, note)
        return fn

    def start(request: gr.Request):
        if not _claim(request):
            raise gr.Error("Already working on a video — please wait for it to finish.", duration=4)
        return (True, gr.update(selected="vid"), gr.update(interactive=False), gr.update(interactive=False),
                gr.update(interactive=False), "⏳ Making the voices and rendering… each video appears below when done.",
                gr.update(value=None, visible=False), gr.update(value=None, visible=False))

    def render_all(request: gr.Request, text, st_js, alias, *rest, progress=gr.Progress()):
        vi, vals = rest[:6], rest[6:]

        def plan():
            paras = para.parse(text)
            if not paras:
                raise ValueError("Paste paragraphs first.")
            st, al, s = _store(st_js), para.parse_aliases(alias), settings(*vi)
            base = values_to_project("text", vals)
            out_dir = os.path.join(OUT_DIR, f"batch_paragraphs_{_stamp()}")
            os.makedirs(out_dir, exist_ok=True)

            def jobs():
                taken = set()
                for k, p in enumerate(paras, 1):
                    try:
                        mp3, times = para.voice_for(p, al, DATA_DIR, s)
                    except Exception as e:
                        raise ValueError(f"Paragraph {k}: {_msg(e)}")
                    name = text_batch.video_name(dict(title=p["title"], tab=f"paragraph {k}"), k, taken)
                    yield name, para.project_for(base, p, st, mp3, times)
            return out_dir, len(paras), jobs()

        yield from _stream_batch(request, plan, progress)

    t, stj, pk = ui["text"], ui["store"], ui["pick"]
    t.change(on_text, [t, pk], pk, show_progress="hidden", queue=False, trigger_mode="always_last")
    gr.on(triggers=[t.change, pk.change, stj.change], fn=views, inputs=[t, stj, pk], outputs=[ui["ht"], ui["words"]],
          trigger_mode="always_last", show_progress="hidden")
    gr.on(triggers=[t.change, stj.change, ui["alias"].change, ui["voice"].change, ui["model"].change,
                    ui["speed"].change], fn=show_meter, inputs=[t, stj, ui["alias"]] + voice_in + fields,
          outputs=ui["meter"], trigger_mode="always_last", show_progress="hidden")
    # clicks answer at once (no queue): a fast second click then always sees the first one's result
    gr.on(triggers=[t.change, pk.change, ui["alias"].change, ui["voice"].change, ui["model"].change,
                    ui["speed"].change, ui["stab"].change, ui["sim"].change], fn=show_voice,
          inputs=[t, pk, ui["alias"]] + voice_in, outputs=[ui["p_audio"], ui["p_vinfo"]],
          trigger_mode="always_last", show_progress="hidden")
    for btn, kind in ((ui["p_listen"], "listen"), (ui["p_regen"], "regen"), (ui["p_prev"], "prev")):
        btn.click(voice_action(kind), [t, pk, ui["alias"]] + voice_in, [ui["p_audio"], ui["p_vinfo"]]).then(
            show_meter, [t, stj, ui["alias"]] + voice_in + fields, ui["meter"])
    ui["ht"].select(click, [t, stj, pk, ui["join"]], [stj, ui["ht"], ui["words"]], show_progress="hidden",
                    queue=False)
    ui["sug"].click(do_suggest, [t, stj, pk, ui["n_sug"]], [stj, ui["ht"], ui["words"]], queue=False)
    ui["clr"].click(do_clear, [t, stj, pk], [stj, ui["ht"], ui["words"]], queue=False)
    ui["mk_xl"].click(make_sheet, [t, stj], ui["xl_file"])
    ui["up_xl"].upload(read_sheet, [ui["up_xl"], t, stj, pk], [stj, t, ui["ht"], ui["words"]])
    ui["save_k"].click(save_voice, voice_in, None)
    ui["load_v"].click(load_voices, [ui["key"], ui["voice"], ui["model"]], [ui["voice"], ui["model"]])
    ui["listen"].click(do_listen, [t, ui["alias"]] + voice_in, ui["sample"])
    ui["gen"].click(generate, [t, ui["alias"]] + voice_in, ui["info"]).then(
        show_meter, [t, stj, ui["alias"]] + voice_in + fields, ui["meter"])
    ui["load"].click(load_one, [t, stj, pk, ui["alias"]] + voice_in + fields, fields)
    dep = ui["go"].click(start, None, [pv["busy"], pv["tabs"], pv["clip"], pv["rd"], ui["go"], pv["info"],
                                       ui["files"], ui["zip"]], queue=False)
    dep.success(render_all, [t, stj, ui["alias"]] + voice_in + fields,
                [pv["vid"], pv["info"], ui["files"], ui["zip"], pv["busy"], pv["tabs"], pv["clip"], pv["rd"], ui["go"]],
                **_progress_on(dep, pv["vid"]))


# ------------------------------------------------------------------ English in News
NEWS_HELP = """**Upload one or many short news clips → each transcript appears → click the key words → type their Arabic
→ render one, or all of them.** ElevenLabs writes every transcript with the time of each word (once per clip: the same
clip is never paid for twice). Each clip keeps its own words, meanings, headline and trim; the look, logo, music and
recap texts (⏱️ Design, 🎨 Style & sound, 🔚 Ending) are shared by all of them."""
NEWS_WORDS_HELP = ("One spoken word per line: `word | start | end | key | arabic` (times in seconds in the video). "
                   "Fix a misheard word here; `*` in key = a key word, the same text on neighbouring lines = a phrase.")
NEWS_TIPS = """💡 **Landscape (16:9) clips work best**: the video keeps its own frame and the subtitles and word cards
never cover it. A vertical clip fills the screen (subtitles and cards go over its lower half). 15–60 s, one clear
speaker, no subtitles burned into the picture, 4–6 key words. News footage is usually copyrighted: use clips you have
the right to use."""
NEWS_TYPES = [".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi"]
AUTO_PAUSE = 4.0   # automatic Arabic: ask once marking has paused this long (one request for all new key words)


def news_tab():
    s = el.load_settings(DATA_DIR)
    gr.Markdown(NEWS_HELP)
    with gr.Accordion("🔑 ElevenLabs — the API key is saved on this computer only, never in projects or videos",
                      open=not s["api_key"]):
        key = gr.Textbox(value=s["api_key"], type="password", label="ElevenLabs API key",
                         info="elevenlabs.io → your profile → API keys (it needs the Speech to Text permission). "
                              "The same key as 📖 English Texts.")
        with gr.Row(equal_height=True):
            model = gr.Dropdown(el.STT_MODELS, value="scribe_v1", label="Transcription model")
            lang = gr.Dropdown(el.STT_LANGS, value="en", label="Language spoken in the clips")
            save_k = gr.Button("💾 Save key", min_width=120)
    uploads = gr.File(label="📼 Add news clips (mp4 / mov / webm …) — one or many; each is transcribed on upload",
                      file_types=NEWS_TYPES, file_count="multiple", type="filepath", height=110)
    with gr.Row(equal_height=True):
        pick = gr.Dropdown([], label="🎞️ Clip to edit", scale=4, info="Each clip has its own words, headline and trim")
        remove = gr.Button("🗑️ Remove this clip", scale=1, min_width=150)
    headline = gr.Textbox(label="Headline of this clip (top of the video)",
                          placeholder="Heatwave pushes cities to open cooling centres")
    with gr.Row():
        trim0 = gr.Number(value=0, label="Start the clip at (s)", minimum=0)
        trim1 = gr.Number(value=0, label="End the clip at (s)", minimum=0, info="0 = the end of the video")
    with gr.Row(equal_height=True):
        speed = gr.Slider(0.5, 1.0, value=1.0, step=0.05, label="🐢 Speed of this clip", scale=3,
                          info="1 = normal · 0.75 = slower (the voice keeps its pitch and tone) — the length it "
                               "gives is shown under the buttons")
        pause = gr.Radio(NW_PAUSES, value="off", label="⏸️ Pause after each sentence", scale=2,
                         info="The picture holds in silence after every sentence (shorter after a comma): time to "
                              "take it in, the voice is never stretched. Try 0.9 speed + Short")
    with gr.Row(equal_height=True):
        again = gr.Button("📝 Transcribe again", min_width=150)
        sug = gr.Button("✨ Suggest key words", min_width=160)
        n_sug = gr.Slider(1, 10, value=5, step=1, label="How many", scale=2)
        clr = gr.Button("🧹 Clear", min_width=90)
    status = gr.Markdown()
    gr.Markdown("👆 **Click** a word to make it a key word · **drag** across words for a phrase (e.g. *cooling "
                "centres*) · click a key word again to remove it", elem_classes="nw-hint")
    ht = gr.HTML(nw.view_html([]), elem_classes="nw-tx")
    picked = gr.Textbox(elem_id="nw-ops", elem_classes="nw-hide", show_label=False, container=False)
    ts = tr.load_settings(DATA_DIR)
    with gr.Accordion("🤖 Automatic Arabic meanings (Claude) — the key is saved on this computer only",
                      open=not ts["api_key"]):
        gr.Markdown("Claude writes the Arabic of every key word **as it is used in its sentence** (e.g. *opening* "
                    "in “Cities are opening cooling centres” → تفتح), short and dictionary-style. It only fills "
                    "empty meanings — what you type is never replaced — and each word is asked once (kept on this "
                    "computer), so it costs a fraction of a cent per clip.")
        ak = gr.Textbox(value=ts["api_key"], type="password", label="Anthropic API key",
                        info="console.anthropic.com → API keys (and a little credit in Billing)")
        with gr.Row(equal_height=True):
            am = gr.Dropdown(tr.MODELS, value=ts["model"], label="Model", scale=2)
            aauto = gr.Checkbox(value=bool(ts["auto"]), label="Fill the Arabic automatically when I pause marking key "
                                "words (one request for all of them) and before 🎬 Render all clips", scale=3)
            asave = gr.Button("💾 Save", min_width=90, scale=1)
        u = tr.usage(DATA_DIR)
        aspent = gr.Markdown(f"💳 Spent so far from this computer: **{tr.money(u['total'])}** "
                             f"({u['requests']} request{'s' if u['requests'] != 1 else ''}) — the exact cost of every "
                             "request, from the tokens Anthropic reports")
    params = inspect.signature(gr.Dataframe.__init__).parameters  # Gradio 5 and 6 name these differently
    kw = {"static_columns": [0, 1]} if "static_columns" in params else {}
    kw["column_count" if "column_count" in params else "col_count"] = (4, "fixed")
    meanings = gr.Dataframe(headers=["#", "Key word", "Arabic meaning (type here)", "🔁 Repeat (extra times)"],
                            datatype=["number", "str", "str", "number"], interactive=True, wrap=True,
                            label="🌐 Arabic meanings — and 🔁 how many times the video replays each key word "
                                  "(0 = once, as spoken)", elem_classes="nw-meanings", **kw)
    with gr.Row(equal_height=True):
        afill = gr.Button("🪄 Fill missing meanings (all clips)", min_width=220)
        aredo = gr.Checkbox(value=False, label="Redo the meanings already there too", min_width=200)
    acost = gr.Markdown()
    with gr.Group():
        asel = gr.Markdown("👆 **Don't like a meaning?** Click its row in the table, then 🔄.")
        with gr.Row(equal_height=True):
            ahint = gr.Textbox(label="Hint for Claude (optional)", scale=3,
                               placeholder="as a verb · the political meaning · shorter · Egyptian Arabic …")
            aalt = gr.Button("🔄 Suggest other meanings", min_width=200, scale=2)
        apick = gr.Radio([], label="Pick the meaning you like (it replaces the old one) — or type your own in the "
                                   "table", visible=False)
    with gr.Row(equal_height=True):
        mk_xl = gr.Button("⬇️ Key words → Excel (all clips)", min_width=200)
        up_xl = gr.UploadButton("⬆️ Upload the filled sheet", file_types=[".xlsx"], min_width=200)
    xl_file = gr.File(label="Key-words sheet — fill the yellow columns (Arabic meaning, Repeat), save, upload it back",
                      visible=False, height=90)
    with gr.Accordion("✏️ Words (advanced) — fix a misheard word or a time", open=False):
        words = gr.Textbox(lines=12, max_lines=40, label="Words", info=NEWS_WORDS_HELP)
    with gr.Row(equal_height=True):
        go = gr.Button("🎬 Render all clips", variant="primary", min_width=180)
    info = gr.Markdown()
    zipb = gr.DownloadButton("📦 Download all (.zip)", visible=False, variant="primary")
    files = gr.File(label="Rendered videos", file_count="multiple", visible=False, height=220)
    gr.Markdown(NEWS_TIPS)
    video = gr.Textbox(visible=False)            # the clip being edited (its file)
    clips = gr.Textbox(value="[]", visible=False)  # every clip: [{video, headline, trim_start, trim_end, words}]
    cur = gr.Number(value=0, precision=0, visible=False)  # which one is in the editor
    clips._no_preview = cur._no_preview = True
    return dict(key=key, model=model, lang=lang, save_k=save_k, uploads=uploads, pick=pick, remove=remove,
                headline=headline, trim0=trim0, trim1=trim1, again=again, sug=sug, n_sug=n_sug, clr=clr,
                status=status, picked=picked, ht=ht, meanings=meanings, words=words, go=go, info=info, zip=zipb,
                files=files, video=video, clips=clips, cur=cur, speed=speed, pause=pause, mk_xl=mk_xl, up_xl=up_xl,
                xl_file=xl_file, ak=ak, am=am, aauto=aauto, asave=asave, afill=afill, aredo=aredo,
                pending=gr.State({}), aspent=aspent, acost=acost, asel=asel, ahint=ahint, aalt=aalt,
                apick=apick, arow=gr.State(-1), aseen=gr.State(None), atimer=gr.Timer(1.5))


def news_design_tab():
    with gr.Tab("⏱️ Design"):
        with gr.Column(elem_classes="pane"):
            look = gr.Radio(NW_LOOKS, value="pop", label="Look (all clips)",
                            info="Pop = 1-3 huge words + yellow stickers · Breaking = dark, framed video · Studio = "
                                 "light · TV broadcast = lower thirds + ticker · Newspaper = newsprint + clippings")
            accent = gr.Dropdown(NW_ACCENTS, value="red", label="Accent colour")
            with gr.Row():
                tag = gr.Textbox(label="Tag (top right)", placeholder="NEWS")
                label = gr.Textbox(label="Small line under the name", placeholder="ENGLISH IN NEWS",
                                   info="Newspaper look: the paper's name")
            gain = gr.Slider(0, 2, value=1.0, step=0.05, label="Clip volume")
            ending_on = gr.Checkbox(value=True, label="Recap of all key words at the end (texts in 🔚 Ending)")
            recap = gr.Radio(NW_RECAPS, value="flashcards", label="Recap design",
                             info="Flashcards = cards dealt from a deck, flip in, land and shine; a ring counts the "
                                  "words and bursts into a ✓ — every video gets its own colours. Table = one card "
                                  "with every word and its Arabic.")
            gr.Markdown("**🏷️ Your logo** (remove the picture for no logo)")
            with gr.Row():
                logo = gr.Image(value=TX_LOGO, type="filepath", label="Logo (square PNG)", height=170, scale=1)
                with gr.Column(scale=2):
                    bname = gr.Textbox(value="LOGOLEPT", label="Name beside the logo", info="Empty = the logo alone")
                    lshape = gr.Radio(TX_LOGO_SHAPES, value="circle", label="Logo shape")
    return dict(look=look, accent=accent, tag=tag, label=label, gain=gain, ending_on=ending_on, recap=recap, logo=logo,
                bname=bname, lshape=lshape)


def _clips(js):
    try:
        v = json.loads(js or "[]")
    except ValueError:
        return []
    return [c for c in v if isinstance(c, dict)] if isinstance(v, list) else []


def _clip(video, headline, t0, t1, words, speed=1.0, pause="off"):
    return {"video": video or "", "headline": headline or "", "trim_start": float(t0 or 0),
            "trim_end": float(t1 or 0), "words": words or "", "speed": float(speed or 1.0),
            "pause": _pause(pause)}


def _pause(v):
    return v if v in {k for _, k in NW_PAUSES} else "off"


def _clip_label(i, c):
    name = os.path.basename(c.get("video") or "") or "(no video)"
    words = nw.load(c.get("words"))
    if not words:
        return f"{i + 1}. {name} — ⚠️ no transcript yet"
    gs = nw.groups(words)
    miss = sum(1 for g in gs if not g["ar"])
    return f"{i + 1}. {name} — {len(gs)} key word{'s' if len(gs) != 1 else ''}" + (f" (⚠️ {miss} without Arabic)"
                                                                                     if miss else "")


def _clip_len(path):
    try:
        return nw_probe(path)[2] if path and os.path.isfile(path) else None
    except Exception:
        return None


def _media_path(path):
    """A saved clip whose file moved (older save, another computer): find it by name in projects/media."""
    if not path or os.path.isfile(path):
        return path
    alt = os.path.join(MEDIA_DIR, os.path.basename(path))
    return alt if os.path.isfile(alt) else path


def news_project(base, c):
    """The project of one clip: the shared design + this clip's file, headline, trim and words."""
    p = copy.deepcopy(base)
    p["news"].update(video=c.get("video") or "", headline=c.get("headline") or "",
                     trim_start=float(c.get("trim_start") or 0), trim_end=float(c.get("trim_end") or 0),
                     words=c.get("words") or "", speed=float(c.get("speed") or 1.0),
                     pause=_pause(c.get("pause")), clips="[]", clip_index=0)
    return p


def wire_news(ui, pv, fields):
    clip_in = [ui["video"], ui["headline"], ui["trim0"], ui["trim1"], ui["words"], ui["speed"], ui["pause"]]
    clip_out = list(clip_in)

    def stt(path, key, model, lang):
        key = (key or "").strip() or el.load_settings(DATA_DIR)["api_key"]
        return nw.from_stt(el.transcribe(path, os.path.join(DATA_DIR, "stt"), key, model, lang))

    def commit(clips, i, *cur):
        """The editor's clip back into the list — only onto the same file (never onto another clip)."""
        rec = _clip(*cur)
        if 0 <= i < len(clips) and clips[i].get("video") == rec["video"]:
            clips[i] = rec
        elif not clips and rec["video"]:
            clips.append(rec)
        return clips

    def sync(js, cur, *vals):
        clips = _clips(js)
        new = commit([dict(c) for c in clips], int(cur or 0), *vals)
        return gr.update() if new == clips else json.dumps(new, ensure_ascii=False)

    def show(js, cur):
        clips = _clips(js)
        choices = [(_clip_label(i, c), str(i)) for i, c in enumerate(clips)]
        i = int(cur or 0)
        return gr.update(choices=choices, value=str(i) if 0 <= i < len(clips) else None)

    def load_clip(clips, i):
        if 0 <= i < len(clips):
            c = clips[i]
            return (_media_path(c.get("video")), c.get("headline") or "", c.get("trim_start") or 0,
                    c.get("trim_end") or 0, c.get("words") or "", float(c.get("speed") or 1.0),
                    _pause(c.get("pause")))
        return "", "", 0, 0, "", 1.0, "off"

    def switch(pick, js, cur, *vals):
        clips = commit(_clips(js), int(cur or 0), *vals)
        i = int(pick) if pick is not None and str(pick).isdigit() else 0
        return (json.dumps(clips, ensure_ascii=False), i, *load_clip(clips, i))

    def add(files, js, cur, *rest, progress=gr.Progress()):
        vals, (key, model, lang) = rest[:len(clip_in)], rest[len(clip_in):]
        clips = commit(_clips(js), int(cur or 0), *vals)
        paths = [f if isinstance(f, str) else getattr(f, "name", None) for f in (files or [])]
        have = {(os.path.basename(c["video"]), os.path.getsize(c["video"]) if os.path.isfile(c["video"]) else -1)
                for c in clips}
        first, errors, skipped = None, [], 0
        for k, path in enumerate(p for p in paths if p):
            if (os.path.basename(path), os.path.getsize(path)) in have:
                skipped += 1
                continue
            progress(k / max(1, len(paths)), desc=f"Transcribing {os.path.basename(path)}…")
            try:
                nw_probe(path)   # a real video, with a length?
            except Exception as e:
                errors.append(_msg(e))
                continue
            try:
                words = stt(path, key, model, lang)
            except Exception as e:  # the clip is added; 📝 Transcribe again once the problem is fixed
                errors.append(f"{os.path.basename(path)}: {_msg(e)}")
                words = ""
            clips.append(_clip(path, "", 0, 0, words, 1.0, "off"))
            first = len(clips) - 1 if first is None else first
        msg = []
        if first is not None:
            n_new = len(clips) - first
            msg.append(f"✅ Added {n_new} clip{'s' if n_new != 1 else ''} — pick one in 🎞️ Clip to edit, click its "
                       "key words and type their Arabic.")
        if skipped:
            msg.append(f"{skipped} already in the list (skipped).")
        if errors:
            gr.Warning("⚠️ " + " · ".join(errors[:3]), duration=12)
            msg.append("⚠️ " + " · ".join(errors))
        i = first if first is not None else int(cur or 0)
        return (json.dumps(clips, ensure_ascii=False), i, *load_clip(clips, i), None, "  \n".join(msg) or gr.update())

    def remove(js, cur, *vals):
        clips = commit(_clips(js), int(cur or 0), *vals)
        i = int(cur or 0)
        if 0 <= i < len(clips):
            clips.pop(i)
        i = max(0, min(i, len(clips) - 1))
        return (json.dumps(clips, ensure_ascii=False), i, *load_clip(clips, i))

    def retranscribe(path, words, key, model, lang, progress=gr.Progress()):
        if not path:
            raise gr.Error("Add a clip first.")
        progress(0.2, desc="ElevenLabs is writing the transcript…")
        try:
            new = stt(path, key, model, lang)
        except Exception as e:
            raise gr.Error(_msg(e))
        if nw.groups(nw.load(words)):
            gr.Info("New transcript: the key words of this clip were cleared — click them again.", duration=8)
        return new

    def refresh(text, path, t0, t1, speed, recap, pause):
        words = nw.load(text)
        rep = nw.report(words, _clip_len(path))
        ln = _clip_len(path)
        if ln:
            try:
                rep += "  \n" + nw_length({"trim_start": t0, "trim_end": t1, "speed": speed, "words": text,
                                           "pause": pause, "recap_style": recap}, ln)
            except Exception:
                pass
        if path and words:
            ln = _clip_len(path) or 0
            if ln and float(t0 or 0) > ln - 0.5:
                rep += f" · ⚠️ the start ({float(t0):.1f} s) is past the end of the video — the whole clip is used"
            elif float(t1 or 0) and float(t1) <= float(t0 or 0) + 0.5:
                rep += " · ⚠️ the end is before the start — the clip runs to the end of the video"
        return nw.view_html(words), nw.table(words), rep

    def pick_words(text, msg):
        """The browser's marks (`NW_PICK_JS`: "<word count>|<ranges>|<n>") -> the Words box."""
        try:
            n, spec, _ = (msg or "").split("|")
            words = nw.apply_ranges(nw.load(text), spec, int(n))
        except ValueError:
            return gr.update()
        return gr.update() if words is None else nw.dump(words)

    def do_suggest(text, n):
        words = nw.load(text)
        if not words:
            raise gr.Error("Add a clip first (or paste the words).")
        return nw.dump(nw.suggest(words, int(n)))

    def do_clear(text):
        return nw.dump(nw.clear(nw.load(text)))

    def meanings_in(text, rows):
        words = nw.load(text)
        rows = rows.values.tolist() if hasattr(rows, "values") else (rows or [])
        return nw.dump(nw.set_meanings(words, rows))

    def save_key(key):
        el.save_settings(DATA_DIR, api_key=(key or "").strip())
        gr.Info("ElevenLabs key saved on this computer.", duration=4)

    def ai(key, model):
        return {"api_key": (key or "").strip() or tr.load_settings(DATA_DIR)["api_key"], "model": model}

    def save_ai(key, model, auto):
        tr.save_settings(DATA_DIR, api_key=(key or "").strip(), model=model, auto=bool(auto))
        gr.Info("Saved on this computer.", duration=4)

    asked, last_err = set(), [""]   # words already asked in this session (an empty answer is not asked again)

    def spent_md():
        u = tr.usage(DATA_DIR)
        return (f"💳 Spent so far from this computer: **{tr.money(u['total'])}** ({u['requests']} request"
                f"{'s' if u['requests'] != 1 else ''}) — the exact cost of every request, from the tokens Anthropic "
                "reports")

    def auto_ask(text, seen, key, model, auto):
        """Every tick of the timer: once the key words have stopped changing for AUTO_PAUSE s, the Arabic of all the
        new ones in ONE request (auto_merge puts it in) — not one request per click. `seen` = (words text hash,
        when that text was first seen)."""
        h = hashlib.sha1(str(text or "").encode("utf-8")).hexdigest()
        now = time.time()
        if not seen or seen[0] != h:                    # the words just changed: start waiting again
            return {}, gr.update(), gr.update(), (h, now)
        st = ai(key, model)
        if not auto or not st["api_key"] or now - seen[1] < AUTO_PAUSE:
            return {}, gr.update(), gr.update(), seen
        words = nw.load(text)
        todo = [(w, sn) for w, sn in nw.missing(words) if (st["model"], w, sn) not in asked]
        if not todo:
            return {}, gr.update(), gr.update(), seen
        asked.update((st["model"], w, sn) for w, sn in todo)
        try:
            found, cost = nw.ask_missing(words, DATA_DIR, st)
            last_err[0] = ""
        except Exception as e:
            asked.difference_update((st["model"], w, sn) for w, sn in todo)
            if _msg(e) != last_err[0]:   # say it once, not on every click
                last_err[0] = _msg(e)
                gr.Warning(f"Automatic Arabic: {_msg(e)}", duration=10)
            return {}, f"⚠️ Automatic Arabic: {_msg(e)}", gr.update(), seen
        n = len(found)
        line = (f"🤖 {n} meaning{'s' if n != 1 else ''} by Claude · " + tr.cost_line(DATA_DIR, cost)) if cost else \
            f"🤖 {n} meaning{'s' if n != 1 else ''} from words already asked · cost $0"
        return found, line, spent_md(), seen

    def auto_merge(text, found):
        if not found:
            return gr.update()
        words = nw.load(text)   # the words as they are NOW (more may have been marked meanwhile)
        return nw.dump(words) if nw.apply_meanings(words, found) else gr.update()

    def fill_all(js, cur, key, model, redo, *vals, progress=gr.Progress()):
        st = ai(key, model)
        if not st["api_key"]:
            raise gr.Error("Add your Anthropic API key first (🤖 Automatic Arabic meanings).")
        clips = commit(_clips(js), int(cur or 0), *vals)
        total, spent, errors = 0, 0.0, []
        for k, c in enumerate(clips):
            words = nw.load(c.get("words"))
            if not nw.missing(words, bool(redo)):
                continue
            progress(k / max(1, len(clips)), desc=f"Arabic for {os.path.basename(c.get('video') or '')}…")
            try:
                words, n, cost = nw.auto_fill(words, DATA_DIR, st, bool(redo))
            except Exception as e:
                errors.append(_msg(e))
                break
            c["words"] = nw.dump(words)
            total, spent = total + n, spent + cost
        if errors:
            gr.Warning(f"Automatic Arabic: {errors[0]}", duration=10)
        if total:
            msg = f"🪄 {total} Arabic meaning{'s' if total != 1 else ''} filled · " + tr.cost_line(DATA_DIR, spent)
        else:
            msg = "Every key word already has its Arabic." if not errors else "⚠️ " + errors[0]
        i = int(cur or 0)
        return (json.dumps(clips, ensure_ascii=False), clips[i]["words"] if 0 <= i < len(clips) else gr.update(),
                msg, spent_md())

    def pick_row(text, evt: gr.SelectData):
        """A click in the meanings table selects that key word for 🔄."""
        row = evt.index[0] if isinstance(evt.index, (list, tuple)) else evt.index
        ks = nw.key_sentence(nw.load(text), int(row))
        if not ks:
            return -1, gr.update()
        ar = nw.table(nw.load(text))[int(row)][2]
        return int(row), (f"Selected **{ks[0]}** → {ar or '_(no meaning yet)_'} — press 🔄 for 3 other meanings "
                          "(≈ $0.002 with Opus)")

    def other_meanings(text, row, hint, key, model):
        st = ai(key, model)
        if not st["api_key"]:
            raise gr.Error("Add your Anthropic API key first (🤖 Automatic Arabic meanings).")
        words = nw.load(text)
        ks = nw.key_sentence(words, int(row if row is not None else -1))
        if not ks:
            raise gr.Error("Click the row of the word in the meanings table first.")
        current = nw.table(words)[int(row)][2]
        try:
            opts, cost = tr.alternatives(ks[0], ks[1], [current], hint, DATA_DIR, st)
        except Exception as e:
            raise gr.Error(_msg(e))
        return (gr.update(choices=opts, value=None, visible=True,
                          label=f"Other meanings for “{ks[0]}” — click one to use it ({tr.cost_line(DATA_DIR, cost)})"),
                spent_md())

    def use_meaning(text, row, choice):
        if not choice:
            return gr.update(), gr.update()
        words = nw.set_meaning(nw.load(text), int(row), choice)
        return nw.dump(words), gr.update(visible=False, value=None)

    def make_sheet(js, cur, *vals):
        clips = commit(_clips(js), int(cur or 0), *vals)
        if not clips:
            raise gr.Error("Add clips and mark their key words first.")
        path = os.path.join(OUT_DIR, f"news_key_words_{_stamp()}.xlsx")
        path, n = nw.export_xlsx(clips, path)
        if not n:
            raise gr.Error("No key words yet — click words in the transcripts first.")
        gr.Info(f"{n} key word{'s' if n != 1 else ''} in the sheet: fill the Arabic (yellow column), save, then "
                "⬆️ upload it back.", duration=8)
        return json.dumps(clips, ensure_ascii=False), gr.update(value=path, visible=True)

    def read_sheet(file, js, cur, *vals):
        path = file if isinstance(file, str) else getattr(file, "name", None)
        clips = commit(_clips(js), int(cur or 0), *vals)
        try:
            clips, msg = nw.import_xlsx(path, clips)
        except Exception as e:
            raise gr.Error(f"Could not read the sheet: {_msg(e)}")
        gr.Info(msg, duration=10)
        i = int(cur or 0)
        words = clips[i]["words"] if 0 <= i < len(clips) else gr.update()
        return json.dumps(clips, ensure_ascii=False), words, msg

    def start(request: gr.Request):
        if not _claim(request):
            raise gr.Error("Already working on a video — please wait for it to finish.", duration=4)
        return (True, gr.update(selected="vid"), gr.update(interactive=False), gr.update(interactive=False),
                gr.update(interactive=False), "⏳ Rendering all clips… each video appears below as soon as it is done.",
                gr.update(value=None, visible=False), gr.update(value=None, visible=False))

    def render_all(request: gr.Request, key, model, auto, *vals, progress=gr.Progress()):
        def plan():
            base = values_to_project("news", vals)
            n = base["news"]
            clips = commit(_clips(n.get("clips")), int(n.get("clip_index") or 0), n.get("video"), n.get("headline"),
                           n.get("trim_start"), n.get("trim_end"), n.get("words"), n.get("speed"), n.get("pause"))
            st = ai(key, model)
            if auto and st["api_key"] and any(nw.missing(nw.load(c.get("words"))) for c in clips):
                progress(0, desc="Filling the missing Arabic meanings…")
                try:
                    for c in clips:
                        words, n, _ = nw.auto_fill(nw.load(c.get("words")), DATA_DIR, st)
                        if n:
                            c["words"] = nw.dump(words)
                except Exception as e:   # the videos still render; the words without Arabic show none
                    gr.Warning(f"Automatic Arabic: {_msg(e)}", duration=10)
            ready = [c for c in clips if os.path.isfile(_media_path(c.get("video")) or "") and nw.load(c.get("words"))]
            left = len(clips) - len(ready)
            if not ready:
                raise ValueError("No clip is ready — add clips and wait for their transcripts.")
            if left:
                gr.Warning(f"{left} clip{'s' if left != 1 else ''} skipped (no transcript, or the file is missing).",
                           duration=8)
            bare = [os.path.basename(c.get("video") or "") for c in ready if not nw.groups(nw.load(c.get("words")))]
            if bare:
                gr.Warning("No key words yet (subtitles only): " + ", ".join(bare[:4]), duration=8)
            out_dir = os.path.join(OUT_DIR, f"batch_news_{_stamp()}")
            os.makedirs(out_dir, exist_ok=True)

            def jobs():
                taken = set()
                for k, c in enumerate(ready, 1):
                    c = dict(c, video=_media_path(c.get("video")))
                    stem = re.sub(r"[^\w\- ]+", "", os.path.splitext(os.path.basename(c["video"]))[0]).strip() or "clip"
                    name = f"{k:02d} {stem}"[:80]
                    while name in taken:
                        name += "_"
                    taken.add(name)
                    yield name, news_project(base, c)
            return out_dir, len(ready), jobs()

        yield from _stream_batch(request, plan, progress)

    keys = [ui["key"], ui["model"], ui["lang"]]
    ui["uploads"].upload(add, [ui["uploads"], ui["clips"], ui["cur"]] + clip_in + keys,
                         [ui["clips"], ui["cur"]] + clip_out + [ui["uploads"], ui["info"]])
    ui["pick"].input(switch, [ui["pick"], ui["clips"], ui["cur"]] + clip_in, [ui["clips"], ui["cur"]] + clip_out)
    ui["remove"].click(remove, [ui["clips"], ui["cur"]] + clip_in, [ui["clips"], ui["cur"]] + clip_out)
    gr.on(triggers=[c.change for c in clip_in], fn=sync, inputs=[ui["clips"], ui["cur"]] + clip_in,
          outputs=ui["clips"], trigger_mode="always_last", show_progress="hidden")
    gr.on(triggers=[ui["clips"].change, ui["cur"].change], fn=show, inputs=[ui["clips"], ui["cur"]],
          outputs=ui["pick"], trigger_mode="always_last", show_progress="hidden")
    gr.on(triggers=[ui["words"].change, ui["video"].change, ui["trim0"].change, ui["trim1"].change,
                    ui["speed"].change, ui["recap"].change, ui["pause"].change], fn=refresh,
          inputs=[ui["words"], ui["video"], ui["trim0"], ui["trim1"], ui["speed"], ui["recap"], ui["pause"]],
          outputs=[ui["ht"], ui["meanings"], ui["status"]], trigger_mode="always_last", show_progress="hidden")
    ui["again"].click(retranscribe, [ui["video"], ui["words"]] + keys, ui["words"])
    ui["picked"].change(pick_words, [ui["words"], ui["picked"]], ui["words"], queue=False, show_progress="hidden")
    ui["sug"].click(do_suggest, [ui["words"], ui["n_sug"]], ui["words"])
    ui["clr"].click(do_clear, ui["words"], ui["words"])
    ui["meanings"].input(meanings_in, [ui["words"], ui["meanings"]], ui["words"], show_progress="hidden")
    ui["save_k"].click(save_key, ui["key"], None)
    ui["asave"].click(save_ai, [ui["ak"], ui["am"], ui["aauto"]], None)
    ui["atimer"].tick(auto_ask, [ui["words"], ui["aseen"], ui["ak"], ui["am"], ui["aauto"]],
                      [ui["pending"], ui["acost"], ui["aspent"], ui["aseen"]], show_progress="hidden",
                      concurrency_limit=1) \
        .then(auto_merge, [ui["words"], ui["pending"]], ui["words"], queue=False, show_progress="hidden")
    ui["afill"].click(fill_all, [ui["clips"], ui["cur"], ui["ak"], ui["am"], ui["aredo"]] + clip_in,
                      [ui["clips"], ui["words"], ui["acost"], ui["aspent"]])
    ui["meanings"].select(pick_row, ui["words"], [ui["arow"], ui["asel"]], queue=False, show_progress="hidden")
    ui["aalt"].click(other_meanings, [ui["words"], ui["arow"], ui["ahint"], ui["ak"], ui["am"]],
                     [ui["apick"], ui["aspent"]])
    ui["apick"].input(use_meaning, [ui["words"], ui["arow"], ui["apick"]], [ui["words"], ui["apick"]])
    ui["pick"].input(lambda: (-1, gr.update(visible=False), "👆 **Don't like a meaning?** Click its row in the "
                              "table, then 🔄."), None, [ui["arow"], ui["apick"], ui["asel"]], queue=False)
    ui["mk_xl"].click(make_sheet, [ui["clips"], ui["cur"]] + clip_in, [ui["clips"], ui["xl_file"]])
    ui["up_xl"].upload(read_sheet, [ui["up_xl"], ui["clips"], ui["cur"]] + clip_in,
                       [ui["clips"], ui["words"], ui["info"]])
    dep = ui["go"].click(start, None, [pv["busy"], pv["tabs"], pv["clip"], pv["rd"], ui["go"], pv["info"],
                                       ui["files"], ui["zip"]], queue=False)
    dep.success(render_all, [ui["ak"], ui["am"], ui["aauto"]] + fields,
                [pv["vid"], pv["info"], ui["files"], ui["zip"], pv["busy"], pv["tabs"], pv["clip"], pv["rd"], ui["go"]],
                **_progress_on(dep, pv["vid"]))


# ------------------------------------------------------------------ Know a Country
KC_TEMPLATE = os.path.join(APP_PROJ_DIR, "know_country_template.xlsx")
KC_CACHE = os.path.join(DATA_DIR, "cache")
KC_ALL = "All rows"
KC_HELP = """**One Excel row = one video.** Download the template, fill one row per country — figures with their
dates and sources, facts, top exports, countries to compare with (true-size drag), cities for the distances —
then upload it here, pick a country (or *All rows*) and press **Render**.
Use **Quick check** first: it draws one picture in about half a minute, so you can catch a typo before the long
render. A video takes about 15–25 minutes (it is drawn on 2 processes); the sheet tab **guide** explains every
column, and the **areas** tab holds the areas used in the comparisons (green rows are verified)."""


def know_country_tab():
    with gr.Row(equal_height=True):
        gr.Markdown(KC_HELP)
        gr.DownloadButton("⬇️ Excel template", value=KC_TEMPLATE if os.path.isfile(KC_TEMPLATE) else None,
                          visible=os.path.isfile(KC_TEMPLATE), size="sm", min_width=130, scale=0)
    with gr.Row():
        sheet = gr.File(type="filepath", file_types=[".xlsx"], label="Countries sheet (.xlsx)", height=120, scale=2)
        pick = gr.Dropdown([], label="Country", info="A row of the sheet — or All rows", scale=1)
    with gr.Row():
        still = gr.Button("🖼️ Quick check (one picture)", interactive=False)
        go = gr.Button("🎬 Render video", variant="primary", interactive=False)
        kc_stop = gr.Button("⏹ Stop", variant="stop", scale=0, min_width=90)
    info = gr.Markdown("Upload the countries sheet to start.")
    with gr.Row(equal_height=False):
        img = gr.Image(label="Quick check", height=560, visible=False, interactive=False)
        vid = gr.Video(label="Video", height=640, visible=False)
    files = gr.File(label="Rendered videos", file_count="multiple", visible=False, height=200)

    def loaded(path):
        if not path:
            return gr.update(choices=[], value=None), gr.update(interactive=False), gr.update(interactive=False), \
                "Upload the countries sheet to start."
        try:
            names = kc_video.countries_in(path)
        except Exception as e:
            raise gr.Error(f"Could not read the sheet: {e}")
        if not names:
            return gr.update(choices=[], value=None), gr.update(interactive=False), gr.update(interactive=False), \
                "The **countries** tab has no rows yet."
        choices = names + ([KC_ALL] if len(names) > 1 else [])
        return (gr.update(choices=choices, value=names[0]), gr.update(interactive=True), gr.update(interactive=True),
                f"Found {len(names)} countr{'y' if len(names) == 1 else 'ies'}: " + ", ".join(names))

    def quick(request: gr.Request, path, country, progress=gr.Progress()):
        if not path or not country:
            raise gr.Error("Upload the sheet and pick a country first.")
        country = kc_video.countries_in(path)[0] if country == KC_ALL else country
        if not _claim(request):
            raise gr.Error("Already working on a video — please wait for it to finish.", duration=4)
        try:
            progress(0.1, desc="Drawing one picture…")
            out = os.path.join(OUT_DIR, f"know_country_check_{_stamp()}.png")
            kc_video.preview(country, path, out, cache_dir=KC_CACHE)
            return gr.update(value=out, visible=True), f"Quick check of **{country}** — looks right? Press 🎬 Render video."
        except Exception as e:
            raise gr.Error(str(e))
        finally:
            _release(request)

    def render(request: gr.Request, path, country, progress=gr.Progress()):
        if not path or not country:
            raise gr.Error("Upload the sheet and pick a country first.")
        todo = kc_video.countries_in(path) if country == KC_ALL else [country]
        if not _claim(request):
            raise gr.Error("Already working on a video — please wait for it to finish.", duration=4)
        done = []
        try:
            for k, c in enumerate(todo):
                safe = "".join(ch if ch.isalnum() else "_" for ch in c).strip("_") or "country"
                out = os.path.join(OUT_DIR, f"know_country_{safe}_{_stamp()}.mp4")
                yield (gr.update(), gr.update(), f"⏳ Rendering **{c}** ({k + 1} of {len(todo)})… about 15–25 minutes.")

                def tick(f, text, k=k):
                    progress((k + f) / len(todo), desc=text)
                kc_video.render(c, out, path, cache_dir=KC_CACHE, workers=2, progress=tick, should_stop=_stop_wanted)
                done.append(out)
                yield (gr.update(value=out, visible=True), gr.update(value=list(done), visible=True),
                       f"✅ {len(done)} of {len(todo)} done — saved in `{OUT_DIR}`")
        except RenderStopped:
            yield (gr.update(), gr.update(value=list(done) or None, visible=bool(done)),
                   "⏹ Stopped" + (f" — {len(done)} finished before that, in `{OUT_DIR}`" if done else "."))
        except Exception as e:
            raise gr.Error(f"{type(e).__name__}: {e}" if not isinstance(e, ValueError) else str(e))
        finally:
            _release(request)

    sheet.change(loaded, sheet, [pick, still, go, info], show_progress="hidden")
    kc_stop.click(stop_job, None, info, queue=False)
    still.click(quick, [sheet, pick], [img, info])
    go.click(render, [sheet, pick], [vid, files, info])


def build_ui():
    kw = {"css": CSS} if "css" in inspect.signature(gr.Blocks.__init__).parameters else {}
    if "head" in inspect.signature(gr.Blocks.__init__).parameters:
        kw["head"] = NW_PICK_JS + QI_FONT_JS + PV_JS
    with gr.Blocks(title="Video Studio", **kw) as demo:
        gr.Markdown("## 🎬 Video Studio <small>— the preview on the right updates live as you edit · "
                    f"💾 your projects and videos are saved in <code>{DATA_DIR}</code></small>",
                    elem_id="app-title")
        with gr.Tab("⏳ Timeline Collision"):
            with gr.Row(equal_height=False):
                with gr.Column(scale=3, min_width=420):
                    tl_proj = project_bar()
                    with gr.Tabs():
                        with gr.Tab("📝 Story"):
                            with gr.Column(elem_classes="pane"):
                                with gr.Row():
                                    mode = gr.Radio([("Calendar years (BC = negative)", "calendar"),
                                                     ("Years ago (deep time)", "ago"),
                                                     ("Number line (any unit)", "scale")],
                                                    value="calendar", label="Mode", scale=3)
                                    unit = gr.Textbox(label="Unit (number line only)", rtl=True, scale=1,
                                                      placeholder="كم²")
                                hook = gr.Textbox(lines=3, max_lines=5, rtl=True,
                                                  label="Hook (first 2.5 s) — the surprising claim")
                                hide_first = gr.Checkbox(value=True,
                                                         label="Hide the first (oldest / smallest) event in the hook, reveal it on zoom-out")
                                with gr.Row():
                                    doubt = gr.Textbox(label="Doubt word", rtl=True)
                                    doubt_sub = gr.Textbox(label="Doubt subtitle", rtl=True)
                                compare_title = gr.Textbox(label="Comparison title", rtl=True)
                                reveal = gr.Textbox(lines=2, max_lines=4, label="Reveal (after the bass hit)", rtl=True)
                                with gr.Row():
                                    maps = gr.Checkbox(value=False, label="🗺️ True-size map scene (values = areas of countries)")
                                    guess = gr.Checkbox(value=False, label="🤔 Guess moment (3 choices + 3 s timer)")
                                guess_q = gr.Textbox(lines=2, max_lines=3, rtl=True, label="Guess question (optional)",
                                                     placeholder="Empty = automatic. {a} = smaller, {b} = bigger")
                                with gr.Row():
                                    intro = gr.Radio([("Hook text", "hook"), ("⚔️ VS battle", "vs"), ("🌍 Globe", "globe")],
                                                     value="hook",
                                                     label="Intro")
                                    map_style = gr.Radio([("Auto", "auto"), ("Overlay", "overlay"),
                                                          ("Tile fill", "tiles"), ("Side by side", "side")],
                                                         value="auto", label="Map scene style")
                                with gr.Row():
                                    polish = gr.Checkbox(value=True, label="✨ Motion polish (camera drift, push-ins)")
                                    finish = gr.Checkbox(value=True, label="🎬 Cinematic finish (glow, grain, "
                                                                           "vignette, light leaks)")
                        with gr.Tab("🗓️ Events"):
                            ev_fields = []
                            with gr.Tabs():
                                for i in range(N_EVENTS):
                                    with gr.Tab(f"Event {i + 1}"):
                                        with gr.Column(elem_classes="pane"):
                                            with gr.Row():
                                                en = gr.Checkbox(value=i < 3, label="Use", scale=1, min_width=70)
                                                co = gr.Dropdown(COUNTRY_CHOICES, value="", filterable=True, scale=3,
                                                                 label="Country (optional: flag, map, name)")
                                            with gr.Row():
                                                nm = gr.Textbox(label="Name (empty = country name)", rtl=True, scale=3)
                                                yr = gr.Number(label="Year / value", scale=2)
                                            with gr.Row():
                                                lb = gr.Textbox(label="Card subtitle (optional)", rtl=True)
                                                cl = gr.Dropdown(COLOR_NAMES, value=["sand", "gold", "blue", "green", "pink"][i],
                                                                 allow_custom_value=True, label="Color (name or #hex)")
                                                ic = gr.Dropdown(ICON_NAMES + ["flag", "map"], value="none",
                                                                 label="Icon (flag / map for countries)")
                                            im = gr.Image(type="filepath", height=170,
                                                          label="Or a picture (optional, replaces the icon)")
                                            ol = gr.File(label="Own map outline (optional GeoJSON, replaces the border)",
                                                         file_types=[".geojson", ".json"], type="filepath", height=90)
                                    ev_fields += [en, nm, yr, lb, cl, ic, im, co, ol]
                        with gr.Tab("📊 Excel batch"):
                            with gr.Column(elem_classes="pane"):
                                tl_xl = tl_batch_tab()
                        tl_st = style_tab()
                        tl_end = ending_tab()
                    tl_fields = (shared_fields(tl_st, tl_end)
                                 + [mode, hook, hide_first, doubt, doubt_sub, compare_title, reveal, unit, maps, guess, guess_q,
                                    intro, map_style, polish, finish]
                                 + ev_fields)
                tl_pv = preview_panel("timeline")
            wire(tl_proj, tl_pv, tl_fields)
            wire_tl_batch(tl_xl, tl_pv, tl_fields)

        with gr.Tab("❓ Clue Quiz"):
            with gr.Row(equal_height=False):
                with gr.Column(scale=3, min_width=420):
                    qz_proj = project_bar()
                    with gr.Tabs():
                        with gr.Tab("📝 Quiz"):
                            with gr.Column(elem_classes="pane"):
                                with gr.Row():
                                    q_title = gr.Textbox(label="Title / question", rtl=True)
                                    q_sub = gr.Textbox(label="Subtitle", rtl=True)
                                q_clues = gr.Textbox(lines=6, max_lines=8, rtl=True,
                                                     label="Clues — one per line, hardest first (max 8)")
                                with gr.Row():
                                    q_secs = gr.Slider(2, 8, value=4, step=0.5, label="Seconds per clue")
                                    q_acc = gr.Dropdown(COLOR_NAMES, value="gold", allow_custom_value=True,
                                                        label="Accent color")
                        with gr.Tab("🏆 Answer"):
                            with gr.Column(elem_classes="pane"):
                                with gr.Row():
                                    q_ai = gr.Textbox(label="Answer intro", rtl=True)
                                    q_ans = gr.Textbox(label="Answer", rtl=True)
                                q_asub = gr.Textbox(label="Answer subtitle", rtl=True)
                                q_img = gr.Image(type="filepath", label="Answer picture (optional)", height=220)
                        qz_st = style_tab()
                        qz_end = ending_tab()
                    qz_fields = shared_fields(qz_st, qz_end) + [q_title, q_sub, q_clues, q_secs, q_ai, q_ans, q_asub,
                                                                 q_img, q_acc]
                qz_pv = preview_panel("quiz")
            wire(qz_proj, qz_pv, qz_fields)

        with gr.Tab("✅ Multiple Choice"):
            with gr.Row(equal_height=False):
                with gr.Column(scale=3, min_width=420):
                    mq_proj = project_bar()
                    with gr.Tabs():
                        with gr.Tab("📝 Questions"):
                            with gr.Column(elem_classes="pane"):
                                with gr.Row():
                                    m_title = gr.Textbox(label="Title", rtl=True)
                                    m_sub = gr.Textbox(label="Subtitle", rtl=True)
                                m_qs = gr.Textbox(lines=12, max_lines=40, rtl=True, label="Questions — see format below",
                                                  info="Question line, then 3 or 4 option lines. Put * after the correct "
                                                       "option. Optional explanation line starting with >, optional "
                                                       "difficulty line: ! easy / ! medium / ! hard (or ! سهل / ! متوسط "
                                                       "/ ! صعب). Leave an EMPTY line between questions (max 10).")
                        with gr.Tab("⏱️ Design & timing"):
                            with gr.Column(elem_classes="pane"):
                                m_layout = gr.Radio(LAYOUT_NAMES, value="Standard", label="Layout",
                                                    info="Standard = cards in the Design style below. Exam paper = a "
                                                         "ruled exam sheet on a desk, a red pen marks the answer and "
                                                         "writes the explanation. Islamic = emerald and gold with a "
                                                         "mihrab-arch card. (Design style, header and number style "
                                                         "apply to Standard; timer type and animations to all.)")
                                m_letters = gr.Checkbox(value=True, label="Show option letters (أ ب ج د / A B C D)",
                                                        info="Off = the options without letters (centred on "
                                                             "Standard cards).")
                                with gr.Row():
                                    m_style = gr.Dropdown(STYLE_NAMES, value="Game Show", label="Design style")
                                    m_timer = gr.Dropdown(TIMER_NAMES, value="Ring", label="Timer type")
                                    m_acc = gr.Dropdown(COLOR_NAMES, value="gold", allow_custom_value=True,
                                                        label="Accent color")
                                with gr.Row():
                                    m_think = gr.Slider(2, 10, value=5, step=0.5, label="Seconds to think (countdown)")
                                    m_rev = gr.Slider(1.5, 5, value=2.8, step=0.1, label="Seconds to show the answer")
                                m_tstyle = gr.Radio(TITLE_STYLES, value="Fancy", label="Opening title",
                                                    info="Fancy = animated badge, 3D title slam, shockwave, sparks and "
                                                         "a light sweep (best with the 'Swoosh + impact' opening "
                                                         "sound). Simple = the classic pop-in. None = no title: the "
                                                         "first question stamps in on the first frame (best hook).")
                                m_hstyle = gr.Radio(HEADER_STYLES, value="Fancy", label="Question header",
                                                    info="Fancy = glass pill with a light sweep and ornaments, plus a "
                                                         "progress bar that fills during each question. Simple = flat "
                                                         "pill with dots.")
                                m_nstyle = gr.Dropdown(NUMBER_STYLES, value="coin", label="Question number style",
                                                       info="How the numbers in the Fancy header look: gold coin, "
                                                            "two circles, progress ring (fills as the quiz goes on), "
                                                            "hexagon gem, scoreboard (3/5 capsule) or plain text.")
                                m_fx = gr.CheckboxGroup(TIMER_FX, value=["pulse", "glow", "ripple", "shake"],
                                                        label="Timer effects while ticking",
                                                        info="Pick any mix — they work with every timer type.")
                                m_qfx = gr.CheckboxGroup(FX_OPTIONS, value=list(FX_KEYS), label="Animations",
                                                         info="Lock-in = options flash before the reveal, a ✔ draws on "
                                                              "the answer and the wrong ones shake with a ✖. Final "
                                                              "question = red ribbon + heartbeat on the last question. "
                                                              "Score-levels ending = Beginner / Expert / Genius cards "
                                                              "and a subscribe tap (uses the Ending question as title; "
                                                              "the ending lasts 5 s). Each comes with its own sound.")
                                m_colors = gr.Radio([("Style's own colours", "style"), ("Theme colours", "theme")],
                                                    value="style", label="Colours",
                                                    info="Theme colours = background and cards follow the Theme in "
                                                         "'🎨 Style & sound', with this style's shapes, borders and glow. "
                                                         "(Classic always uses the Theme.)")
                        with gr.Tab("🎙️ Narration"):
                            with gr.Column(elem_classes="pane"):
                                gr.Markdown(NARRATION_HELP)
                                m_narr = gr.File(file_count="multiple", type="filepath", file_types=["audio"],
                                                 label="Narration clips (select many at once)", height=170)
                                m_narr_gain = gr.Slider(0, 2, value=1.0, step=0.05, label="Narration volume")
                                m_narr_info = gr.Markdown("No narration clips yet.")
                        with gr.Tab("📊 Excel batch"):
                            with gr.Column(elem_classes="pane"):
                                xl = batch_tab()
                        mq_st = style_tab()
                        mq_end = ending_tab(COUNT_NOTE)
                    mq_fields = shared_fields(mq_st, mq_end) + [m_title, m_sub, m_qs, m_think, m_rev, m_acc, m_style,
                                                                 m_timer, m_colors, m_narr, m_narr_gain, m_fx,
                                                                 m_tstyle, m_hstyle, m_qfx, m_nstyle,
                                                                 m_layout, m_letters]
                mq_pv = preview_panel("mcq")
            wire(mq_proj, mq_pv, mq_fields)
            gr.on(triggers=[m_narr.change, m_qs.change], fn=narration_report, inputs=[m_narr, m_qs],
                  outputs=m_narr_info, trigger_mode="always_last", show_progress="hidden")
            wire_batch(xl, mq_pv, mq_fields, m_qs, m_narr, m_title)

            def theme_follows(style, colors):
                """Picking a Theme should visibly change the video: switch the style to Theme colours."""
                if style != "Classic" and colors != "theme":
                    gr.Info(f"Colours switched to “Theme colours” so the {style} style uses your theme "
                            f"(change it back in ⏱️ Design & timing).", duration=6)
                    return "theme"
                return gr.update()
            # .select = only when the user picks a theme (not when an example or project is loaded)
            mq_st["theme"].select(theme_follows, [m_style, m_colors], m_colors, show_progress="hidden")

        with gr.Tab("🖼️ Quiz Images"):
            wire_quiz_images(quiz_images_tab())

        with gr.Tab("🔤 English Words"):
            with gr.Row(equal_height=False):
                with gr.Column(scale=3, min_width=420):
                    vc_proj = project_bar()
                    with gr.Tabs() as vc_tabs:
                        with gr.Tab("📝 Items"):
                            with gr.Column(elem_classes="pane"):
                                with gr.Row():
                                    v_group = gr.Dropdown(GROUP_CHOICES, value="politics", label="Group",
                                                          info="Sets the badge, colour and background of the video")
                                    v_gname = gr.Textbox(label="Badge text (optional)",
                                                         placeholder="Your own group's name, e.g. BUSINESS • أعمال",
                                                         info="Your own group: its name. Other groups: renames the badge")
                                with gr.Row():
                                    v_title = gr.Textbox(label="Title (empty = automatic)",
                                                         placeholder="{count} Political Words")
                                    v_sub = gr.Textbox(label="Subtitle (empty = automatic)", rtl=True)
                                with gr.Row():
                                    v_lesson = gr.Textbox(label="Lesson line (optional)", placeholder="English Lesson #{n}",
                                                          info="{n} = the lesson number")
                                    v_lesson_n = gr.Number(value=1, precision=0, label="Lesson number")
                                v_items = gr.Textbox(lines=16, max_lines=60, label="Items", info=VC_ITEMS_HELP)
                                with gr.Row(equal_height=True):
                                    v_type = gr.Dropdown(TYPE_CHOICES, value="word", label="New item type", scale=2)
                                    v_add = gr.Button("➕ Add item", scale=1, min_width=110)
                                    v_words = gr.Button("🔁 Make all word cards", scale=1, min_width=150)
                        with gr.Tab("⏱️ Design & timing"):
                            with gr.Column(elem_classes="pane"):
                                with gr.Row():
                                    v_acc = gr.Dropdown(["group"] + COLOR_NAMES, value="group", allow_custom_value=True,
                                                        label="Accent colour", info="group = the group's own colour, "
                                                                                    "or a colour name / #hex")
                                    v_bg = gr.Radio([("Group's theme", "group"), ("Theme in 🎨 Style & sound", "theme")],
                                                    value="group", label="Background")
                                with gr.Row():
                                    v_tstyle = gr.Radio(VC_TITLE_STYLES, value="Fancy", label="Opening title",
                                                        info="Fancy = Aa badge, 3D title slam, shockwave and sparks "
                                                             "(best with the 'Swoosh + impact' opening sound). "
                                                             "Simple = clean pop-in. None = no title page: the "
                                                             "video starts with the first item.")
                                    v_hook = gr.Checkbox(value=True, label="Show the first word faintly behind the title")
                                with gr.Row():
                                    v_pace = gr.Radio(PACES, value="normal", label="Pace",
                                                      info="How long each line stays before the next one appears")
                                    v_recap = gr.Checkbox(value=True, label="Recap at the end (What did we learn today?)")
                                with gr.Row():
                                    v_secs = gr.Slider(2, 15, value=5, step=1, label="Guess countdown (seconds)")
                                    v_timer = gr.Dropdown(TIMER_NAMES, value="Bar", label="Guess timer")
                                v_tfx = gr.CheckboxGroup(TIMER_FX, value=["pulse", "glow"], label="Timer effects")
                        with gr.Tab("📃 Word list"):
                            with gr.Column(elem_classes="pane"):
                                gr.Markdown("**Word-list page** (`type: list` items) — up to 6 words on one page, "
                                            "read one after another; the word being read lights up")
                                v_lstyle = gr.Radio(VC_LIST_STYLES, value="Bright", label="Page design",
                                                    info="Bright = the list fills the screen with big cards · "
                                                         "Table = a two-column table · Stepper = a progress line "
                                                         "with a step per word · "
                                                         "Glass = frosted app cards · Pop = bold pop-art cards · "
                                                         "Spotlight = big lyrics-style words · Editorial = magazine "
                                                         "page · Chalkboard = hand-written chalk")
                                with gr.Row():
                                    with gr.Column(visible=True, min_width=200):
                                        v_lpal = gr.Dropdown(PALETTE_CHOICES, value="navy_juice", label="Colours",
                                                             allow_custom_value=True,
                                                             info="Every design: a two- or three-colour set, or the "
                                                                  "design's own colours")
                                    v_lfont = gr.Dropdown(font_choices("Bright"), value=1, label="Font set",
                                                          info="10 English + Arabic font pairs made for this design "
                                                               "(6-10 = fonts of well-known apps; a font picked in "
                                                               "🎨 Style & sound is used instead)")
                                with gr.Row(visible=True, equal_height=True):
                                    v_lex = gr.Dropdown(EX_STYLES, value="flip", label="Sample sentences",
                                                        info="How a word's sample sentence (example: line / Excel "
                                                             "column) is shown after the word is read", scale=3)
                                    v_lkar = gr.Checkbox(value=False, label="🎤 Karaoke",
                                                         info="The sentence's words light up as they are spoken",
                                                         scale=1)
                                v_lhide = gr.Radio(HIDE_STYLES, value="none", label="🙈 Hide the meanings until spoken",
                                                   info="Curiosity keeps people watching: each Arabic meaning stays "
                                                        "hidden until its word is heard (every design)")
                                v_lwait = gr.Dropdown(WAIT_STYLES, value="dots", label="Typewriter: before the letters",
                                                      info="What waits in place of the meaning until it is typed",
                                                      visible=False)
                                with gr.Row(visible=False) as v_lrow_ed:
                                    v_lhl = gr.Dropdown(HIGHLIGHTS, value="cream", label="Editorial: highlight",
                                                        info="With 🎨 Design's own colours: how the row being read is "
                                                             "marked")
                                with gr.Row(visible=False) as v_lrow_ch:
                                    v_cmark = gr.Dropdown(MARKS, value="circle", label="Chalkboard: mark",
                                                          info="Drawn live around the word being read")
                                    with gr.Column(visible=False, min_width=200) as v_lrow_chc:
                                        v_cboard = gr.Dropdown(BOARD_CHOICES, value="green", label="Chalkboard: board",
                                                               info="With 🎨 Design's own colours")
                                        v_ccol = gr.Dropdown(CHALK_COLOR_CHOICES, value="pink",
                                                             label="Chalkboard: chalk colour")
                                wl = wl_import_ui()
                        with gr.Tab("🖼️ Image posts") as posts_tab:
                            with gr.Column(elem_classes="pane"):
                                posts = posts_ui()
                        with gr.Tab("🎬 Words video"):
                            with gr.Column(elem_classes="pane"):
                                wv = words_video_ui()
                        with gr.Tab("📄 Torn pad"):
                            with gr.Column(elem_classes="pane"):
                                tp = torn_pad_ui()
                        with gr.Tab("🃏 Idiom cards"):
                            with gr.Column(elem_classes="pane"):
                                ic = idiom_cards_ui()
                        with gr.Tab("🎙️ Audio"):
                            with gr.Column(elem_classes="pane"):
                                gr.Markdown(VC_AUDIO_HELP)
                                v_audio = gr.File(file_count="multiple", type="filepath", file_types=["audio"],
                                                  label="Audio clips (select many at once)", height=170)
                                v_again = gr.Slider(0, 2, value=1.0, step=0.05, label="Clips volume")
                                v_ainfo = gr.Markdown("No audio clips yet.")
                        with gr.Tab("📊 Excel batch"):
                            with gr.Column(elem_classes="pane"):
                                vxl = vc_batch_tab()
                        vc_st = style_tab(EN_HANDLE)
                        vc_end = ending_tab()
                    vc_fields = shared_fields(vc_st, vc_end) + [v_group, v_gname, v_title, v_sub, v_lesson, v_lesson_n,
                                                                 v_items, v_acc, v_bg, v_tstyle, v_hook, v_pace, v_secs,
                                                                 v_timer, v_tfx, v_recap, v_audio, v_again,
                                                                 v_lstyle, v_lhl, v_cboard, v_cmark, v_ccol, v_lpal,
                                                                 v_lfont, v_lex, v_lkar, v_lhide, v_lwait]
                vc_pv = preview_panel("vocab", posts=True, words_video=True, idiom_cards=True, torn_pad=True)
            wire(vc_proj, vc_pv, vc_fields)
            wire_vc_batch(vxl, vc_pv, vc_fields)
            wire_wl_import(wl, vc_pv, vc_fields, v_items, v_audio)
            wire_posts(posts, vc_pv)
            posts_tab.select(lambda: gr.update(choices=pj_names()), None, posts["pj_name"], show_progress="hidden",
                             queue=False)  # projects saved since the app started
            # 🎬 Words video: its own project + preview; 🎨 Style & sound and 🔚 Ending are shared with English Words
            wire(wv["proj"], vc_pv["wv"], shared_fields(vc_st, vc_end) + wv_fields(wv))
            wire_words_video(wv, vc_pv["wv"], shared_fields(vc_st, vc_end) + wv_fields(wv))
            # 🃏 Idiom cards: the same — its own project + preview, shared 🎨 Style & sound and 🔚 Ending
            wire(ic["proj"], vc_pv["ic"], shared_fields(vc_st, vc_end) + ic_fields(ic))
            wire_idiom_cards(ic, vc_pv["ic"], shared_fields(vc_st, vc_end) + ic_fields(ic))
            # 📄 Torn pad: the same — its own project + preview, shared 🎨 Style & sound and 🔚 Ending
            wire(tp["proj"], vc_pv["tp"], shared_fields(vc_st, vc_end) + tp_fields(tp))
            wire_torn_pad(tp, vc_pv["tp"], shared_fields(vc_st, vc_end) + tp_fields(tp))
            mirror_music(tp, vc_st)

            def right_side(evt: gr.SelectData):
                """🖼️ Image posts open: the post preview fills the right column; 🎬 Words video / 📄 Torn pad /
                🃏 Idiom cards: their own video preview; else the English Words video preview."""
                tab = str(evt.value)
                on, wv_on, ic_on = "Image posts" in tab, "Words video" in tab, "Idiom cards" in tab
                tp_on = "Torn pad" in tab
                # Image posts / Words video / Torn pad / Idiom cards save their own project (their own bar): the English
                # Words bar above the sub-tabs is hidden there, so 💾 always saves what you are looking at
                own = on or wv_on or ic_on or tp_on
                return (gr.update(visible=on), gr.update(visible=wv_on), gr.update(visible=ic_on),
                        gr.update(visible=tp_on), gr.update(visible=not own), gr.update(visible=not own))
            vc_tabs.select(right_side, None, [vc_pv["post_col"], vc_pv["wv_col"], vc_pv["ic_col"], vc_pv["tp_col"],
                                              vc_pv["video_col"], vc_proj["row"]], show_progress="hidden",
                           queue=False)
            gr.on(triggers=[v_audio.change, v_items.change], fn=clips_report, inputs=[v_audio, v_items],
                  outputs=v_ainfo, trigger_mode="always_last", show_progress="hidden")
            v_add.click(add_item, [v_items, v_type], v_items)

            def list_design(style, pal):
                """📃 Word list: Colours, Font set and Sample sentences work in every design; Editorial's highlight
                and Chalkboard's board / chalk colour only matter with the design's own colours (its mark always)."""
                own = pal == "own"
                return (gr.update(visible=style == "Editorial" and own), gr.update(visible=style == "Chalkboard"),
                        gr.update(visible=own), gr.update(choices=font_choices(style or "Bright")))
            v_lhide.change(lambda h: gr.update(visible=h == "typewriter"), v_lhide, v_lwait, show_progress="hidden")
            gr.on(triggers=[v_lstyle.change, v_lpal.change], fn=list_design, inputs=[v_lstyle, v_lpal],
                  outputs=[v_lrow_ed, v_lrow_ch, v_lrow_chc, v_lfont], show_progress="hidden")

            def make_words(text):
                try:
                    new, n = to_word_cards(text)
                except ValueError as e:
                    raise gr.Error(f"Fix the items first: {e}")
                gr.Info(f"{n} guess item{'s' if n != 1 else ''} turned into word cards." if n else
                        "There are no guess items to turn into word cards.", duration=5)
                return new if n else gr.update()
            v_words.click(make_words, v_items, v_items)

            def group_theme(group, bg):
                """Picking a group shows its own theme in 🎨 Style & sound (used while Background = Group's theme)."""
                if bg == "group" and group in GROUPS:
                    return gr.update(value=GROUPS[group]["theme"])
                return gr.update()
            v_group.select(group_theme, [v_group, v_bg], vc_st["theme"], show_progress="hidden")

            def theme_picked(bg):
                if bg != "theme":
                    gr.Info("Background switched to the theme you picked (⏱️ Design & timing → Background).", duration=6)
                    return "theme"
                return gr.update()
            vc_st["theme"].select(theme_picked, v_bg, v_bg, show_progress="hidden")

        with gr.Tab("📖 English Texts"):
            with gr.Row(equal_height=False):
                with gr.Column(scale=3, min_width=420):
                    tx_proj = project_bar()
                    with gr.Tabs():
                        with gr.Tab("✍️ Paragraphs"):
                            with gr.Column(elem_classes="pane"):
                                txp = para_tab()
                        with gr.Tab("📊 Excel sheet"):
                            with gr.Column(elem_classes="pane"):
                                txl = tx_batch_tab()
                        with gr.Tab("📝 Text"):
                            with gr.Column(elem_classes="pane"):
                                with gr.Row():
                                    t_sub = gr.Textbox(label="Small line above the title", placeholder="UNIT 3 · READING")
                                    t_tag = gr.Textbox(label="Arabic tag (top right, optional)", rtl=True,
                                                       placeholder="اقرأ واستمع")
                                with gr.Row():
                                    t_title = gr.Textbox(label="Title", placeholder="Move Your Body, Lift Your Mood",
                                                         scale=4)
                                    t_level = gr.Dropdown(TX_LEVELS, value="", label="Level badge", scale=1,
                                                          info="A1 … C2 (optional)")
                                t_words = gr.Textbox(lines=16, max_lines=60, label="Words", info=TX_WORDS_HELP)
                                t_info = gr.Markdown()
                                t_audio = gr.Audio(type="filepath", label="Recording of the paragraph (mp3 / wav…)")
                                t_gain = gr.Slider(0, 2, value=1.0, step=0.05, label="Recording volume")
                                t_trans = gr.Textbox(lines=3, max_lines=8, rtl=True,
                                                     label="Arabic translation of the whole paragraph (optional)",
                                                     info="Shown on a card after the reading (Excel: a "
                                                          "'paragraph translation' column)")
                        with gr.Tab("⏱️ Design"):
                            with gr.Column(elem_classes="pane"):
                                t_style = gr.Radio(TX_STYLES, value="textbook", label="Design",
                                                   info="Textbook = colour band + highlighter · Night studio = dark, "
                                                        "gold glow, glass cards · Exam passage = line numbers, red pen, "
                                                        "LEARNED stamp · Notebook = handwriting, pen circles, sticky "
                                                        "notes")
                                t_read = gr.Radio([("Clear text — all dark, a marker follows the voice", "clear"),
                                                   ("Read-along — words start grey and darken as spoken", "ink")],
                                                  value="clear", label="Reading style")
                                t_tsize = gr.Radio([("Normal", "normal"), ("Large", "large"), ("Extra large", "xlarge")],
                                                   value="normal", label="Text size",
                                                   info="Bigger text fits fewer words on a page: a long paragraph "
                                                        "simply gets more pages (the layout always stays tidy)")
                                gr.Markdown("Every design: highlighted words are marked, fly into the word bank and "
                                            "their Arabic writes in. All pages of a video use the same text size.")
                                with gr.Row():
                                    t_band = gr.Dropdown(TX_BANDS, value="teal", label="Textbook: page colour",
                                                         info="The title band, Word Bank and ticks")
                                    t_marker = gr.Dropdown(TX_MARKERS, value="yellow",
                                                           label="Textbook: highlighter colour")
                                t_lead = gr.Slider(0.3, 3, value=1.0, step=0.1, label="Reading starts at (seconds)",
                                                   info="Time for the page to appear before the voice starts")
                                gr.Markdown("**🏷️ Your logo** — at the top of every page, in every design "
                                            "(remove the picture for no logo)")
                                with gr.Row():
                                    t_logo = gr.Image(value=TX_LOGO, type="filepath", label="Logo (square PNG)",
                                                      height=170, scale=1)
                                    with gr.Column(scale=2):
                                        t_bname = gr.Textbox(value="LOGOLEPT", label="Name beside the logo",
                                                             info="Empty = the logo alone")
                                        t_lshape = gr.Radio(TX_LOGO_SHAPES, value="circle", label="Logo shape",
                                                            info="Circle = cropped round with a white rim; As it "
                                                                 "is = your picture's own shape")
                                gr.Markdown("**🎬 Opening and ending** — switch each one on or off")
                                with gr.Row():
                                    t_lintro = gr.Checkbox(value=False, label="Logo opening (0.8 s before the page)")
                                    t_endon = gr.Checkbox(value=True, label="Ending card (texts in 🔚 Ending)")
                                    t_lend = gr.Checkbox(value=True, label="Logo on the ending card")
                        tx_st = style_tab(EN_HANDLE)
                        tx_end = ending_tab("The card shows: your logo · the small line as — NEXT READING — · the "
                                            "question, word by word (a line starting with [gold] is in the accent "
                                            "colour) · the call to action as a button that gets tapped · your handle "
                                            "(🎨 Style & sound).", rtl=False)
                    tx_fields = shared_fields(tx_st, tx_end) + [t_title, t_sub, t_tag, t_words, t_audio, t_gain,
                                                                 t_lead, t_band, t_marker, t_style, t_level, t_trans,
                                                                 t_logo, t_bname, t_lshape, t_lintro, t_lend, t_endon,
                                                                 txp["text"], txp["store"], txp["alias"], t_read,
                                                                 t_tsize]
                tx_pv = preview_panel("text")
            wire(tx_proj, tx_pv, tx_fields)
            wire_tx_batch(txl, tx_pv, tx_fields)
            wire_paragraphs(txp, tx_pv, tx_fields)
            gr.on(triggers=[t_words.change, t_audio.change], fn=words_report, inputs=[t_words, t_audio],
                  outputs=t_info, trigger_mode="always_last", show_progress="hidden")

        with gr.Tab("📰 English in News"):
            with gr.Row(equal_height=False):
                with gr.Column(scale=3, min_width=420):
                    nw_proj = project_bar()
                    with gr.Tabs():
                        with gr.Tab("🎬 Video & words"):
                            with gr.Column(elem_classes="pane"):
                                nwu = news_tab()
                        nwd = news_design_tab()
                        nw_st = style_tab(EN_HANDLE)
                        nw_end = ending_tab("The recap card shows the small intro line as its title (e.g. *Words from "
                                            "the news*), every key word with its Arabic, then the call to action and "
                                            "your handle (🎨 Style & sound).", rtl=False)
                    nwu["recap"] = nwd["recap"]   # the length line under the buttons depends on it
                    nw_fields = shared_fields(nw_st, nw_end) + [
                        nwu["video"], nwd["look"], nwd["accent"], nwu["headline"], nwd["tag"], nwd["label"],
                        nwd["bname"], nwd["logo"], nwd["lshape"], nwu["trim0"], nwu["trim1"], nwd["gain"],
                        nwd["ending_on"], nwu["words"], nwu["clips"], nwu["cur"], nwu["speed"], nwd["recap"],
                        nwu["pause"]]
                nw_pv = preview_panel("news")
            wire(nw_proj, nw_pv, nw_fields)
            wire_news(nwu, nw_pv, nw_fields)

        with gr.Tab("🌍 Know a Country"):
            know_country_tab()

        with gr.Tab("📘 Help"):
            gr.Markdown(HELP)

        for tpl, fields in (("timeline", tl_fields), ("quiz", qz_fields), ("mcq", mq_fields), ("vocab", vc_fields),
                            ("text", tx_fields), ("news", nw_fields)):
            preset(fields, project_to_values(copy.deepcopy(TEMPLATES[tpl][2]), tpl))
        # 🃏 Idiom cards: only its own fields (🎨 Style & sound and 🔚 Ending are English Words')
        preset(ic_fields(ic), project_to_values(copy.deepcopy(TEMPLATES["idiomcards"][2]), "idiomcards")[len(SHARED_KEYS):])
        # 📄 Torn pad: the same
        preset(tp_fields(tp), project_to_values(copy.deepcopy(TEMPLATES["tornpad"][2]), "tornpad")[len(SHARED_KEYS):])
        vs = TEMPLATES["vocab"][2]["settings"]  # 🎵 shows 🎨 Style & sound's music (English Words' example at start)
        preset([tp["m_music"], tp["m_gain"]], [vs.get("music") or "Tension", vs.get("music_gain", 1.0)])
    return demo


def preset(fields, values):
    """Put the example project into the fields while the page is built, so the browser gets it with the page.
    (Filling them by demo.load sent ~300 updates after the page opened and froze the browser for about a minute.)
    Same steps as gradio's Component.__init__ for its value; a field it cannot take keeps its own value."""
    from gradio.processing_utils import move_files_to_cache
    for comp, val in zip(fields, values):
        try:
            v = comp.postprocess(val)
            if hasattr(v, "model_dump"):
                v = v.model_dump()
            v = move_files_to_cache(v, comp, postprocess=True, keep_in_cache=True)
        except Exception as e:  # never stop the app over one field
            print(f"Could not preset {type(comp).__name__} {getattr(comp, 'label', '')!r}: {e}")
            continue
        comp.value = v
        if isinstance(v, dict) and isinstance(v.get("path"), str) and hasattr(comp, "keep_in_cache"):
            comp.keep_in_cache.add(v["path"])


def launch_kwargs():
    """Gradio 6 takes css and head in launch(); Gradio 5 takes it in Blocks(). The data folder is outside the app folder,
    so the browser must be allowed to show the videos and pictures in it."""
    kw = {"css": CSS} if "css" in inspect.signature(gr.Blocks.launch).parameters else {}
    if "head" in inspect.signature(gr.Blocks.launch).parameters:
        kw["head"] = NW_PICK_JS + QI_FONT_JS + PV_JS
    kw["allowed_paths"] = [DATA_DIR]
    return kw


def rescue_old_work():
    """Older versions saved inside the app folder: copy / move that work to the data folder once."""
    try:
        done = userdata.rescue(ROOT, DATA_DIR)
    except Exception as e:  # never stop the app over this
        print(f"Could not move older saved work: {e}")
        return
    if done:
        print(f"Moved {len(done)} saved item(s) from the app folder to {DATA_DIR}")


def _patient_url_ok():
    """Gradio's start-up check asks the app's own page once with a 3 s timeout (through the system proxy) and gives up
    on the first timeout — on a busy Windows PC the big page can take longer, and the app then refused to start. The
    same check, never through a proxy, with up to a minute for the page to answer."""
    try:
        import httpx
        from gradio import networking
    except Exception:
        return

    def url_ok(url):
        end = time.time() + 60
        while time.time() < end:
            try:
                r = httpx.head(url, timeout=20, verify=False, trust_env=False)
                if r.status_code in (200, 401, 301, 302, 303, 307, 308):
                    return True
            except Exception:
                pass
            time.sleep(0.5)
        return False
    if hasattr(networking, "url_ok"):
        networking.url_ok = url_ok


if __name__ == "__main__":
    _patient_url_ok()
    rescue_old_work()
    print(f"Your projects and videos are saved in: {DATA_DIR}")
    build_ui().queue().launch(inbrowser=True, **launch_kwargs())
