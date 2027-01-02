# Video Studio

Gradio app (`app.py`) that renders 1080x1920 animated Shorts (YouTube Shorts / TikTok / Reels) with Pillow + NumPy + FFmpeg.

## Layout
- `engine/templates/` — `timeline.py` (Timeline Collision), `quiz.py` (Clue Quiz), `mcq.py` (Multiple Choice), `torn_pad.py`,
  `vocab.py` (English Words); registered in `engine/templates/__init__.py`
- `engine/core.py` — drawing, text (Arabic shaping), themes, easing, encoding
- `engine/audio.py` — synthesized SFX, music beds, voiceover ducking, mixing
- `engine/mcq_styles.py` — MCQ design styles; `engine/timers.py` — countdown timer designs
- `engine/title_fx.py` — MCQ animated opening title (`mcq.title_style`: `Fancy` default / `Simple` = classic pop-in / `None` = no title: `q0` = 0, the first question stamps in at `SLAM` with a thud, no fade-in)
- `engine/header_fx.py` — MCQ "Question i of n" header (`mcq.header_style`: `Fancy` default = glass pill + filling progress bar / `Simple` = flat pill + dots); `mcq.number_style` decorates its numbers (`plain` / `coin` / `circles` / `ring` / `gem` / `score`)
- `engine/quiz_fx.py` — MCQ extra animations, `mcq.fx` list: `lockin`, `confetti`, `wipe`, `final` (last question
  starts `FINAL_LEN` later via `q["pre"]`), `levels` (score-levels ending, ending lasts `LEVELS_END`); plus the
  per-question difficulty badge (`! easy|medium|hard` line in the questions text / `Difficulty` column in Excel)
- `engine/layouts.py` — MCQ screen layouts (`mcq.layout`): `Standard` (cards, drawn in mcq.py), `Exam paper`
  (ruled sheet on a desk, red-pen marking), `Islamic` (emerald/gold, mihrab-arch card); a layout draws background +
  question + timer, mcq.py `_layout_question` adds the shared overlays (difficulty, confetti, final ribbon)
- `engine/fonts.py` — font library: bundled `fonts/library/<Family>/` (OFL, Arabic+Latin and Latin display fonts),
  fonts added in the app (`DATA_DIR/fonts`) and the user's own folder (`DATA_DIR/fonts.json`); scan cached in
  `DATA_DIR/fonts_index.json`. `settings.font_file` = a family name (older projects: a file path; empty = Cairo).
  `core.get_font(size, weight, path)` picks the family file / variable instance per weight; `core._font_for(txt)`
  falls back to Cairo for text the font can't write. App: "🔤 Font" gallery in Style & sound (click a card)
- Excel batches: `batch.sheet_names` / `read_table(path, sheet)` / `pick(items, start, count)` — every batch tab has
  Sheet (tab) + Start at # + How many
- `engine/icons.py` — icons + event card; `engine/strings.py` — Arabic/English wording
- `engine/countries.py` — country names/flags/outlines (`data/`, built by `tools/build_countries.py`), true-size maps
- Timeline modes: `calendar`, `ago`, `scale` (number line with `unit`); options `maps` (true-size map scene) and `guess`
- `engine/quiz_cards.py` — 🖼️ Quiz Images: its own top-level tab (after ✅ Multiple Choice), independent of the
  videos (`app.quiz_images_tab` / `wire_quiz_images`, own fields, not saved in a project): questions from an Excel sheet
  (`batch.load_sheet(..., need_correct=False)`: the MCQ template, Correct column optional; Sheet tab / Start at / How
  many) or typed (`parse_text`: question + 2-4 options, `! level`, `*` and `>` lines ignored, any number) → one picture
  per question = question + options only (no answer, no timer), numbered across all the questions (`make_images` →
  q01.png … + zip in OUT_DIR/quiz_images_*); live preview of question # on the right (slider by `.input`: preview()
  sets its maximum). Settings: size (`SIZES` / `SIZE_CHOICES`: facebook 1080x1350 default, square 1080x1080, story
  1080x1920), design (`LOOKS`: `light` / `dark` = Premium, `islamic` / `gameshow` / `editorial` / `navy` / `band` / `mesh` / `app` / `luxury` + those of quiz_looks; the user had Exam paper removed), language (auto = by the question's letters), font (`set_font`), handle, bottom
  line (`cta`: empty = `CTA` default, a space = none), `HEADER_PARTS` count / level / progress each optional (their
  room goes to the block; more questions than bars fit = one slim progress line). Premium design (`draw_question`):
  paper background with two blurred glows + dot grid, white question card with a number badge, option cards with
  coloured letter tiles `TILES`; one size for the question and ONE for all options, lines balanced (`_balanced`) and
  set on baselines (`_line`); the option size is searched from big to small and the question gets the height left,
  best = max of min(question, 1.25 x option); square + 4 short options = 2 x 2 grid; still too tall = the block layer
  is scaled down. Other designs = a `LOOKS` entry with colours + hooks replacing a drawing step: `bg_fn`
  (background), `card_fn(lay, x, y, w, h, r, lk, light, kind, k)` (kind "q" / "opt", k = option index: Quiz App colours), `tile_fn` (letter), `badge_fn`
  (number), `over_fn` (drawn over the page: Islamic frame); keys `accent` (badge / current progress), `opt_ink`,
  `foot_ink` (handle on a dark page with white cards), `pill` / `pill_ink`, `dark` (no light shadows), `pointy`
  (Game Show bars: tile inset + less text room), `foot_lift` (footer up, clear of a page frame) and `below` (Quiz App
  button depth): both also raise BOT. Difficulty word = the chip's size (`fs`); bottom line 46 / 38 / square 36 px.
  English (left-to-right) questions are set differently from Arabic, which stays pixel-identical: line pitch `LEAD_EN`
  1.22 (Arabic `LEAD_AR` 1.42, also for the options), `_fit_question` takes the fewest lines that keep >= 82 % of the
  biggest size that fits, and the block search penalises an English question smaller than 1.1 x its options.
  `engine/quiz_looks.py` = 7 more designs (`watercolour` / `papercut` / `zellige` / `desert` / `explorer` / `ticket` /
  `notes`; the user chose them from 12, not: Bento, Black & Gold, Soft 3D, Pop, Big Type), all drawn in code; their
  extra LOOKS keys are listed over its `LOOKS`. A look with `pads` (`own` in `_draw_question`) = own spacing, text
  centred and sized by the chosen font's tall letters (`_tall`), line pitch widened until no dots touch (`_clear`),
  text drawn 4x (`_fine`: no hairlines between joined letters), footer measured first (`foot`, `clear`); the 10 older
  designs must stay pixel-identical. `font` = the design's own font while the Font box says so (`QI_OWN`, `own_font`).
  `engine/quiz_full.py` = 8 designs where the text fills the picture (`blocks` / `frontpage` / `highlight` / `chalk` /
  `stone` / `manuscript` / `wash` / `letterpress`; the user chose them, not Midnight): a LOOKS entry with `page` →
  `quiz_full.draw` instead of `_draw_question`. `layout` = question as a block flush to both margins: `_break` (DP line
  breaks for full lines) + `_set_line` (slightly bigger letters, kashidas `_stretch`, then wider spaces cut at
  `_spaces`), line pitch from the real ink (`_apart`: Arabic dots never near the next line), the number inline before
  line 1, answers in 1 or 2 columns filling the rest; sizes searched for the best score, then again with the measured
  height; `long=True` = far too long texts (smaller type, answers on up to 4 lines). A design = `margin` (sides, top,
  bottom), `gap`, `cells` / `gx` (between answers), `pad`, hooks `page` / `paint` / `cell` / `letter` / `badge`;
  `poster` = every line its own size (Letterpress). Check a change with all Arabic fonts: lines flush, nothing touching.
  Several designs (`QI_DESIGNS` CheckboxGroup): `make_images(looks=)` = they take turns, so the pictures are shared
  equally; the preview shows the design picture # gets. Font box: ↑ / ↓ (`QI_FONT_JS` → the ▲ ▼ buttons → `_qi_step`)
  = next font at once, skipping fonts with no Arabic for an Arabic question. Check a change on: 2 / 3 / 4 options, very
  long texts, all 3 sizes, header on / off, number 100+, every Arabic font.
  🔍 Zoom text (optional, `zoom_text` / `draw_question(zoom=)`): a tiny text (5-14 px, 7 = usual) in the picture's font (Font
  box, or the design's own; letters as tall as Cairo's in every font) laid on the
  finished picture, read only by zooming in — nothing else may change (the user's rule). Any direction (`QI_TURNS`), any
  place: a click on the preview (`img.select` → `z_at`, share of width / height), then the calmest spot within 80 px;
  tone from what is behind it. `_qi_zoom` also returns it enlarged for the view under the box.
  `z_expl` tick box = each picture's own explanation (`zoom_for`: item `expl` = the sheet's Explanation column or a
  typed `>` line; none = the typed text). A long text is tried as one line or 2-4 shorter ones; the calmest wins.
  📐 2048 px JPG for Facebook (`sharp` tick box, off by default = the 1080 PNGs unchanged): `draw_question(sharp=True)` =
  the finished picture enlarged (`enlarge`, longest side `SHARP`) and the zoom text drawn again at that size on the same
  place; `make_images` then writes q01.jpg (quality 95). Why: Facebook keeps at most 2048 px on the longest side (4K is
  shrunk to it) and turns every upload into a JPG; a 7 px zoom text at 1080 blurs there, at 2048 it stays clear.
