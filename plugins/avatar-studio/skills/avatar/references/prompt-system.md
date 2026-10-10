# Prompt system

Source: Prompt Builder v1.1 (13-block formula, 12 laws, 7 types, block library, model adapters, approved decisions C1–C6), plus the Google Nano Banana, fal Kling 3.0 and Luma Seedance guides the playbook cites.

## 1. The 13 blocks (always in this order, written as plain sentences, never as a keyword list)

| # | Block | Image | Video |
|---|---|---|---|
| 1 | **JOB**, verb first: Generate / Using @Image1… transform / Recast / Animate / Edit | ✔ | ✔ |
| 2 | **REFERENCES + ROLE**: "@Image1 = identity (face only)", "@Image2 = product, absolute source of truth" | if refs | if refs |
| 3 | **SUBJECT**: name, age, heritage, body, signature detail, wardrobe in named materials | ✔ | ✔ |
| 4 | **ACTION**: one clear action (video: one per beat) | ✔ | ✔ |
| 5 | **PLACE**: specific and believable | ✔ | ✔ |
| 6 | **CAMERA**: shot size, angle, lens mm, aperture, body or phone; video: **one move per shot** | ✔ | ✔ |
| 7 | **LIGHT**: source, direction, time, Kelvin | ✔ | ✔ |
| 8 | **LOOK + REALISM**: grade or film, then the realism lock | ✔ | ✔ |
| 9 | **TIME**: beats "0–1.5 s: …" adding up to the exact clip length | — | ✔ |
| 10 | **AUDIO**: ambience, labelled dialogue, or "no music" | — | if supported |
| 11 | **LOCKS**: what stays EXACTLY the same | ✔ | ✔ |
| 12 | **NEGATIVES**: short; only drifts you have seen | ✔ | ✔ |
| 13 | **OUTPUT**: ratio, resolution, variants, clear space for text | ✔ | ✔ |

## 2. The 12 laws

1. Verb first.
2. Every reference gets a role. Say what to copy **and** what to ignore.
3. Specific beats pretty: name materials, mm, direction, Kelvin. **Banned words:** cinematic, 8K, flawless, perfect, ultra-detailed, hyperrealistic, masterpiece, stunning, beautiful lighting.
4. Positive first; keep the negatives line short.
5. Name what stays the same; models beautify and redesign by default.
6. One change per edit, and one action plus one camera move per shot.
7. Repeat the identity every time: name + 3 traits + anchors. Always attach the **clean master**.
8. One focus plane: name what is sharp. All-over sharpness is the No. 1 AI tell.
9. Vary imperfections; uniform reads fake.
10. No text, prices or logos in the image unless the job is text. Then quote the exact words and the font. Client logos go on later as layers.
11. Time must match: the beats add up to the exact clip length. Settle the length first.
12. Cheap test first: 1K image / 480–720p video, then the final.

**Approved decisions (2026-10-08):**
- **C1:** grey sheets for video models; warm off-white only for client-facing boards.
- **C2:** no "cinematic".
- **C3:** the default attach-sheet is decided by the lab test. Until then, use the 3-panel grey sheet for video and the 5-view sheet for angles.
- **C4:** "8 labelled sections".
- **C5:** generate at the model's top native size; upscale lightly only for print.
- **C6:** positive first, short negatives.

## 3. Lock library (copy as-is, fill the brackets)

