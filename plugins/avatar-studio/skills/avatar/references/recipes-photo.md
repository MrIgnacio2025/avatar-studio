# Photo recipes

Sources: Angle Pack v2.1 (swipe 008), the Character Builder macro sets (001, 005b, 006), the Pink Garden editorial (004), Campaign Storyboard Kit v1.2 (021), Viral Shot Library (011) and Story Loop 6.2 (012).

**Every photo prompt** = identity lock (face-visible or face-hidden form) + recipe text + world lock + realism lock (short or full) + output line.

**Attach:**
- Hero or 5-view sheet for angles (+ product photo as @Image2 if there is a product).
- 3-panel sheet for video start frames.

**Run order (all packs):**
1. Test **one shot per touchpoint** at 1K.
2. QC.
3. Batch the rest.
4. Re-render keepers at 2K / 4K.

## A · Angle Pack (`PH-ANGLE-NN`), one look → up to 34 real camera angles

Formula:
- **A, face visible:** `Keep the exact same [woman/man] from @Image1 ([NAME], [3 traits]), same [WARDROBE], same [PRODUCT], same [LOCATION], [LIGHT]. Photorealistic candid phone photo. New camera angle: [ANGLE IN CAPS], [camera position], [what fills the frame], [what she/he does].`
- **B, face hidden:** `Using @Image1 as reference: [only what is visible]. …`
- **C, skin visible:** add `Real unretouched skin, no plastic smoothing, no airbrushing.`
- **Pass rule:** the angle really changed (it is not a crop).

| ID | Angle | Camera instruction |
|---|---|---|
| 01 | WIDE | full body small in frame, whole location visible |
| 02 | MEDIUM | waist up, holding the product |
| 03 | CLOSE-UP | face and shoulders, background soft |
| 04 | MACRO | product label and fingertips, skin texture (face hidden) |
| 05 | OVERHEAD FISHEYE | top-down fisheye, figure centred, location curving |
| 06 | PROFILE | strict side view |
| 07 | THREE-QUARTER | camera 45° off, head turned back over the shoulder |
| 08 | REAR | from behind (face hidden) |
| 09 | OVER-THE-SHOULDER | blurred shoulder in the foreground |
| 10 | POV | first person, own hands using the product (face hidden) |
| 11 | PRISM REFLECTION | rainbow refraction across the frame, ghosted face |
| 12 | EYE-LEVEL | straight on, chest up |
| 13 | LOW-ANGLE | camera at knee height or lower pointing steeply up, sky fills the top half, product pushed toward the lens and large in the foreground, figure strong against the sky. Write the height in plain words; "low angle" alone comes out near selfie height (first real test vs the swipe 008-13 benchmark) |
| 14 | HIGH-ANGLE | ~45° down, she looks up into the lens |
| 15 | DUTCH | camera tilted ~25° |
| 16 | OVERHEAD FLAT | flat top-down, hard shadows |
| 17 | AERIAL DRONE | figure tiny, whole surroundings |
| 18 | GROUND-LEVEL | floor texture big in the foreground |
| 19 | WORM'S-EYE | straight up from the floor |
| 20 | INSIDE A HOLE | looking up from the bottom of a hole or box |
| 21 | RAISED-ARM HEIGHT | ~3 m high, product reached toward the lens |
| 22 | WIDE-ANGLE CLOSE-UP | 16 mm, product huge in the foreground |
| 23 | FISHEYE | barrel distortion, full body |
| 24 | FISHEYE CLOSE-UP | playful distortion, face near the lens |
| 25 | HIGH-ANGLE CLOSE-UP | from above, tight on the face |
| 26 | LOW-ANGLE CLOSE-UP | from below the chin, tight |
| 27 | SELFIE | arm visible at the frame edge, phone-camera look. Say **which hand holds the phone** ("her left arm extends toward the lens, out of frame; her right hand holds the product and dots cream with the same fingertip"). If you don't, the model gives her two busy hands and it stops reading as a selfie |
| 28 | SILHOUETTE | backlit, shape only (face hidden) |
| 29 | FOREGROUND OCCLUSION | shot through blurred props |
| 30 | FOREGROUND FOCUS | product sharp, person soft |
| 31 | BACKGROUND FOCUS | prop soft in front, person sharp |
| 32 | LENS FLARE | golden streaks across the frame |
| 33 | MAGNIFYING GLASS | one eye enlarged through a lens |
| 34 | INSIDE THE FRIDGE | camera behind the shelves looking out |