- `engine/batch.py` — MCQ from an Excel/CSV sheet: parse rows + audio, split into N-question videos
- `engine/tl_batch.py` — Timeline from an Excel/CSV sheet: one row = one video (countries + values + texts);
  template `projects/countries_template.xlsx`
- Timeline options `intro` (`hook` / `vs` / `globe`), `map_style` (`auto` / `overlay` / `tiles` / `side`),
  `polish` and `finish` (`engine/finish.py`: camera drift / push-ins; glow, grain, vignette, light leaks)
- `engine/globe.py` — real-Earth globe intro from `data/earth.jpg` (NASA Blue Marble, public domain); in
  `timeline.py` the globe intro lasts `GLOBE_LEN` and the rest of the video is shifted by `self.off` (frames + sounds)
- `engine/render.py` renders frames on several processes (`frame_stream`); templates' `render(t)` must depend only on t
  (the workers get the main process's `fonts.families()` list via `_init_worker(project, families)`: a worker that
  resolved fonts itself could read the index while another rewrites it and fall back to Cairo — the card then
  flickered between two layouts; `fonts._save_index` writes atomically)
- ⏹ Stop (preview panel + Know a Country): `app.stop_job` marks the browser session (`_stop_asked`); the thread
  running its job (`_bind`, set in `_claim` / `run` / `_stream_batch`) sees it via `core.check_stop()` (in `encode`,
  `frame_stream` while waiting, `render_clip`, between batch videos, ElevenLabs voices; know_country `should_stop`)
  and raises `RenderStopped`: FFmpeg + workers closed (`core._abort`), no half-written file; finished batch videos stay
- `engine/render.py` — build / render_still / render_clip / render_video / render_cover (templates with `cover_time`)
- `engine/templates/vocab.py` — English Words: groups (`GROUPS`: badge, colour, theme, `news` headline style) and item
  types `word` / `guess` / `reverse` / `mistake` / `proverb` / `idiom` written as `key: value` blocks (`parse_items`,
  `items_text`); an item may carry its own `group:`. Clips `w1` / `w1e` per item (scenes wait for them). Each scene
  is a list of elements laid out by `_stack` at the biggest of `SCALES` that fits between `TOP` and `BOTTOM` (Shorts
  safe area); IPA uses `fonts/NotoSans-Bold.ttf`. `engine/vocab_batch.py` — Excel rows -> items, split per group
  (template `projects/words_template.xlsx`)
