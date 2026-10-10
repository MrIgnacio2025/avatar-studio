# Montage recipes (zero credits: built locally with studio.py)

Sources: Character Builder Step 6 (the funnel used by all 7 carousel swipes), Before/After v1 (002), Viral Shot Library R09–R11, Story Loop CTA rules (012) and the MONEY LOG rules.

Every montage lands in `<avatar>/04_montage/<name>/`. After building one, log it with `studio.py import --stage montage --engine manual --recipe MON-… --files …` so it shows in the registry.

## Funnel rules (apply to anything that will be posted)

- **ONE keyword**, identical on the slide or video, in the caption and in the DM. It must survive autocorrect: avoid real words that phones "fix" (ANGLES→Angels, LUXRY→luxury, OMNI→Ovni, PROMPT→Pronto). Short invented or uncommon words work best. Ask the DM tool to match variants.
- **The word on screen wins.** In 012, 608 of 662 commenters typed the on-screen word, not the caption's. Say it **and** show it.
- Show the **result and the recipe** (prompt card, storyboard) when the goal is comments.
- Lead with the real person or the disbelief hook. Disclose AI ("AI visualization") and label paid partnerships.
- The caption follows this order: hook line · proof/pain line · CTA with the keyword · 20–50 search keywords · 3–5 hashtags.
- Next step after the freebie: WhatsApp, email or a call. Comment volume is not revenue.

## MON-CAROUSEL-8 (4:5, 1080×1350)

| Slide | Content | `style` |
|---|---|---|
| 1 | Hero + disbelief hook ("She is AI." / "Your brain said human. It is AI.") + small tag "AI VISUALIZATION" | `hook` |
| 2–7 | Detail frames: a bold label + 2 short lines each (THE SKIN · THE EYES · THE HANDS · THE LIGHT …) | `label` |
| 8 | CTA: `Comment "KEYWORD"` + what they get | `cta` |

Spec (`carousel.json`) → `studio.py carousel --spec carousel.json`:

```json
{"out_dir": "<avatar>/04_montage/carousel-<name>", "keyword": "GLOW", "accent": "#C8FF2E", "size": [1080, 1350],
 "slides": [
   {"image": "<hero>", "title": "She is AI.", "lines": ["Every pore is a prompt."], "style": "hook", "tag": "AI VISUALIZATION"},
   {"image": "<macro-eye>", "title": "THE EYES", "lines": ["One soft window catchlight.", "Lashes, not a lash strip."], "style": "label"},
   {"image": "<last>", "lines": ["The full prompt, free."], "style": "cta"}]}
```

Variants:
- **MON-CAROUSEL-13**: macro study order (cover + 11 studies + CTA).
- **"We didn't hire a model"** (005): `We didn't hire X. We didn't book Y. We didn't touch Z. We [did one thing] and this came out.`

## MON-BEFORE-AFTER (002)

8 slides at 3:4. BEFORE on the top half, AFTER on the bottom, small labels. **Owned photos only.** Nothing may be invented: the background, objects and people stay identical.

Build each pair with Pillow: two `card` renders stacked, or ask Claude to compose them in a quick script.

## MON-REEL (9:16, 1080×1920, 30 fps)

Clips and stills, an end card, optional music. Use `studio.py reel --spec reel.json`:

```json
{"out": "<avatar>/04_montage/reel-<name>.mp4", "size": [1080, 1920], "fps": 30,
 "items": [{"path": "<clip1.mp4>"}, {"path": "<clip2.mp4>", "start": 0.5, "end": 3.0}, {"image": "<still.png>", "seconds": 2.0}],
 "end_card": {"image": "<endcard.jpg>", "seconds": 2.0},
 "music": null}
```

- **End card:** `studio.py card --out <…>/endcard.jpg --size 1080x1920 --style cta --keyword GLOW --line "I'll send you the full prompt"`. Pass `--image <hero>` to use a photo background.
- **Rhythm:** shots of 2–4 s, cut on action. Hook in the first 2–3 s. The keyword on screen in the last 2 s.
- Clip audio is kept, which matters for talking clips. Stills get silence. `music` is mixed under at −14 dB.
- One-word captions and punch-ins are not automated. If needed, finish in CapCut or another editor and say so in the summary.

## MON-SPLIT (R10 "AI vs ORIGINAL", 013 swap format)

`studio.py split --top <ai.mp4> --bottom <original.mp4> --top-label "AI VIDEO" --bottom-label "ORIGINAL VIDEO" --out <…>.mp4`

Audio comes from the original by default. Then append the end card with `reel`. Signature transition idea from 013, done in an editor: a lime glow (#C8FF2E) sweeps over the changed area for 4–6 frames.

## MON-BOARD (R11 production-board reveal, 020)

One 1080×1920 black frame:
- top 8–38%: the film (16:9 window)
- 42–72%: a 3×4 storyboard grid
- below: the character sheet + 4 expressions, environment plates + a 6-swatch palette

Build the stills grid with Pillow and play the film in an editor. Adult characters only.

## MON-EXPLAINER (R09, 012)

Top 65%: a pure-black graphic panel, one glowing object per idea. Bottom 35%: the presenter in a rounded box. Punch-in to the presenter every 12–16 s. One-word captions at ~62% height.

Graphic objects can be generated (on pure black, no text) or built as code (HTML/canvas → frames → MP4) when exact text or numbers are needed. Assemble in an editor; `studio.py` supplies the cards and the reel concat.

## MON-CONTACT (always)

`studio.py sheet --dir <folder> --title "<NAME> — <shoot>"` for every shoot. This is what the user opens first in Drive.