**Touchpoint packs (choose by where the images will run):**
- `PACK-ADS`: hook angles 23, 20, 34, 15
- `PACK-STORIES`: 27, 10, 03
- `PACK-WEB`: 04, 30, 01
- `PACK-BRAND`: 17, 28, 11, 32
- `PACK-ESSENTIALS` (default 6): 03, 02, 13, 07, 04, 01

## B · Beauty macro set (`PH-MACRO-*`), skin, beauty, med-spa, dental

Keep the world fixed (one background, one window light). Only framing and focus plane change. Use 4:5 and the full realism lock. Each shot names its focus plane.

| ID | Shot | Focus plane |
|---|---|---|
| EYE | Extreme macro of the left eye, brow and upper cheek; iris fibres, one soft rectangular catchlight, individual lashes | iris and lid margin |
| LIPS | Frontal macro of mouth, philtrum and chin; lipstick settles into fine lines (if worn) | lip seam |
| CHEEK | Three-quarter close: eye, cheekbone, nose, nasolabial area; raking soft light reveals relief | eye and nearest cheek |
| PROFILE | Tight side profile, brow to chin, narrow negative space | nearest cheek and nose contour |
| EAR | Ear, temple, hairline and the signature accessory (real metal weight) | accessory and ear ridge |
| NECK | Neck, jaw, collarbone diagonal, satin highlight (not wet) | collarbone ridge |
| HAND-CHEEK | Head + hand along the jaw, skin compression + contact shadow (hand block) | eyes and fingertips |
| HAIR-HAND | Fingers sliding into the hair, strands lifting individually | fingers in hair + nearest eye |
| CHIN-HAND | Chin resting on the back of the hand | eyes and knuckles |
| NAILS | Hands with nails, product or texture (001 style) | nail plate |

## C · Detail callouts (`PH-DETAIL-*`), menswear, products, accessories (006)

Start with the identity lock, then:

```
Camera zooms into [ZONE]. Crop starts [exact plain-words crop, e.g. just below the chin — NO face visible]. A photographer is standing [30 cm] away.
What must fill the frame: [bullet-like sentence list]. This is NOT a full body shot. 100 mm macro lens, f/2.8, soft natural daylight, no smoothing, 3:4, no text.
```

## D · Editorial world (`PH-EDITORIAL-*`), one look across locations (004)

Continuity comes from **wardrobe and prop anchors** named in every frame. Framings:
- overhead drone 90° at 35 mm f/3.5
- walking toward the camera at 50 mm f/2.4
- ground level through grass at 35 mm f/2
- botanical close-up at 100 mm f/1.4
- full body at 85 mm f/2.8

Light by time of day (overcast, golden hour, dusk). Grade trick: desaturate the background greens so the hero colour pops.

## E · Campaign Kit (`PH-BOARD-01..08` + `PH-FRAME`), 8 locked boards → ads

Never generate scenes before boards **01, 02, 04 and 08** exist. Board 08 is attached to everything after it.

