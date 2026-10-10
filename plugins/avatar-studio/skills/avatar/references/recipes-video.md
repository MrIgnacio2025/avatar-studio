# Video recipes

Sources: Character Builder 4B (009c), Angle Pack Step 8 (008b), Swap Edit v1 (013 / 013b), Story Loop Script v1 (012), Viral Shot Library R01–R11 (011, 020) and Prompt Builder T5–T7.

Claude can't watch video. To QC a clip, run `studio.py frames --video <clip> --fps 2`, then look at the frames against the master. Lip-sync and audio need a human check: say so in the summary.

**Defaults:**
- Draft at **480p** (Seedance) or **720p** (Kling) with 1 output.
- Re-render the keeper at 1080p.
- 9:16 unless asked otherwise.
- Settle the length before writing the beats.

## A · Animate a still (`VID-I2V`, type T5)

Start frame = an approved photo of the avatar (never a fresh untested image). Use Kling 3.0 (≤ 15 s, `--start-image`, `--duration`, `--sound off|on`) or Seedance 2.5 (≤ 30 s).

```
[Handheld phone | Locked-off tripod | Slow dolly-in], real-time speed.
0–[x] s: [one action].  [x]–[y] s: [next action].
[Camera relation to subject]. [Physics: hair and fabric react, real weight, slight motion blur on fast parts].
[AUDIO line or "No music."]
Keep [NAME]'s face, outfit and the room exactly as in the start frame. No slow motion, no morphing, no new objects, no text.
```

**Durations:** 4–5 s = one subject, one action, one move. 10–15 s = a staged sequence of 2–4 beats.

## B · Talking presenter (`VID-PRESENTER`)

Script → voice → start frame → lip-synced clip(s). Pick the most realistic route the user can supply:

1. **Best:** a real person reads the script on a phone in any room, then **recast** that take into the avatar (§C). Natural timing, breath and hands.
2. **Good:** voice audio (a real read, or `text2speech_v2` preset / consented clone) + `PH-PRESENTER` start frame → Kling 3.0 or Seedance 2.5 with `--audio`:

```
Locked-off tripod shot, no camera movement, no zoom. The person speaks straight into the lens with energy, matching @Audio1 word for word. Natural hand gestures: counting on fingers, an open palm on questions, pointing up on key words. Small head nods on stressed words, eyebrows lift on questions, natural blinks, slight body sway. Real-time speed. No text, no music, no new objects.
```

**Length trick:** cut a 60–100 s talk into clips of 15 s or less. Put each seam at a punch-in or a graphic-only beat so it never shows.

**Script:** use the Story Loop:
1. STAKES: a character + something at risk + a deadline.
2. BIG QUESTION in the first 10 s.
3. HEADFAKE: lead to A, reveal B; true in hindsight.
4. REHOOK.

Write for the ear: max 12 words per sentence, sharpest line first, one keyword CTA said **and** shown. **Every claim must be true for the client**; ask for facts, never invent them.

## C · Recast a real take (`VID-RECAST`, type T7), the most realistic motion

Driving video: our own, licensed or self-filmed footage, 4–30 s. Never a celebrity's video; check the song rights. Reference: the 3-panel grey sheet (face erased in panel 2). For outfits that change per cut, use a storyboard grid with one panel per cut.

Use Higgsfield **Genjutsu** (Motion Transfer, up to 30 refs, up to 1080p) or **Seedance 2.5** with `--video`:

```
RECAST — ONE CHARACTER, WHOLE VIDEO: Replace the [person] in @Video1 with the [woman/man] from @Image1. Take ONLY [her/his] face, hair and body from @Image1. IGNORE [her/his] clothes in @Image1 completely. [She/He] is the only person replaced, and the same person in every single frame, from 0 s to the end, across all [N] cuts. Everything else is copied exactly from @Video1: every location, background, crowd, light, camera move, cut, timing, body movement and lip movement.
```

To keep the sheet's outfit instead, delete the IGNORE line and name the outfit for each cut.

**Checks:**
- same face in every cut
- nobody else swapped
- hands and feet clean
- no leftover text or logos
- lip-sync holds

## D · One take → many angles (`VID-MULTIANGLE`, Angle Pack Step 8)

**Source take:** tripod, 15–22 s, 1080p, a room with depth, warm practicals, 3–5 physical actions as cut points, 0.5 s pauses between sentences.

1. **Map the take:**
   - `studio.py frames --fps 4`
   - write down the timecode of each action and sentence end
2. **Shot list rules:**
   - a cut every 1.2–2.5 s (never more than 3 s), only on an action or a sentence end
   - alternate distance on every cut
   - first shot = original framing, last shot = widest
   - lens in mm on every shot
3. **Prompt** (Seedance 2.5 with `--video`), sections in this order:

