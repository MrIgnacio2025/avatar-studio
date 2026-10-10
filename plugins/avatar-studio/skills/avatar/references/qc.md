# QC: pass / fail

Sources: Character Builder Step 5, Prompt Builder §7, Angle Pack Step 6, Swap Edit Step 6, Campaign Kit §4 and Viral Shot Library reject list.

Run QC on **every** test output before rendering finals. Look at the candidate next to the master (hero or sheet), first at **100% zoom**, then at **phone size**. For video, QC the extracted frames (`studio.py frames`). Lip-sync, audio and motion feel need a human; flag them in the summary.

## The 7 checks (these are the columns of RUN_LOG / PROMPT LAB)

| Check | Pass when… | Typical fail → fix |
|---|---|---|
| `face_match` | Same person as the master: eye colour and shape, nose, lips, brows, hairline, freckle pattern, signature detail | face changed → **QF-05**; younger or waxy → **QF-01** |
| `product_match` | Label, colour, proportions and text match the product photo at 200% (`na` if there is no product) | rewrite with the product lock; never accept invented label text |
| `hands` | Exactly five fingers, natural joints, age-matched, contact physics where touching | **QF-07** |
| `focus_skin` | One focus plane; real pores at 100%; no plastic, no embossed texture, no orange or grey cast | all sharp → **QF-06**; carved → **QF-02**; colour → **QF-04**; fake freckles → **QF-03**; wig → **QF-08** |
| `text_logos` | No garbled text, no third-party logos, no stray letters | **QF-10** |
| `motion_timing` | Video: real-time speed, no morphing or floaty motion, cuts on the planned timecodes, same face in every cut (`na` for stills) | re-run with the clock + video negatives; split the clip |
| `cast_rights` | Adult in band (25–35 / 40–50), real not plastic, no celebrity resemblance, consent on file if a real person, client's own product and logos only | **drop**; never "fix" a rights problem with a prompt tweak |

**Also check:**
- the angle really changed (angle packs: not a crop)
- anchors and wardrobe are present
- the world is locked (same light and background across the set)
- it looks good-looking and real, neither ugly nor over-polished

## Verdict

- **keep:** every applicable check passes.
- **fix:** 1–2 checks fail and a quick fix exists. Record `--fix QF-xx`, run that one fix, then QC again. At most 2 fix rounds per shot.
- **drop:** a rights or cast failure, more than 2 failures, or 2 fix rounds already used.

Record it: `studio.py qc --avatar <a> --run <R-…> --verdict keep --check face_match=pass --check hands=pass --check focus_skin=pass --check text_logos=pass --check cast_rights=pass`

**Series rule:** if more than 1 frame in 3 fails `face_match`, stop and fix the sheet or bible (and add the drift to `locks.negatives`), not the frames.

## Output format (what the avatar-qc agent returns)

```json
{"file": "...", "run_id": "R-...", "verdict": "keep|fix|drop",
 "checks": {"face_match": "pass", "product_match": "na", "hands": "fail", "focus_skin": "pass", "text_logos": "pass", "motion_timing": "na", "cast_rights": "pass"},
 "fix_id": "QF-07", "reason": "left hand shows six fingers", "confidence": "high|medium|low"}
```

With low confidence, show the image to the user and ask before you spend credits on a fix.
