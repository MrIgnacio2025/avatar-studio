# Identity pack: hero → sheets → (Soul ID)

Source: Character Builder v2.7, Steps 2, 2B, 3, 3B, 3C and 3D (swipes 001, 003–007d, 009).

Never generate a scene before the hero has been chosen and at least one sheet exists. Everything later attaches these files.

## Step 1 · Hero (recipe `ID-HERO`, type T1, no attachment)

Write the hero as **8 labelled sections**, in this order, then add the full realism lock. Use 4:5 (or 3:4), **4 variants at 1K** for the test.

```
SCENE: Medium close-up portrait, head and upper chest, centred, plain [background] softly out of focus.
MODEL: [NAME], [age]-year-old [heritage] [woman/man], [body/build], [face shape, cheekbones, nose, lips, jaw], [eyes with iris detail], [brows], [hair colour root→ends, texture, length, styling, a few flyaways]. [Personality → expression]: calm direct gaze into the lens, lips gently closed.
WARDROBE: [default look in named materials] + [ANCHORS].
SKIN: [tone + undertone]. Texture concentrated in one zone: pores clearly visible beside the nose, finer on the cheekbones, fine vellus hair catching the light, sheen "not wet, not dry". [2–3 real imperfections]. No smoothing, no airbrushing.
MAKEUP: [exactly what is and isn't applied].
LIGHTING: [source] from [direction in degrees], [Kelvin] K, [fill], one soft catchlight in each eye.
CAMERA: [body], [lens] at [aperture], eye level; sharp on the eyes and upper cheeks, ears and hair gently softer; [grain]; [grade].
MOOD: [one short line].
This is a clean identity master photograph: no text, no logo, no collage.
[REALISM LOCK — full]
```

**Pick:** show the 4 options (contact sheet) and ask the user to choose **the most natural one, not the prettiest**. Check eye colour, nose, lips, freckle pattern, hairline and the signature detail. Re-render the chosen variant at 2K if the test was 1K. Save it as `assets.hero`.

## Step 2 · 3-panel grey sheet (recipe `ID-SHEET3`, the default attach-sheet for **video**)

Format 16:9 at 2K. Attach @Image1 = hero.

```
[IDENTITY LOCK]. [One-line subject description from the bible + the default outfit in named materials].
3-panel character sheet on a flat neutral grey studio background, evenly lit, no environment, no props, no cast shadows on the backdrop.
Panel 1: front-facing close-up of the head and shoulders.
Panel 2: full body, front view, neutral standing pose.
Panel 3: full body, back view, same pose and scale.
Consistent proportions and costume across all three panels. Real unretouched skin, natural asymmetry, no plastic smoothing.
```

After generating, erase **only the face in Panel 2**, so video models take the face from Panel 1 alone. Look at the sheet, estimate the head box as fractions of the image, then run:

`studio.py erase --image <sheet> --box 0.43,0.08,0.57,0.24`

The output is `…-face-erased.png`. Check there is no grey halo over the hair. Save it as `assets.sheet_3panel`.

**Prop sheet** (when a prop recurs): `[Prop description]. 2-panel prop sheet on a flat neutral grey studio background, evenly lit, no environment, no cast shadows. Panel 1: front-facing close-up of the [prop]. Panel 2: full view of the [prop].` Save it to `assets.prop_sheets`.

## Step 3 · 5-view sheet (recipe `ID-SHEET5`, the attach-sheet for **angles and profiles**)

1. Build our blank template: `studio.py template5 --out <avatar>/01_identity/template-5view.png --name "<NAME>" --age <age> --height "<5'6\" (66 inches)>" --gender <g>`.
2. Upload in this order: @Image1 = hero (face and full outfit visible), @Image2 = template.
3. Prompt:

```
@Image1: character identity (the person). @Image2: character sheet template (the layout).
Make a character sheet exactly in the style and layout of @Image2, using the person from @Image1 as the character.
Panels, left to right, with these exact labels: FACE CLOSE UP | FRONT | BACK | LEFT PROFILE | RIGHT PROFILE.
Same person in every panel, strong identity consistency. Outfit: exactly the same outfit as in @Image1.
Pose: neutral standing pose, arms relaxed, legs straight, no dynamic pose. Face close-up: front view, neutral expression, clear facial details.
LEFT PROFILE means the character looks toward the left edge of the image.
Template fidelity: same panel layout, same ruler placement, same typography, same info block. Lighting: soft even studio light, neutral light grey background, no props, no environment.
Rulers: scale each full-body figure so the top of the head meets the top of the ruler ([height]).
Priority: 1) exact identity from @Image1 2) exact template from @Image2 3) consistent views 4) clean sheet.
```

4. **Checks:**
   - Labels read exactly as written, one per panel.
   - LEFT PROFILE faces image-left.
   - The head touches the ruler top.
   - The outfit is the same in all 5 panels.
   - No props.
   - No invented info.

Save the result as `assets.sheet_5view`.

The Prompt Lab test **P-SHEET-GEN-01** (5-view vs 3-panel → Kling 5 s) settles the default. Log both runs with recipes `ID-SHEET3` / `ID-SHEET5` and compare face match.

## Step 4 · Full continuity board (optional, recipe `ID-BOARD`, client ID card and training bank)

4:5, warm off-white background (client-facing). Layout:

- **Row 1:**
  - Hero head-and-shoulders (25% width)
  - Name in large type + profile (25%)
  - Turnaround FRONT / 3/4 / SIDE / BACK, head to footwear (50%)
- **Row 2:** face FRONT / 3/4 / PROFILE + 8 expressions (neutral, happy, laughing, serious, surprised, confident, playful, thinking).
- **Row 3:** 6 poses (standing, walking, sitting on the studio floor with no furniture, relaxed, leaning, hands at chest) + 6 costume close-ups, each labelled in 3 words or fewer.
- **Row 4:** 4 colour chips + 5 material swatches with name and HEX, plus a "DO NOT CHANGE" box.

Lock line: `Every view must depict the same character in the same outfit. Do not redesign, beautify, age, stylise, simplify or produce alternate versions. Character only: no props, no additional characters, no environments, no alternate outfits.`

The board is **not** attached to video models; there it leaks extra panels and text.

## Step 5 · Soul ID (optional, recipe `ID-SOUL`), for long-running characters

1. From the chosen hero, generate **20–25 variations of the same person**: different expressions, light angles and framings, the same face, mostly the default outfit. Use T3 prompts with the identity lock (e.g. "three-quarter left, soft smile", "profile right, window light", "laughing, eyes half closed", "looking down, reading"). Drop any that drift.
2. Train: `studio.py soul --avatar <slug> --images "<avatar>/01_identity/soul-set/*.png"`. It takes about 10 minutes and stores `soul.id` in the bible.
3. From then on, use the Soul model with `--param soul-id=<id>` (or the CLI's `--soul-id`) for hero-quality stills. Never train on anyone else's photos.

## Step 6 · ID card

Run `studio.py sheet --dir <avatar>/01_identity --title "<NAME> — identity pack"`. Show the user the contact sheet, set `status` to `active`, and add a history line.