- Vocab item type `list` = one page of 1-6 words (`- English = /ipa/ = Arabic` lines, optional `title:` /
  `subtitle:`), read in turn with clips `w<i>_<k>`; drawn by `engine/word_list.py` (`ListPage`): designs
  `list_style` (app: 📃 Word list sub-tab; default Bright + `navy_juice`) Editorial (`list_highlight`) / Chalkboard (`chalk_board`, `chalk_mark`, `chalk_color`;
  font `fonts/library/PatrickHand`); `engine/list_designs.py` = more designs (classes in `DESIGNS`, built with the
  ListPage for its layout/timing): Bright (own full-screen layout `TOP..BOT`) / Glass / Pop / Spotlight, colours `list_palette` (`PALETTES` 12 +
  `DUOS`: 15 two-tone + 6 three-tone sets (base, accent, 2nd accent); the menu `PALETTE_CHOICES` = "own" (`OWN_LOOK`;
  Editorial / Chalkboard keep their highlight / board pickers) + the sets (single `PALETTES` only for older projects);
  Editorial = light-tone paper + dark ink, Chalkboard = dark-tone board (`tones()`)); `list_fonts` 1-10 = the design's font set (6-10 = fonts of well-known apps: Inter, Roboto, Nunito, Lexend, DM Sans … + Noto Sans / Naskh Arabic, Vazirmatn; `FONT_SETS`: design font -> (font, weight), applied
  in word_list `_t`; 1 = own fonts; a 🎨 Style & sound font wins). `engine/word_import.py` = 📃 Word list's Excel import (English | Arabic | IPA, any number of
  rows -> pages -> videos; optional Sample sentence, Title, Subtitle columns: a title goes on until the next,
  a page takes the one at its first word) + ElevenLabs voice per word (`voice_clips` -> w<page>_<word>.mp3, cache DATA_DIR/tts). Sample sentence: an `example:` line under a
  word (word dict `ex`, clip `w<i>_<k>e`); `_build_list` times word → flip (`LIST_FLIP`) → sentence → flip back and
  passes `examples` to ListPage; Bright draws it in the style `list_ex_style` (`EX_STYLES`: flip / expand / sheet /
  bubble / zoom / drawer = `_draw_<style>`) with its cards; the other designs get `SentenceOverlay` (a panel in
  their look: each sets `sentence_look`, Spotlight `row_ys`; built in ListPage, drawn after the design). Both use
  `SentenceKit` (`sentence` = lit + dim layers + word boxes, lines by `_optimal` = least squared free space, justified,
  the word on a pill via `_ex_tokens` = find_phrase / *stars*; `now` = karaoke; `panel`), `open_amount`, `turn`
  (QUAD perspective), `reveal` (a card shown shorter).
  `list_hide` (`HIDE_STYLES`: none / reveal / typewriter / splitflap) = the meanings hidden until spoken: ListPage
  makes `pg.hider` (`MeaningHider`); each design `add`s its meaning images while built (card colour, text colour, font
  for the split-flap redraw) and, while `hidden(j, u)`, draws `render(j, 'n'|'a', u)` in their place (card designs
  keep a copy without the meaning + its offset: `with_meaning`); `hide_window` / `hide_sounds` time it (vocab adds
  the sound cues); Typewriter placeholder `list_wait` (`WAIT_STYLES`: dots default / shimmer / ghost / caret / dashes,
  `MeaningHider._waiting`). Designs Table / Stepper (`_Toned`: two-tone colours, Bright's font sets, `row_ys`).
  Rows of Bright / Table / Stepper / Glass / Pop: the meaning always on its own line under the word, ONE size per
  page (`_stack_k`: the largest k at which every row fits; `_place(..., two_lines=True)`, `_draw_row`).
  Excel: Type = list, one word per row with its Audio;
  `vocab_batch.merge_lists` joins rows into pages (`list_size` words, a new Page title starts a page)
- `engine/word_posts.py` — 📃 Word list → 🖼️ Image posts: the same Excel sheet (`word_import.read_words`, optional
  English meaning column = word key `def`: Definition / English meaning / التعريف) cut into posts (`pages`, 1-6 words,
  sheet Title / Subtitle as for the videos) and drawn as square 1080x1080 PNGs (`post`, `make_posts` -> PNGs + zip in
  OUT_DIR/word_posts_*). Menu `STYLES` = the 📱 app designs + the highlight designs on one shared page (`_marked_page` + a `mark` per look):
  Highlighter (marker band, `_multiply`, red-pen loop on the title) / Brush strokes (`_brush_stroke`) / Swoosh /
  Washi tape / Soft highlight / Pencil + the page-icon designs Document / Sky cards + Swiss / Chat (`_doc_shape`,
  `_page_tones`); rows of Document / Sky cards / Swiss / Brush by `_row_fit` (side by side, or `_two_lines` =
  English over Arabic when that is `TWO_GAIN` bigger, always with Stacked = both lines centred); `_marked_page` side by side switches to
  the Stacked rows (`_stack_fit`) on the same rule; Chat puts a long answer under its question; colour set `sky_page` (black · sky #7DC6F3 · line grey) is in `MONO_SETS`: the rainbow designs use
  its one colour for every word (`_mono`); `MORE_STYLES` = 13 older card/poster designs, not in the menu. A word with a
  `def` is one block (`_entry`: word + IPA, then the meaning wrapped even, `DEF_SIZE` / `DEF_MIN`). Colours = `DUOS`.
  Fonts: `FONT_SETS` = 10 English + Arabic pairs (`FONT_CHOICES`, 0 = the design's own); `post(..., fonts=k)` sets
  `_FONT` (`use_fonts`) and `_t` swaps every design font for the pair's English / Arabic one (by `is_rtl`);
  `en_font` / `ar_font` = any family of the font library (`font_menus` from `fonts.families`) for one language.
  `post(..., layout="side"|"stack")` (`LAYOUTS`, kept in `_OPT`): Stacked = `_stacked_rows` in `_marked_page`
  (word centred, meaning under it). Torn paper / Clouds = `_poster` (look dict: background with room, English /
  Arabic font, colour, size, glow, bar, handle place) — `_draw_torn` (`_torn_band`), `_draw_clouds`
  (`_cloud_band`: sky frame, red English on a pink glow, heavy black Arabic, red bars, handle under the words).
  `_ar_img(..., max_w)`: a too-wide meaning wraps to 2 centred lines — between two meanings first (one per line),
  else between words, never next to a bar (`_bar_line` = meanings on one line with bars).
  `post(..., hl=key)` (`WORD_HIGHLIGHTS`, `_OPT["hl"]`): the poster designs' mark on the English word (`_word_mark`:
  glow / marker / brush / pill / swoosh / underline / box / circle / none; room above/under via `_pad_above` /
  `_pad_below`; colours from the look dict: accent, marker, pen, wash, pill).
  Sizes: English and Arabic each get ONE page-wide size of their own — stacked `_fit_stack` (biggest that fits the
  width, then both scaled to the height; the Arabic is not cut twice), side by side `_two_sizes` (English <= ~60 %,
  Arabic the rest, kept >= 0.9 of the English); groups evenly spaced (gap inside / between), block centred.
  Several Arabic meanings in one Excel cell split by `|` -> word `alts` (`word_import.read_words`; videos get them
  joined with "، "); `_ar_img` writes them on one line with a bar between them.
  App: its own English Words sub-tab 🖼️ Image posts right after 📃 Word list (`app.posts_ui` / `wire_posts`: own
  sheet + tab + title fields, live preview on every change, Preview / Make all -> gallery + zip). Its preview is in
  the right column: `preview_panel(tpl, posts=True)` adds `post_col` (post_img / post_info) beside `video_col`;
  the English Words sub-tabs' select (`vc_tabs.select` -> `right_side`) shows one or the other.
  Template `projects/word_list_template.xlsx` (`word_import.write_template`): tab Words (videos) + tab Image posts
  (`POSTS_ROWS`: idioms with English meanings and `|` meanings).
  Colours: `post(palette="own")` (default, `palette_choices`) = every design exactly as designed; any `DUOS` set sets
  `_OPT["recolour"]` and `_set_colors(pal)` recolours the designs with fixed colours (highlighter marker + pen,
  brush inks, tape / pencil pens, soft tints, Torn paper band / Arabic / glow, Clouds sky / words / bars / glow).
  `PAGE_SETS` (✨ in the menu, `p_…`) = full-page sets: page + English + Arabic + 3 marks + their deep inks, because the
  `DUOS` only change the marks (the user: "almost the same"). `_set(name)` adds the quiet colours and sits in
  `_OPT["set"]` while a post is drawn: every design reads it (`_page_col`, `_tones`, `_set_colors`, `_page_tones`,
  `_poster_set`, `_marked_page`); marks keep their own colour on a coloured page (`_multiply`). Light / bright pages only;
  every text at 4.5 : 1 or more, the pages clearly apart: check a new set on all the designs, both of these in numbers.
  📱 App designs (`engine/app_posts.py`, first in the menu; registered in `_DRAW` / `STYLES` at the end of word_posts):
  `app_list` / `app_cards` / `app_lesson` / `app_translate` / `app_playlist` / `app_dictionary` / `app_daily` /
  `app_grid` = the words as the well-known learning apps show them (original drawings of common patterns, no logo or
  mascot of anybody). Their own helpers: `Tx` = a line of text on its BASELINE (measured without being drawn), `Row` = a
  word at size k (English on up to 2 lines + IPA + meaning | Arabic), `Fit` = the biggest k at which every row fits: one
  size per page; rows equally high, or as high as their text (`flex`) when that makes the type bigger; `two` = the Arabic
  under the English (Stacked, or 1-3 words when bigger); `place` = where the rows stand. `_full` = a square page with
  5-6 words: smaller head, the room goes to the words. Colours `_look` (`_readable`: every text >= 4.5 : 1 in every set).
  Brush strokes (`brush`) is out of the menu: "useless and very bad"; it must look professional, like a top app.
  The user's taste: clean background, clear bold type, one realistic mark per word, not busy — never propose neon looks.
  Colour match designs (`cm_pastel` / `cm_watercolour` / `cm_crayon` / `cm_tape` / `cm_inkwash`, `_colour_match`) =
  `_poster` on warm grainy paper with a look-dict `mark(fr, cx, cy, w, h, j)` behind each English word (tilted
  pastel pill `_tilted_pill`, `_brush_stroke`, `_crayon`, `_tape`, `_ink_wash`) and `ar_col(w)` = the Arabic in a deep
  shade of its word's colour (`_CM_TINTS` / `_CM_PASTEL` / `_CM_INKS`; a colour set: `pens` lightened / `inks`);
  look-dict `gaps` = (gap_in, gap_out, px, py). Always stacked; they ignore the Word highlight menu. The user loves
  the colour-matched Arabic and the watercolour brush.
- 🖼️ Image posts → 🎬 Videos with my voice (`app.post_videos_ui` / `wire_post_videos`, an inner tab beside 🖼️ Pictures; the
  sheet on top is shared, the look = the Pictures settings; right column `post_tabs` picture / `post_vid`). The user wants
  this page independent: its own ElevenLabs settings, music, volumes — never shared with the other pages.
  `engine/post_voices.py` = the voices: DATA_DIR/posts_voice/store.json + mp3s (settings, the account's voices with
  free sample urls, per word — key = its text — takes / own voice / `SAY` (✏️: other words per part) / approved). `rows` = what the table shows,
  `make` / `make_all` (4 at once, "busy" 429 waits and retries; only missing clips are paid: a clip with the same text +
  voice in any take is reused), `approve` pins the take (later settings never touch it), `add_own` / `match_files` (own
  recordings by word in the name, number, else order — never over an approved word). Clips per part `en` / `def` / `ar`
  ("The voice reads"), one clip `all` for an own recording. Eleven v3 gets no previous_text (refused).
  NEVER send `next_text`: ElevenLabs then starts to say the next text at the end of the clip (0.01-0.08 s after ~1 s of
  silence: the user's "cut sound"; 13 of 21 of his recordings, 0 of 149 without it). 🃏 Idiom cards still send it.
  ▶ in the table = `post_video.heard` (the `load_clip` sound as a WAV in posts_voice/heard/, made once: another name for
  `HEARD` when `load_clip` changes), played by Web Audio with the pause of the videos to the sample (`#pv-gap`, read by
  `PV_JS`; every clip has LEAD + TAIL s of silence around its voice). `_current` = the take in use + the texts it has to
  say (a take picked by hand may say other words: `of` = the sheet text it was made for).
  The table is drawn in the browser (`PV_JS` in `#pv-tab`, from the JSON in the hidden `#pv-data`, `_pv_state`): actions go
  back through `#pv-ops` (quick) / `#pv-make` (ElevenLabs) — both on `.change` (Gradio 6 does not send `.input` for a value
  set by script), each action has an id and is done once (Gradio 5 fires change twice: `_pv_done`); Gradio 6 only changes
  the text inside `#pv-data`, so new data is seen by `data-v`, not by a new element. Test with Gradio 5 and 6.
  `engine/post_video.py` = the videos. Movement (`MOTIONS`): `engine/post_actions.py` = the page stands still and only the
  text being read acts (`pulse` default = a whole number of beats from its first to its last sound / `grow` / `spot` =
  the others fade / `marker` / `colour` follow the voice: `_Path`), `write` = the page is written in with the voice,
  `still`. `cut` takes each text off the page exactly: `word_posts.post(ink={(word, part): colour or None})` draws the
  page without its texts and twice with them in opposite flat colours (their difference = the true transparency), so a
  text put back unchanged gives the picture to the pixel; a new design must draw its texts through `_ink` / `_unsaid`.
  Word by word with ElevenLabs' times (`<clip>.json` beside the mp3: `post_voices._save_times`), else evenly through the
  sounds; your own recording is split into word / meaning / Arabic by its pauses (`_told`, hint = "The voice reads").
  `write`: `word_posts.post(hide={(word, part)}, memo=)` draws the same picture with parts left out (`_hid` / `_unsaid`:
  they keep their room), so the last frame IS the picture in every design; a `_Change` animates only what differs
  between two of them (wipe line by line, Arabic right to left / fade / rise for Chat). A new design must honour `_hid`
  for its marks (+ text not made by `_entry` / `_ar_img`); marks drawn before the word: `_MARK_FIRST` / `_HL_FIRST`.
  `load_clip` = every clip from LEAD s before its first to TAIL s after its last sound, `_extra` (the beginning of a next
  text at the end of older clips) left out, equal loudness, the word times ending with the voice.
  `_schedule` = the clock of a page from these clips (`inner` = the pause word → meaning, default `GAP`): the page is
  fully there `BEFORE` s before its voice and stays its voice + `stay` (1.5) s; then `engine/page_moves.py` (`MOVES`:
  slide / turn / cover / zoom / wipe / fade / mix / cut, `blend(kind, a, b, p)`) — the move never covers a voice.
  Square = the picture; 4:5 / 9:16 = the same design laid out anew on the taller page (`word_posts.post(height=)`: `_high()`,
  `_taller()` = the biggest type, `_widest_type` = longer lines when they leave room for bigger type), so six words fill
  it (the user saw them small in the middle of a 9:16 page). `CLEAR` = the strips of a 9:16 page left empty for the
  reel's buttons and caption (`_pads` carries the picture's own edge on). A new design must use `_high()` for its
  height; the square must stay pixel-identical. Still frames are sent again as the same bytes, pictures
  are drawn in the background while FFmpeg encodes, several videos at once (`make`). Colours written as BT.709 (exactly
  the picture's). `post()` without `hide` / `ink` must stay pixel-identical.
  "Read the audio" (`again` = `REPEATS`: 1 / 2 / 3 x every word, `page` = the page twice): `_turns` = the order in which
  `_schedule` reads; each reading is its own `_read`, so every movement follows it again ("write" writes once).
  📂 Choose folder (`engine/save_to.py`): `choose` = the computer's own folder window (Tk in a small program of its own;
  no Tk = paste the path), `put` copies the videos + covers, never over another file ("name (2)"); `_pv_made` = the videos
  of this browser tab, so a folder picked later gets them too.
  Projects (`app.wire_posts_project`, `PJ`): own name menu + 💾 / 📂 on top of the page (the English Words bar is hidden
  there): projects/imageposts_<name>.json with every field of both tabs + the voices picked (never the key), the sheet and
  music copied into media/imageposts_<name>/. A new setting of this page: add its field to `fields` there. The sheet's tab
  menu is filled by `.upload`, not `.change` (an opened project sets both itself: `.change` put the first tab back).
- English tabs (English Words incl. Words video, Texts, News): handle `@logolept AR EN` (`app.EN_HANDLE`, `style_tab(handle_default)`, their examples)
- `engine/templates/words_video.py` — template `wordsvideo`, English Words sub-tab 🎬 Words video (after 🖼️ Image
  posts; `app.words_video_ui` / `wire_words_video`, own project bar, shares 🎨 Style & sound + 🔚 Ending; its preview
  = `preview_panel(..., words_video=True)` → `pv["wv"]` in `wv_col`, `right_side` shows one of post / wv / video).
  `wordsvideo.words` = lines `English | Arabic | IPA | English meaning | example` (any number). Idioms / expressions:
  `wordsvideo.kind` (`KINDS`: auto = WORD / EXPRESSION by word count, or word / idiom / expression / phrasal / proverb)
  sets the card label, header kicker and the automatic title; `_ex_chunks` retries the highlight with pronouns and
  modals (`_ANY`) as (something) gaps; recap rows put a long item over its Arabic. White pill bubbles
  (soft shadow, accent number chip) float over a clean light background (`_background`: gradient + faint drifting dot
  pattern, cached per design in `_BG_CACHE`; a veil dims it while a card is up); per word (`_timeline` → `seg`):
  picking the next word (`pick`, `PICKS` / `PICK_LEN`, `seg["pick"]` + `seg["pk"]` window): roulette hops, tap
  (`_pointer`: arrow glides on a curve, presses, ripple + click), spotlight (`_spotlight`: dark veil with a soft hole
  cropped from `_spot_img`, glides over `seg["spot"]` words via `_spot_xy`), shake (waiting bubbles tremble harder
  on a drumroll), direct; too few words left → tap; then the bubble flies to the centre, the white card pops (calm spring, ~8 % overshoot) with `wordsvideo.pop_fx` (`POP_FX`):
  confetti (default; `_sparks(strips=True)`: discs + spinning paper strips from outside the card's edge, falling),
  sparkles (`_twinkles`: four-point `stars4` around the card), rays (`_rays`: soft accent sunburst behind the card),
  ring (old shockwave), none; card built lazily `_card` / `_build_card` = element list, LRU of 3; `_card_body` = white card, shadow,
  accent strip on top + `wordsvideo.touches` (`TOUCHES`, default all): corner (bottom-right cut + folded flap), deck
  (two tinted cards `back`, pre-rotated, fan out behind after the pop), tint (accent wash fading down), grain; focus =
  bubbles drawn on their own layer and blurred at 1/4 size while a card is up; brand = `_brand` bar (LOGO +
  handle) at the top, header moved down 24 px; stress = `_stress_split` (IPA syllable after ˈ) tinted + dotted in the IPA pill,
  a `stress` element beats once when the word is said; number = outlined 2-digit number at the right of the top
  row; drift = `_cam` (slow figure-eight; bubbles full depth, dots half depth, card + header still). Bubble style
  `wordsvideo.bubble_style` (`BUBBLES`: pill / tag = luggage tag with punched hole / sticky = tinted note with tape,
  askew). Emoji (the user does not want them: not in the example / help, only drawn if typed): 6th words field / Excel Emoji column (`word_import` key `emoji`) → `emoji_img` (system colour emoji
  font `EMOJI_FONTS`: Segoe UI Emoji on Windows, Noto Color Emoji 109 px) in the bubble chip + a `sticker` springing
  onto the card's top-right corner; `_card_frame`: letters drop in by strips, IPA pill + speaker waves, divider, the Arabic meaning
  word by word RTL (`_ar_words` = one image per word on one baseline) with `wordsvideo.ar_style` (`AR_STYLES` /
  `AR_TIME` lead + step): brush (default, `_brush_mask` = textured paint stroke painted RTL, words pop), stamp (words
  slam in + ink `splat` + stamp thud), ribbon (`_ribbon`, white words), swoosh (`_swoosh` pen stroke under), plain;
  `seg["impacts"]` = pop + slammed words → card shake + camera punch-in (whole-frame zoom in `render`), meaning, example panel: justified lines (`_even_lines` = fewest
  lines, even gaps; size picked so the extra per space stays <= `GAP_MAX` em, and capped there), each chunk in a
  slot = its width + half of what bold adds (`_slot`; the word itself = its pill, drawn bold before it is spoken); every word
  timed to the voice (`seg["extimes"]` from `clip_word_times`: exact ElevenLabs timings stored by
  `word_import.word_voices` → `save_timings` in DATA_DIR/tts/timings/<sha1 of the audio>.json, else spread over the
  voiced part by word length; no clip = a reading pace) and shown in `wordsvideo.ex_reveal` (`EX_REVEALS`: redbold
  default = the word inks in: colour ink → red while the weight steps SemiBold → Bold → Black (`wts` white masks
  tinted per frame, no crossfade ghosting), karaoke = `_sweep` soft-edged ink fill through the word over its spoken
  time, marker = `_ex_marker` gliding / stretching box (slides off a line end, grows at the next), appear; `_token`;
  every change eased with `_smooth`, words overlap gently), the word itself
  pops onto its accent pill when spoken (`_ex_chunks` chunks carry their spoken word range); collapses back to a
  ✓ bubble; recap list (`_layout_recap`: ONE English + ONE Arabic size for all rows, side by side or stacked; 2 columns from 11 words) then `_ending` (the 🔚 Ending in the design's
  colours). Clips `w<k>` / `w<k>e` (vocab `clip_key`) are waited for; `word_import.word_voices` makes them with
  ElevenLabs: `wordsvideo.voice_on` (🎙️ box, ticked by default, next to the clips) → 🎬 Render video / ▶️ Quick
  motion call `app._wv_voices` first (makes only the missing w<k> / w<k>e clips, cached; your own clips stay; no key →
  clear error); also 📥 from a sheet with the box ticked and the 🎙️ Make the voices button (`make_voices`, to hear
  them before rendering); `voices_status` = the line saying which words / sentences have a voice and what Render does.
  Excel batch (`wire_words_video`): Start at / How many (0 = all) / Words per video → `groups` (in order, the last
  gets what is left); `check` = "18 words make 3 videos of 6" + the video menu; 📥 puts one video in the editor;
  🎬 Render all = `_stream_batch` (one project per group: its words, its own voices via `_wv_voices`, Title `{n}` /
  `{total}`; titles by `app._batch_titles`: an empty Title / Subtitle box — or one holding a sheet title, as 📥 leaves it —
  = each video's own sheet Title / Subtitle, typed text = every video) → files + zip in OUT_DIR/words_videos_*. Looks `DESIGNS` (paper default / sky / mint / blush / slate = a little dark; the user does not want
  glass, aurora or dark looks); fonts Poppins (a 🎨 Style & sound font replaces it) + `wordsvideo.arabic_font` (any
  library family, default `AR_DEFAULT` = Noto Sans Arabic, `_arabic_font`)
- `engine/templates/torn_pad.py` — template `tornpad`, English Words sub-tab 📄 Torn pad (right after 🎬 Words video;
  `app.torn_pad_ui` / `wire_torn_pad`, own project bar, shares 🎨 Style & sound + 🔚 Ending; preview =
  `preview_panel(..., torn_pad=True)` → `pv["tp"]` in `tp_col`; fields preset at build time). A tear-off pad: one torn
  sheet per word (`_sheet` = torn top + bottom edges with paper fibres, `LOOKS` / `sheet_color`, "cycle" = one colour per
  sheet) on a light paper background; per sheet (`_Sheet`, local time): letters rise in (Playfair; a 🎨 font replaces
  it) while Voice 1 says the word, a red pen loop draws itself (`_pen_loop`) while Voice 2 says it, Arabic meanings
  wipe in RTL (`ar_line`: red bars between meanings, biggest size on one line), the sentence appears word by word on
  the first reading's word times (`words_video.clip_word_times`; the word = `find_phrase` or *stars*, yellow
  `_marker_band` swipe when said), Arabic sentence wipes in, later readings get a gliding white pill (`_reader`),
  then the sheet is ripped off (`TEAR`, rip sound) over the next one; 🔚 Ending = `_EndSheet`. No IPA, no divider
  (the user's choice). Layout (the user wants it exact): every element placed by its INK (`_ink` / `_tight`), centred
  left-right, the whole block centred on the green paper's measured middle (`_sheet_mid` = mean of the two torn edges;
  check: the content layer's alpha bbox centre = mid ± 0.5 px); gaps `_Sheet.GAPS` ink to ink. The sentence and its
  Arabic share ONE width B (`_sentence_layout`: widths searched, `_breaks` = DP least squared space stretch, lone last
  word / short stub penalised, `_widow`); every line but the last justified to B by its ink edges (English by its
  spaces; Arabic = `text._ar_justified` with kashidas, re-justified once so its ink is exactly B), the last centred;
  Arabic on a fixed baseline (`text._ar_line`, now with an optional `weight`; meanings + red bars on one baseline);
  ONE size per element for the whole video (`TornPad._common_sizes`; the user saw sizes jump between slides): word =
  the largest every word fits, meaning = the smallest one-line fit (`ar_fit`), sentence scale (`combos`, Arabic
  sentence = 50/48 of the English) = least `flaw` summed over sheets + 6 x (1 - scale) x sheets, among the scales where
  every sheet fits (`_Sheet.layout` → (height, flaw), then `finish` + `_time`). `flaw` = lone last word (3 each),
  short last-line stub (< 45 % of B: English 1.5, Arabic 0.8), spaces past ~2.15x. A translation that would end in a
  stub at the English width B: one centred line if it fits TEXT_W, else balanced lines justified to its own width
  `Ba`.
  Pen oval sized to clear the word's corners. Brand under the pad `tornpad.brand_mark` (`BRANDS`: handle only =
  default, since Facebook / Reels already show the page logo / logo + handle / none). `tornpad.words` = `English | Arabic meaning(s, " / ") | English sentence | Arabic sentence`
  (`parse_words`: Arabic before the sentence = meanings, after = translation). Two voices: `voice1` / `voice2` (empty
  = the saved 🔑 voice), `word_by` / `sent_by` (`READERS`: "12" / "21" / "1" / "2"); clips `w<k>` / `w<k>e` (Voice 1)
  and `w<k>_v2` / `w<k>e_v2` (Voice 2) = `tpad.clip_key` / `clip_name`; `word_import.pad_jobs` / `pad_voices` /
  `pad_take` (`_job_take` = the take logic shared with Idiom cards' `phrase_take`; `_pad_timings` saves a sentence
  take's word timings); `app._tp_voices` makes the missing clips before Render / Quick motion. Excel `read_sheet`
  (English | Arabic (| = several) | Sentence | Arabic sentence | Title | Subtitle), template
  `projects/torn_pad_template.xlsx`, Render all = `_stream_batch` → OUT_DIR/torn_pad_* (4 words per video by default:
  ~14 s a word with both voices reading the sentence). 🎵 Background music in the tab (`m_music` / `m_gain` / `m_file`)
  = a mirror of 🎨 Style & sound's music fields (`app.mirror_music`: `.input` one way, `.change` back — never
  bounces; 🎨 sits in the sub-tab "…" overflow, the user could not find it). The English Words project bar
  (`vc_proj["row"]`, `project_bar()` returns its row) is hidden on Words video / Torn pad / Idiom cards (their own bar
  saves their project); 💾 Save also shows a `gr.Info` notice (the info line can be rewritten by the live preview)
- `engine/templates/idiom_cards.py` — template `idiomcards`, English Words sub-tab 🃏 Idiom cards (after 📄 Torn pad;
  `app.idiom_cards_ui` / `wire_idiom_cards`, own project bar, shares 🎨 Style & sound + 🔚 Ending; its preview =
  `preview_panel(..., idiom_cards=True)` → `pv["ic"]` in `ic_col`, `right_side` shows one of post / wv / ic / video;
  its own fields are `preset` at build time). Felt board (`LOOKS`, `_felt` cached per look, camera drift) with a white
  band (`BH` = one height for every scene, centre `CY`); `idiomcards.items` = lines `English | …` where the parts after
  the English are told apart by language (`sort_parts`): Latin = English meaning `df` (dark slate, wiped in L→R,
  `_df_block`), one Arabic = the red meaning, two Arabic = [name] + meaning (`parse_items` / `items_text`). Scenes (`_timeline`): optional hook (title
  words slam in one by one, highlighter, Arabic subtitle wiped RTL) → cards (English visible on arrival, highlighter
  swipe `hl`, [name] pops, meaning wiped RTL, timer bar) → ending; between scenes a move (`moves`,
  `idiomcards.transition`: whip = push + motion blur / slice = 5 strips / flip = 3D `_persp` / zoom / wipe; mix cycles
  `MIX`). `_content(i, t)` caches the pre / final layer of a scene. `touches` (counter pill on the band's top edge,
  progress, shine, punch, drift, shadow). Voice clips `w<k>` (the card's English) + `w<k>e` (its English meaning,
  shown once the English is said; `app._ic_voices` via `word_import.phrase_voices`: each phrase read as a sentence
  (`_sentence` adds the full stop) inside an ElevenLabs context (`previous_text` / `next_text`, not spoken or charged;
  `elevenlabs.speak` keys the cache on it only when given) — a phrase read alone sounded flat and robotic; the card
  effects play at 30 % while a clip speaks). 🎧 panel in the tab (`v_pick` / `v_play` / `v_new` / `v_back`): the Clip
  menu lists every `phrase_jobs` clip (✅ in the list / ⏳ not made), picking one plays it (`phrase_take(..., "listen")`
  never calls ElevenLabs), 🔄 New take = `phrase_take("new")` (old take kept as <key>.prev.mp3/json in DATA_DIR/tts),
  ↩️ Previous take = `"back"` (swap, no credits); both copy the take to a fresh file and put it in the clip list).
  Voice per project: `idiomcards.voice_id` (`v_voice`, empty = the saved 🔑 voice; `word_import._voice_settings`
  overrides it in `phrase_voices` / `phrase_take`; the cache key includes the voice), 🔄 Load my voices
  (`el.list_voices`), ▶ Hear this voice = the first idiom (`phrase_take("make")`, cached, reused by Make the voices);
  `voice_changed` keeps your own recordings (`is_made_clip` = md5 match with a DATA_DIR/tts take) and fills the list
  with the new voice's already-made takes (copied as w<k>.mp3); Excel
  `read_sheet` (English | Arabic name | English meaning | Arabic meaning | Title | Subtitle; cells sorted by language),
  template `projects/idioms_template.xlsx` (`write_template`), Render all = `_stream_batch` → OUT_DIR/idiom_cards_*
  (titles per video by `app._batch_titles`, as Words video)
- `engine/templates/text.py` — 📖 English Texts (Textbook page): one paragraph read aloud from the user's recording
  (ElevenLabs word timings); words ink in as spoken (`vs`/`ve` per word), highlighted words get a marker swipe, fly
  into the Word Bank, Arabic writes in right-to-left. `text.words` = lines `word | start | end | highlighted | arabic`
  (same as Excel columns B-F); neighbouring rows with the same multi-word highlight = one phrase. Long text → pages
  (sentence breaks, per-page size, recording cut and delayed for the page turn: `shifts` / `cuts`) + recap page.
  `_pack` returns (pages, roughness): pages end at sentence ends; a sentence longer than a page breaks at a clause end
  (`_clauses`: , ; : dash, +1) and only then between words (+4); `_paginate` picks (roughness, pages) lowest, then size.
  Designs `text.style`: `textbook` (TextVideo = the shared engine) / `studio` / `exam` / `notebook` (subclasses only
  override look hooks: `_style`, `_background`, `_header`, `_band_layer`, `_make_mark`/`_draw_mark`, `_bank_rows`/
  `_draw_slot`, `_fly_back`, `_draw_final`); `make_video(project)` picks the class. Lines: `_break` = DP over word
  pieces (pyphen hyphenation, optional) for even justified lines, `_justify` adds a little letter-spacing;
  `_common_size` picks ONE size for all pages (fits all, traded against the widest word gap).
  `text.read_style`: `clear` (default: all text dark from the start, `_draw_reader` = a soft marker gliding behind
  the spoken word, no dimming) / `ink` (classic: words start faded and ink in as spoken). `text.text_size`
  normal / large / xlarge raises MIN_SIZE (+8 / +16): bigger text, more pages. A highlighted word takes off when it
  is spoken (`fly0` = start of its last word + 0.06 s). Optional `level` badge and `translation` card after the reading
  (Arabic justified with kashida: `_ar_justified`). Ending = its own card (`_layout_end` once, `_draw_end` per frame;
  per-design look `_end_look`): page blurs back, card springs up, logo on its top edge, — LABEL —, the question word by
  word (`[tag]` line = accent colour), CTA pill button tapped at `end_press` (+ click sound), handle. A page = `base` (still parts) + `faded` / `ink` paragraph layers;
  per frame: focus band + dim of the other lines (`_focus`/`_dim`), the spoken word breathes (`_breathe`), flight
  trail, landing spring (`_spring`) + per-design `_burst`, camera push-in (`_camera`), waveform progress
  (`_build_wave`, real loudness or from the timings), page curl (`_turn`, numpy cylinder warp). Textbook only:
  `DROPCAP`, `SUP` (footnote numbers = bank numbers), textured multiply highlighter, page edges + `TAB`.
  Brand: `text.logo` (default `projects/brand/logolept_logo.png`), `brand_name`, `logo_shape` circle/plain →
  `_apply_brand` turns the small line into the brand row (`_Brand`: logo + name + small line + badge) on every page of
  every design and moves the page down; `logo_intro` = `_sting` (STING s, the whole timeline starts later via `lead`),
  `logo_end` = logo over the ending card. Page colour `brand` = Logolept red. Fonts: each design has `TITLE` /
  `BODY` / `ar_font`; the font picked in 🎨 Style & sound (`settings.font_file`) replaces them (`_apply_font`; Arabic
  only if the font has Arabic letters). The text starts under the waveform (`page_off` small; spare room at the bottom).
  ✍️ Paragraphs sub-tab (`app.para_tab` / `wire_paragraphs`, logic in `engine/paragraphs.py`): pasted paragraphs
  (`parse`), click-to-highlight on a gr.HighlightedText (`toggle`, select events with queue=False), choices in the
  project's `text.para_store` JSON (marks as phrase + occurrence, meanings, translations, keyed by title / first
  words), `suggest` (rarity from `data/english_freq.txt`, CC BY-SA from wordfreq), aliases (`spoken`), meanings Excel
  round trip (`import_xlsx` also adds paragraphs missing from the box and highlights the sheet's words via
  `find_phrase`: inflections `_bases`/`_IRREG`, `(something)` = gap; a dictionary form is kept in `heads` = Word Bank
  label, the flight shows the words as written), `meter` (uses `make_video(..., layout_only=True)`), `project_for` -> normal text project.
  `engine/elevenlabs.py`: settings in DATA_DIR/elevenlabs.json (key never in projects), `/with-timestamps` TTS (urllib),
  cache DATA_DIR/tts/<hash>.mp3+.json, `word_times` maps character times to screen words.
  Model menu = `model_choices` (the account's TTS models from `list_models` = GET /v1/models, saved by 🔄 Load my
  voices + models in DATA_DIR/elevenlabs_models.json; else the fixed `MODELS`, incl. `eleven_v3`); Eleven v3 takes
  stability 0 / 0.5 / 1 only (`_stability` rounds it). Takes: `regenerate` keeps
  the replaced take as <hash>.prev.*, `swap_takes` switches back (no credits); the tab's 🔊 player shows the
  selected paragraph's current take (never calls ElevenLabs on its own).
  Font `fonts/library/Literata`. `engine/text_batch.py` — workbook: every tab = one video (title / subtitle columns,
  recording named like the tab); template `projects/texts_template.xlsx`