```
THE TAKE: @Video1, [length] s, [who, where, what happens].
LOCKED: Keep the same presenter and room. Preserve face, clothes, standing position, dialogue, actions, lip movements and timing. Keep the original light and every spoken word.
CONTINUITY: props and hands stay where they are in every angle.
MOUTH MAP: talking [0.0–3.2 s, 4.0–7.5 s…]; quiet [3.2–4.0 s…].
EYELINE: always toward the original camera position.
CLOCK: real-time, no ramps, hard cuts only at the listed timecodes.
COVERAGE: 00.0 MEDIUM eye level 35 mm · 02.1 HIGH ANGLE 28 mm · 04.0 LOW CLOSE-UP 50 mm · 06.3 SIDE PROFILE 50 mm · … · [end] WIDE from the far corner 20 mm.
NEGATIVES: Change only the camera angle and framing. No new objects. No added speech. No new actions. No text.
```

**Test at 480p.** Fix one shot at a time, or split into 7–10 s pieces. Final at 1080p. Rough cost: ≈ 30–120 credits per 10 s on Seedance 2.5.

## E · Swap edits (`VID-SWAP-*`), one take → many variants

| Change | Tool | Prompt core |
|---|---|---|
| Character | Genjutsu | `Replace the person in the video with the character from the reference sheet. Keep the exact same motion, gestures, head turns, lip movements and timing. Keep the same room, camera and light. Match skin, hair and clothing to the sheet in every frame. Real unretouched skin, natural phone-camera look.` |
| Wardrobe | Genjutsu | `Keep the same person, face and hair. Change only the outfit to: [named materials]. Keep the motion, timing and room. Fabric moves naturally with each gesture.` |
| Location | Genjutsu | `Keep the same person, outfit, motion and timing. Move the scene to [specific place with concrete details]. Match the camera angle and handheld movement. Light the person to match the new room.` |
| Product | Genjutsu (Replace objects) | `Replace the [placeholder prop] in [her/his] hands with the product from the reference images. Same size relation to the hands, label facing camera when turned, correct reflections and shadows. Keep everything else unchanged.` (3–6 real product photos) |
| One detail | Omni (≤ 10 s, 720p) | Lock line first: `Keep the camera, framing, person, motion, timing and everything not mentioned exactly as in @Video1.` Then ONE change: object swap, add an element, material, environment, relight day→night, floor → water, clone of the same person |

**Source take spec:**
- tripod for location/object swaps; handheld is fine for character swaps
- bright even daylight
- plain clothes, no logos
- hold a simple stand-in where the product will go

**Rules:** never swap in a real celebrity or stranger; only the client's real products; never change a property for sale. Chain Omni edits one at a time.

## F · Viral shot recipes (`VID-R01..R08`)

Start frame from `PH-VIRAL-*`, then Kling 3.0 (720p draft → 1080p). Athletic moves: film yourself on a phone and use Motion Control or Genjutsu. Clones and collages are edit jobs, not generation jobs.

| ID | Recipe | Motion core |
|---|---|---|
| R01 | Messy BTS phone POV hook (≈3 s) | bystander iPhone, handheld shake, crew at golden hour (better filmed for real) |
| R02 | Camera inside the bag | 12 mm looking up from inside a shopping bag; she rips the tissue and grabs the product (variants: box, fridge, mailbox, locker) |
| R03 | Locked-off full-body insert (0.4–0.5 s breather) | 35 mm at chest height, one simple step |
| R04 | Cut-out collage outfit swap | 3 clips, same walk and framing, 3 outfits, layered in the edit |
| R05 | Hair-whip spin → chair drop | 3 locked-off clips (28 / 35 / 24 mm), cut on the sit |
| R06 | Fisheye kick → material macro | 8 mm ground fisheye kick, then macro whips (6 cuts in ~2 s) |
| R07 | Street-post wipe | lateral track past a foreground post; cut when the post fills the frame |
| R08 | Clone build | locked camera, 5 clips with one action each in different spots, masked together |

Global: say `handheld` OR `locked-off`, the real mm, the real height and a real light source. Use `visible pores, fabric creases, flyaway hairs, light 35 mm film grain, slight motion blur`. One action and one camera move per shot.

**Reject a take on:**
- face drift
- wrong finger count
- fabric melting into skin
- text or logos appearing
- a morphing crowd
- floaty slow-motion

## G · Formats that need video (assembled in montage)

- **R09** split-screen neon explainer (presenter bottom 35%, graphic top 65%)
- **R10** same take, impossible coverage ("AI VIDEO" vs "ORIGINAL VIDEO")
- **R11** production-board reveal (film + storyboard + character sheet + environment plates)

See [recipes-montage.md](recipes-montage.md).
