# Realism lock, the 10 rules, quick fixes

Source: Character Builder 2B (from swipe 005b, @dezinbydeepak), with 001, 003 and 005. These are our generalised versions; fill the `[brackets]` from the bible.

## Realism lock: full (paste at the end of EVERY people prompt)

```
Photographic realism priority: natural irregular pores, age-true [lines / texture] that follow real facial muscle direction, [thin-skin zones for this age, e.g. around the eyes and neck], [freckles / marks] of varied size, density and softness, fine vellus hairs, restrained specular highlights and believable depth. No airbrushing, no de-aging, no skin smoothing. Never add an embossed texture overlay, carved or cartoon-deep wrinkles, repeated maze-like ridges, whitening haze or aggressive microcontrast. At portrait scale texture stays natural; macro scale reveals region-specific detail. Preserve sharp eyes and natural tonal transitions without smoothing the whole face.
```

**Short version** (video start frames, busy prompts): `Real unretouched skin, natural asymmetry, visible pores, no plastic smoothing, light sensor noise in the shadows.`

**World lock** (series consistency): `Same [aspect], same [background], same [light source and direction]; only framing and focus change.`

## The 10 rules (why the lock works; use them to write and to judge)

1. **Texture is regional.** Pores are bigger beside the nose, finer on the cheekbone, thinner around the eyes and neck.
2. **Say what to keep AND what not to do.** Models beautify by default.
3. **Lines follow the muscles.** Never random cracks.
4. **Vary every imperfection.** Anything uniform reads fake.
5. **Soft, broad highlights.** No oily glaze, no wet metallic shine ("not wet, not dry").
6. **One focus plane.** Name what is sharp. All-over sharpness is the No. 1 AI tell.
7. **Ban the AI texture:** embossed overlay, maze ridges, whitening haze, aggressive microcontrast.
8. **Hands match the face's age.** Show veins, tendons, knuckle creases, spots and real cuticles, with **exactly five fingers**.
9. **Contact = physics.** Skin compresses under a touching hand, with a soft contact shadow.
10. **Lock the world.** Same light, background and format across the set.

Also from 001: **concentrate texture in one zone** and keep the rest calm. Name the **colour anchors** in every frame where they appear, even at the edge.

## Hand block (any shot showing hands)

```
[Her/His] hands match [her/his] age: [skin quality for age], soft visible veins and tendons on the back of the hand, knuckle creases, fine skin lines, [freckles / spots if any], [nails from bible] with real cuticles. Anatomically correct hand with exactly five fingers, natural joint bends and proportions, relaxed not stiffly posed, no merged or extra fingers.
```

Contact add-on: `Fingertips press lightly so the [cheek] skin compresses and forms soft natural folds, with a subtle contact shadow beneath each finger.`

## Quick fixes (QF). Attach the BAD image **and** the clean master, apply ONE fix per run

| ID | Problem | Fix prompt |
|---|---|---|
| **QF-01** | Face looks younger or waxy | `Preserve identity, crop and lighting. Restore [NAME]'s real age from the identity reference: [her age markers, e.g. fine expression lines, undereye texture, exact freckle pattern]. Reduce smoothing only; do not add new lines or deepen existing ones.` |
| **QF-02** | Lines look carved or overdone | `Preserve the face and colour. Soften lines that look carved, etched or cartoon-deep back to natural age-true lines matching the identity reference. Remove embossed or maze-like texture overlays. Keep crisp eyes without sharpening all skin equally.` |
| **QF-03** | Freckles or marks look fake, like dirt | `Preserve identity and lighting. Make freckles and marks soft-edged and varied in size, colour and density, sitting within the skin rather than printed on top. Remove uniform dot patterns and any marks not present in the identity reference.` |
| **QF-04** | Skin turns orange, yellow or grey | `Match base skin colour and [undertone] to the identity reference. Remove any orange, yellow or grey cast. Keep natural warmth at nose and cheeks and detailed soft shadows without raising the whole complexion.` |
| **QF-05** | The face changed | `Restore the reference [nose shape, lip outline, eye shape and colour, brow shape, hairline, hair colour] and [signature detail]. Keep this image's framing and pose. Do not redesign the face.` |
| **QF-06** | Everything equally sharp | `Keep [the named subject plane] sharp and let depth soften naturally away from it. Do not blur the whole image and do not use a hard circular blur mask.` |
| **QF-07** | Hand wrong or too young | `Preserve identity, pose, crop and lighting. Correct the hand to exactly five anatomically natural fingers with correct joint bends and proportions. Match [her/his] age: [hand block details]. Keep realistic skin compression and a soft contact shadow where the hand touches.` |
| **QF-08** | Hair looks like a wig or plastic | `Preserve face, pose and lighting. Make the hair natural: individual strands of varied thickness and separation, [colour root→ends from bible], fine flyaways and baby hairs at the hairline, soft light on the highlights. Remove helmet shine, clumped plastic strands and wig-like hairlines.` |
| **QF-09** | Wardrobe or anchor drifted | `Preserve identity, pose and light. Restore the outfit exactly as in the master: [anchors + wardrobe items in named materials]. Remove any new accessories or logos.` |
| **QF-10** | Garbled text or logo appeared | `Remove all text, letters, numbers and logos from the image. Keep everything else exactly as it is.` |

| **QF-11** | Product label text garbled (small print melts, e.g. "Proteosm mineral") | `Using @Image1, change only the printed text on the [product] so it matches @Image2 exactly: "[exact label text]" in [font description], same size and position. Keep the hand, the product shape, the face and everything else exactly as they are.` Attach the bad image as @Image1 and the clean product packshot as @Image2. |

QF-09 and QF-10 are our additions, built from the campaign-kit failures seen in swipe 021. QF-11 was added after the first real test (2026-10-10): Seedream 5.0 Flash kept the big wordmark but garbled the small label line in a 1K shot. Prevent it by giving the product a large share of the frame, or by generating product close-ups at 2K.

**Escalation:** if a shot fails twice, stop fixing it. Either drop it or rewrite the shot prompt. If the same problem shows up in more than 1 of 3 frames, fix the **sheet or bible**, not the frames.

## Resolution honesty ("8K")

Generate at the model's top native size (4K on Nano Banana Pro). Realism comes from the prompt, not the upscaler. Upscale lightly, and only for print. Check every image at 100% **and** at phone size. Post at 1080×1350 (4:5) or 1080×1920 (9:16).