| Lock | Text |
|---|---|
| Identity (face visible) | `Use @Image1 as the single source of truth for [NAME]: same face, same [hair], same [skin detail], same [ANCHORS].` |
| Identity (face hidden) | `Using @Image1 as reference: [only what is visible].` |
| Product | `Use @Image2 as the absolute source of truth for the product. Preserve the exact design, proportions, colours, materials, label text and packaging. Do not redesign or modify it. Do not invent text.` |
| World | `Same light, background and format as the master: [background], [light source + direction + K].` |
| Realism (short) | `Real unretouched skin, natural asymmetry, visible pores, no plastic smoothing, light sensor noise in the shadows.` |
| Realism (full) | see [realism-and-fixes.md](realism-and-fixes.md) |
| Video edit | `Keep the camera, framing, person, motion, timing and everything not mentioned exactly as in @Video1.` |
| Video negatives | `no new objects, no new people, no camera, tripod, crew or lights in frame, no added speech, no new actions, no text, no logos, no beauty smoothing.` |
| Clock | `Real-time playback. No slow motion, no speed ramps, no freeze frames.` |
| Physics | `slight motion blur on fast movement, fabric creases, flyaway hairs, real weight, light 35 mm film grain.` |
| Not-this framing | `This is NOT a full body shot.` / `NO face visible.` (only for drifts you've seen) |

**Words that work:**
- Camera: low angle · high angle · eye level · over-the-shoulder · macro 100 mm · wide 24 mm · 35 mm walk-and-talk · 50 mm natural · 85 mm portrait · f/1.8 shallow depth · handheld phone · locked-off tripod · slow dolly-in · pull-back reveal · orbit · tracking · crane up · whip pan · rack focus · first-person POV.
- Body = look: iPhone (UGC) · Fujifilm (colour) · disposable camera (raw flash) · GoPro (distorted action) · Hasselblad / Canon R5 (premium).
- Light: north window light · golden-hour backlight with long shadows · practical lamp 2700 K · three-point softbox (product) · soft clinical softbox 5500 K.

## 4. The 7 prompt types (skeletons)

- **T1 Hero image (text only):** `Generate a [shot size] photograph of [SUBJECT] [ACTION] in [PLACE]. [CAMERA]. [LIGHT]. [LOOK]. [REALISM LOCK]. Sharp on [focus plane]; background falls off naturally. [NEGATIVES]. [RATIO], [RES].` (the hero uses the 8-section form in [identity-pack.md](identity-pack.md))
- **T2 Reference sheet / board:** see [identity-pack.md](identity-pack.md) and Campaign boards in [recipes-photo.md](recipes-photo.md).
- **T3 Follow-up frame:** `[IDENTITY LOCK]. [PRODUCT LOCK if any]. New shot: [SHOT NAME IN CAPS], [camera position], [what fills the frame], [what she does]. [LIGHT same as master]. [This is NOT … if needed]. [REALISM LOCK]. [RATIO].`
- **T4 Edit / fix:** `Using @Image1, change only [ONE thing, with its physics]. Keep [everything else] exactly as it is.` Attach the bad image **and** the master.
- **T5 Image → video:** describe the **change**, not the image: `[Camera style], real-time speed. 0–[x] s: [action]. [x]–[y] s: [action]. [Physics]. [AUDIO]. Keep [face, outfit, room] exactly as in the start frame. No slow motion, no morphing, no new objects.`
- **T6 Multi-shot:** `[Master line]. @Image1 is [NAME] (face only). 0–2 s: [shot 1 framing + action + move]. 2–4.5 s: hard cut, [shot 2]… Global style: [lens family, light, grade]. Locks: […]. Negatives: […]. Duration exactly [N] s.` Dialogue: describe the action first, then `[Valeria, warm calm voice]: "…"`. Label every speaker; never use pronouns as labels.
- **T7 Recast / swap on real footage:** `Replace the [person] in @Video1 with the [woman/man] from @Image1. Take ONLY [face, hair, body] from @Image1. IGNORE [clothes/background] in @Image1. Same person in every frame from 0 s to the end. Everything else is copied exactly from @Video1: [location, crowd, camera moves, cuts, timing, body movement, lip movement].`

## 5. Model map (role → model). Check the id with `studio.py models` and `models --get <id>`

| Role | First choice | Alternatives | Notes |
|---|---|---|---|
| Multi-reference stills, exact label text | **Nano Banana Pro** (`nano_banana_pro`; `nano_banana_2` is an **alias of NB Pro**) | GPT Image 2.5 (`gpt_image_2_5`, always pass `quality=high resolution=2k`) | Up to 14 refs; give each a role; 1K / 2K / 4K; ratios 1:1 · 3:4 · 4:5 · 9:16 · 16:9 … |
| Angle packs from one photo of a real-looking person | **Seedream 5** | Nano Banana Pro | Swipe 008 creator's pick; test both |
| Trained identity | **Soul 2.0** with `--soul-id` (`text2image_soul_v2`) | — | Train from 5–20 images (CLI); never from a stranger's photo |
| Image → video ≤ 15 s, dialogue | **Kling 3.0** (`kling3_0`, `kling3_0_turbo` for drafts) | Seedance 2.5 | Start / end frame; `--duration`; `--sound` |
| Long or multi-shot video, recast, multi-angle ≤ 30 s | **Seedance 2.5** (`seedance_2_5`) | Genjutsu (Higgsfield motion transfer, up to 30 refs) | Time-ranged lines + one global style line |
| One detail edit on video ≤ 10 s | **Gemini Omni Flash** (Higgsfield Omni) | — | Lock line first, ONE change |
| Voice | `text2speech_v2` | real human read (best) | Cloned voice only with consent |
| Product-only shots | `product-photoshoot` (CLI) | Nano Banana Pro + product lock | — |

**Full routing, presets, product photoshoot, Marketing Studio and upscalers:** see [higgsfield-advanced.md](higgsfield-advanced.md).

**Ids change:** run `studio.py models` once per session. If the role's id differs from this table, use the live one and mention it in the run notes.

### Verified on the CLI (2026-10-10, first real test)

| Id | Credits | Plan | Params that matter | Result |
|---|---|---|---|---|
| `text2image_soul_v2` | 0.12 | free OK | `aspect_ratio` (no 4:5, use 3:4), `quality` 1.5k / 2k, max **1** image ref, `seed` | Excellent hero realism at 1536×2048. The JSON also returns a style-preset thumbnail; `studio.py` ignores it |
| `nano_banana_pro` | 2 (1K/2K), 4 (4K) | free OK | `aspect_ratio` incl. 4:5, `resolution`, up to 14 refs | Product packshot with exact quoted text: perfect |
| `seedream_v5_pro` | 1.25 (1K), 2.5 (2K) | **needs Basic plan or higher** | up to 10 refs, no 4:5 | Rejected on free (`job_minimum_basic_plan_required`, no charge) |
| `seedream_5_0_flash` | 0.5 | free OK | up to 10 refs, `resolution` 1k / 1.5k / 2k | Identity kept very well from hero + product refs; small label text can garble (QF-11) |
| `kling3_0` | 7.5 per 5 s | — | `duration`, `mode` std/pro/4k, `sound` on/off, `start_image` | not yet tested |
| `seedance_2_5` | 15 per 5 s at 480p | — | — | not yet tested |

`studio.py cost` does **not** warn about plan gates. A plan-gated run fails fast and costs nothing; fall back to the next model in the role.