- `engine/templates/news.py` — 📰 English in News: the user's clip (`news.video`, decoded on demand by `_Decoder` =
  one FFmpeg pipe per process; `chunk` = longer frame runs per render worker) with word-timed subtitles, key-word cards
  (word + Arabic) and a recap card. `news.words` = the English Texts word lines (`word | start | end | key | arabic`,
  times in the source video; `trim_start` / `trim_end` cut it). Looks `news.look` = parameter sets in `LOOKS` over
  `_BASE` (`pop` default, `breaking`, `studio`, `tv`, `paper`, `notify`, `podcast`, `post`): background / header / caption mode (`page` = 1-2 lines,
  `pop` = 1-3 huge words, too-wide lines shrink: `fit`) / card variant (`_card_pop` / `_card_bar` / `_card_sticker` /
  `_card_clip` / `_card_notify` / `_card_podpill` / `_card_reply`) / ticker. Landscape = framed panel under the
  headline; vertical = full screen. A look may set its own `accent` (podcast lime, post blue; `on_accent` = text on
  it), `dark` (the recap veil), `pill_col`/`pill_text`, `head_bar`/`head_align`. notify: backgrounds `glass`, banner at
  the top (`NOTIFY_ROOM` moves the header down; frosted glass per frame = `_glass`); podcast: `wave` (`_layout_wave`
  = speech envelope from the word timings, `_draw_wave`); post: `header="post"` (`_layout_post_head` /
  `_layout_post_card` / `_draw_post`: card around the clip, `post_box` in `_place`, heart pops at each card).
  Layout `_place()` measures the cards (`card_box`, solid part) and the subtitle letters (`cap_band`) and only shrinks a
  landscape panel when the card would cross the safe line. Cards queue (never overlap), give way after `CARD_MIN`;
  no key word is left out (`_card_queue`, shared by `timing` and `_layout_cards`): when the last card would have less
  than `CARD_TAIL` s before the clip ends, `timing` adds a `hold` segment (the clip's last frame held, no sound;
  `_Decoder.frame` reads a fresh last frame from 1 s earlier).
  Time: `timing(n, sdur)` -> words / key words in CLIP time + `segs` (lead / play / replay = seamless, straight after the word / pause / hold; `o0..o1` video
  time shows clip `c0..c1`); `news.speed` (0.5-1.5, audio via FFmpeg Rubber Band `STRETCH` = same pitch + tone, `atempo` when the build lacks
  it: `_clip_sound`, `_NO_RUBBERBAND`), `news.pause` (per clip like speed: `PAUSES` off / short / long = a silent
  `pause` segment, frame held, after each sentence / clause, cut in the gap after the word; a repeated word replays
  first; replays end in the gap before the next word) and a 6th
  words column `repeat` (extra replays of a key word, `REP_MAX`) build them; render maps t -> clip time with `_c(t)`
  (captions / video frame), cards + header + ending stay in video time (`g["t0"]` = `_out(c0)`, a repeated word's card
  lasts to `rep_end`); `length_report` = the editor's length line. Text template's `parse_words` keeps `rep` too.
  Recap (`_layout_ending`): ONE English and ONE Arabic size for all rows (measured on the widest, columns split by
  need, floor `REC_MIN`; only an outlier shrinks alone); English cut to its font band (`_tight_text`), Arabic on a
  fixed baseline (`_ar_row` = text.`_ar_line`, placed with `_ar_ref`) so rows line up; 2 columns from 9 words.
  `news.recap_style` (`RECAP_CHOICES`): `flashcards` (default; `_layout_flash` / `_draw_flash` / `_flash_ring` /
  `_flash_sounds`: cards dealt from a deck, `_spring_in` + `_warp` 3D flip-in, landing squash, shine, k/n ring -> ✓
  + sparks, camera push-in; colours = one of `PALETTES` picked from a hash of file name + headline + key words, text /
  Arabic made readable with `_readable` (WCAG contrast >= 4.5); length `recap_len`) or `table` (`_layout_ending`).
  NB `_spring` (imported from text) = landing wobble 1->0 used by the subtitles; `_spring_in` = 0->1 with overshoot.
  Key-words Excel: `news_words.export_xlsx(clips)` / `import_xlsx(path, clips)` (Clip · # · Key word · Arabic · Repeat
  · Sentence; matched by clip file name + key word, then #).
  App: several clips per project — `news.clips` (JSON list of video / headline / trim / words / speed) + `news.clip_index`
  (the clip in the editor, mirrored in the editor fields; `wire_news.commit` only writes onto the same file);
  🎬 Render all clips = `_stream_batch` over `news_project(base, clip)`.
  `engine/news_words.py` = the tab's transcript editor (meanings table, suggest); the transcript = `view_html` in a
  gr.HTML, marked in the browser by `app.NW_PICK_JS` (click = key word, drag = phrase, click a key word = remove; drawn
  at once, sent ~0.45 s after the clicks pause — or at the next press elsewhere — through the hidden `#nw-ops` box as
  `<word count>|<ranges>|<n>` → `apply_ranges`, which keeps the Arabic / repeat of a key word that grows or shrinks);
  `engine/translate.py` = automatic Arabic meanings by Claude (Messages API via urllib, forced tool call = clean JSON;
  key/model/auto in `DATA_DIR/anthropic.json`, answers cached per model+word+sentence in `meanings_cache.json`, exact
  cost from the response `usage` x `PRICES` with a running total in `anthropic_usage.json`; `alternatives()` = 3 other
  meanings for one word, told the rejected one + a hint). Tab: a `gr.Timer` asks once the words stop changing for
  `AUTO_PAUSE` s (one request per batch, not per click; `auto_merge` only fills still-empty meanings), 🪄 all clips,
  Render all fills first, table row select -> 🔄 options radio. `news_words.missing / ask_missing / apply_meanings`.
  `elevenlabs.transcribe` = speech-to-text (multipart urllib, `scribe_v1`), cached in `DATA_DIR/stt/<file hash>.json`
- `engine/know_country/` — 🌍 Know a Country tab (not a template class: its own renderer). `video.py` = one Excel
  row -> one MP4 (scenes = list of (name, dur, cam_fn, draw_fn, sound cues); `render()` draws scenes on a spawn
  Pool, the main process only reads the row), `globe.py` = orthographic globe + vector borders (world raster cached
  in `DATA_DIR/cache`), `sound.py` = numpy-only SFX/music, `util.py` = text/chips/pins, `topo.py` = TopoJSON reader,
  `template.py` builds `projects/know_country_template.xlsx`; `data/` = countries.json, countries-50m.json, PNG flags/icons
- `projects/example_*.json` — example projects (same format the app saves); `projects/*_template.xlsx` — Excel templates
- `engine/userdata.py` — the user's work lives OUTSIDE the app folder (the user updates by replacing the folder with a
  new zip): `DATA_DIR` = Documents/Video Studio (or env `VS_DATA`) holds `projects/` (+ `media/`) and `outputs/`;
  `APP_PROJ_DIR` (app `projects/`) only holds shipped files. `rescue()` moves work older versions saved inside the app
  folder; `relink()` finds a project's media by name; `launch(allowed_paths=[DATA_DIR])` lets the browser show it

