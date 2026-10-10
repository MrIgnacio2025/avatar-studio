# ANALYZE: give it any resource, get a deep breakdown and a recipe

Triggers:
- The user pastes a link: Instagram (post, reel or carousel), TikTok, X, YouTube (including Shorts), Pinterest, Figma, or any direct image/video URL.
- A file lands in the Inbox.
- The user asks "analyze this", "how was this made", "make one like this", "analízalo".

## 1 · Get the material

| Source | How |
|---|---|
| YouTube, TikTok, X, IG reels, Pinterest videos | `studio.py analyze-media "<url>"` (yt-dlp: video + metadata such as views, likes and comments count, plus platform subtitles when available). Add `--transcribe` for speech without subtitles. |
| IG carousels, image posts, anything behind a login | If `analyze-media` returns `route: chrome`: open the link in the user's Chrome (Claude in Chrome, one tab), screenshot each slide or frame into a folder, read the caption. Then run `studio.py analyze-media "<that folder>"`. **Never** use browser cookies or passwords. |
| Figma (`figma.com/design/...`) | Figma connector: `get_screenshot` plus `get_design_context` on the node. Save the screenshot, then `analyze-media` on it. |
| Local file or folder (Inbox, Drive) | `studio.py analyze-media "<path>"` |

The kit lands in `Library/Analyses/<date-name>/`:
- `_contact-sheet.jpg` (timestamped frames)
- `frames/cut_*.jpg` (one frame per cut)
- `analysis.json`: duration, fps, resolution, cuts, average shot length, first cut, palette HEX, metadata and transcript

For split-screens or subtle edits, re-run with `--scene 0.12`.

**Rights:** you analyse to learn the **method**. Never reuse a creator's face, footage, music or logo in our outputs. Don't store commenters' names.

## 2 · Look and listen

Open the contact sheet and the cut frames (Read tool), and read the transcript. You can't watch video; the frames, timings and transcript are your eyes and ears. Note on-screen text word for word.

## 3 · Write `FORENSICS.md` in the analysis folder (5 sections)

1. **Why it works (psychology):** the hook in the first 1–3 s, the promise, the curiosity gap, the proof, the call to action and its keyword. Include the numbers from the metadata: views, likes, comments, and the comments-per-like ratio.
2. **Shot by shot:** a table with time · shot · camera (size, angle, lens guess, movement) · subject/action · light · on-screen text · audio. Use the real cut times from `analysis.json`.
3. **Look recipe:**
   - palette HEX (from `analysis.json`)
   - light (source, direction, Kelvin guess)
   - lens and depth of field
   - grade and grain
   - styling and wardrobe
   - set
   - texture cues
   - for people: the cast type (age band, look) **without describing a real person's identifiable face**
4. **Recreate it (our prompts):**
   - Write the image and video prompts with our 13-block system ([prompt-system.md](prompt-system.md)): start frame, motion beats matching the real timing, model choice and settings.
   - Mark everything untested.
   - Run `studio.py lint` on each prompt.
5. **Systematize:**
   - Which existing recipe it matches (NEW / UPGRADE / EVIDENCE / SKIP, as in the analysis workflow).
   - What we would sell with it (MONEY LOG style).
   - The cost estimate with `studio.py quote`.

## 4 · Turn it into knowledge

- New method → `studio.py recipe-add --id <JOB-NAME> --title ... --job ... --model ... --prompt-file <template> --source "<url>" --benchmark <best frame>`. The benchmark frame becomes the visual target for QC (`studio.py benchmark`).
- A rule worth keeping ("the CTA word must be on screen") → a line in the HOUSE RULES Doc.
- Tell the user, in 5 lines max:
  1. what it is
  2. why it works
  3. the recipe id
  4. the cost to recreate
  5. "want me to make our version with <avatar>?"

## 5 · Make our version (optional)

Use the CREATE flow with the new recipe. Show a benchmark sheet: reference frame vs ours.