| Board | Content | Lock sentence (end of prompt) |
|---|---|---|
| 01 Character | profile table + 5 swatches, hero 85 mm, 5 views, 6 expressions, detail close-ups, outfit flat-lays (grey if it will be attached to video, off-white if client-facing) | `Same face, same proportions, same hair in every tile; no plastic retouching; no logos on clothing.` |
| 02 Product | hero 3/4, front, back, side, top, bottom, packaging, 5 close-ups, 4 material swatches, scale with real cm, 5 highlight icons | Product lock + `Do not invent text.` |
| 03 E-commerce | hero, front and side on white, 4 details, lifestyle, scale in hand, packaging, 4 benefit icons | `Preserve the product without modification; consistent light and colour; true colour [HEX], label text unchanged.` |
| 04 World | locations, interiors and exteriors, time of day, light, 6-swatch HEX palette, product placed in the world | `Maintain visual continuity across every environment; no people, no signage or logos.` |
| 05 Wardrobe & props | 4 looks on the same person, flat-lays, shoes, bags, accessories, jewellery, props, hair and makeup, palette | `Same face as the reference in every look. No brand logos.` |
| 06 Shot board 3×3 | wide, medium, close-up, macro, over-the-shoulder, low, high, tracking 35 mm, product hero (24 / 50 / 85 / 100 mm) | `Consistent character, product, environment and light across every frame.` |
| 07 Scene storyboard 9 beats | establish → enters → notices product → interaction → application → result → product hero → connects with audience → final frame | `Same face, outfit, product and light in all 9 frames; do not write ad copy into the image.` |
| 08 Continuity master lock | character + identity line, outfit, product (HEX), environment, light, camera (50 mm, eye level / slight low, shallow depth), 7 HEX swatches, 5 props | `Preserve all locked details exactly in every future scene.` |

**Final frame (`PH-FRAME`):** `Using the attached continuity board, character board and product board: [NAME] in [location], [shot], [action], holding [PRODUCT] label facing camera, [light], [lens], [9:16 / 4:5]. Change only: [one variable]. Leave the top [20]% clear for text.` Test 3 frames; if more than 1 drifts, fix the boards. Offer: "Campaign Kit" = 8 boards + 12 ads + 3 video start frames.

## F · UGC set (`PH-UGC-*`), phone-native, believable

Camera: iPhone main lens or front camera, handheld, natural mixed light, slight noise, imperfect framing.

| ID | Shot |
|---|---|
| SELFIE | arm-length selfie, product near the cheek |
| MIRROR | mirror selfie, phone visible |
| UNBOX | hands opening the package on a bed or table, top-down |
| ROUTINE | applying or using the product at the bathroom sink |
| REVIEW | talking-head start frame, eye level, kitchen or bedroom |
| BEFORE-AFTER | split frame, same light, same angle; only real changes allowed |

## G · Presenter start frame (`PH-PRESENTER`), for talking videos (Story Loop 6.2)

```
Vertical 9:16 frame from a phone on a tripod at eye level, about 1.2 m away, main phone lens. The person from @Image1 [one-line identity], wearing [plain outfit, no logos], [holding a small black wireless microphone at chest height | hands relaxed]. Medium shot from mid-torso up, eyes in the upper third, looking straight into the lens. Background: [client's world, specific objects]. Light: one large soft key from camera-left at 45°, [accent rim], background about two stops darker than the face. f/2.8 look, background softly blurred. [Realism short].
```

## H · Viral start frames (`PH-VIRAL-R01..R08`)

The start stills for the Viral Shot Library video recipes. Skeleton:

```
Vertical 9:16, [lens mm] at [camera height/position], [framing]. [Setting with concrete props]. [NAME from @Image1] — [look] — wearing [exact wardrobe]. [Pose/action, expression, eyeline]. [Light source + direction + time], [phone/film look, grade, grain]. [Texture cues]. No text, no logo.
```

Then animate with [recipes-video.md](recipes-video.md) §F.

## I · Text-layer variants (`PH-LAYERS`)

One clean image becomes 4 deliverables: label, carousel cover, ad variant and thumbnail. Text never goes into the AI image. It is added in montage (`studio.py card` / `carousel`).

A/B headlines: write 5 hooks (pain · benefit · number · question · proof), duplicate the image 5×, change only the headline layer.