## Rules
- Arabic text must stay right-to-left and correctly joined (the no-RAQM reshaper keeps the vowel marks: `delete_harakat: False`) (RAQM when available, else arabic-reshaper + python-bidi fallback in `core._prep`).
  Without RAQM a font with no joined presentation forms (Aref Ruqaa, Baloo, Marhey, Readex Pro, Reem Kufi) would show
  separate letters: `core._basic_font` draws its Arabic with the nearest font that has them (`_BASIC_SUBS`). Test the
  fallback with env `VS_FORCE_BASIC=1`.
- Windows RAQM: Pillow's wheels ship libraqm but it only works when a FriBiDi DLL loads. `bin/fribidi-0.dll` (GNU
  FriBiDi 1.0.16, LGPL — `bin/FRIBIDI-COPYING.txt`, `bin/README.txt`; rebuild with `tools/build_fribidi.sh`, Zig from
  PyPI) is loaded by `engine/__init__.py` (imported first in app.py, before gradio / Pillow's fonts; `run_windows.bat`
  also puts `bin` on PATH). Without RAQM the user's PC showed vowel marks one letter off / with gaps.
  `core._spell_symbols` (in `_prep`): ﷺ ﷻ ﷽ ﷲ … (`_SYMBOLS`) written out in words when the font has no glyph (an
  empty box with RAQM, loose letters without). No-RAQM reshaper: word ligatures (ALLAH, SALLA…) off, so الله is drawn
  letter by letter (a font without the ﷲ glyph lost its alef).
- Start-up on the user's PC: app.py adds localhost / 127.0.0.1 to `NO_PROXY` before importing gradio and
  `_patient_url_ok()` replaces gradio's `networking.url_ok` (3 s HEAD through the system proxy, gives up on the first
  timeout) with a proxy-free check that waits up to 60 s — without it the app stopped with "When localhost is not
  accessible, a shareable link must be created" (a proxy / VPN, or the ~6 MB page answering slowly on Windows).
- Start-up speed: never fill fields with `demo.load` — `build_ui` gives them the example project at build time
  (`app.preset`); the old 6 load events froze the browser ~1 min. `run_windows.bat` runs pip only when
  `requirements.txt` differs from `.venv/installed-requirements.txt`.
- Keep changes minimal and consistent with the existing structure.
- The user runs it on Windows via `run_windows.bat` (venv + `requirements.txt`); avoid heavy new dependencies.
- A new template needs: `NAME`, `EXAMPLE`, a class with `base_duration`, `dur`, `fps`, `silences`, `render(t)` and `sound(mixer)`, plus a tab in `app.py`.

## Testing a change
```
python render_cli.py projects/example_mcq.json --still 6      # one frame -> outputs/
python render_cli.py projects/example_timeline.json           # full MP4
```
Look at rendered frames to check layout, especially Arabic text.
