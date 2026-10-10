# Avatar Bible (`avatar.json`)

The bible is the single source of truth for an avatar. Every prompt is built from it, and every change to it gets a `history` line. Schema: `schemas/avatar.schema.json`. Template: `templates/avatar.example.json`.

Sources: Character Builder v2.7 (Step 1), Campaign Kit board 01, swipes 001, 003–007.

## Fields and house defaults

| Field | What to write | Default when the user is silent |
|---|---|---|
| `name` | First name only, original | Pick one that fits the heritage and the brand |
| `client`, `use` | Brand + where it runs (ads, reels, web, presenter) | Ask only if unknown and it matters |
| `identity.age` | Exact number | 30 (band 25–35); 44 if they ask for "mature/senior" (band 40–50) |
| `identity.gender`, `heritage` | e.g. "Colombian", "Mediterranean (southern Spain)", "Nigerian-British" | From the client's market |
| `identity.look` | "good-looking but real, not plastic; natural asymmetry" | as written |
| `identity.body` | height in `5'6" (66 inches)` format · build · weight | Vary across the roster; use **curvy** or **average** at least as often as slim |
| `identity.face` | Shape, cheekbones, nose, lips, jaw (5–8 words each) | Derived from heritage, never "perfect" |
| `identity.eyes` / `brows` | Iris colour with ring detail, shape · brow shape and density | — |
| `identity.hair` | Colour root → ends, texture, length, styling, flyaways | — |
| `identity.skin` | Tone + undertone · marks (freckle pattern, beauty mark) · **2–3 real imperfections** (faint acne mark, capillaries beside the nostril, undereye shadows, expression lines for 40–50) | Always fill imperfections |
| `identity.signature_detail` | The one memorable thing (small gold hoops, a scar through the left brow, a gap tooth) | Always fill |
| `identity.makeup` | What is and isn't applied | "minimal: balm, mascara upper lashes only" |
| `identity.hands_nails` | Matches age and job | "short natural nails, sheer nude" |
| `identity.personality` | 3 words (drives expression and pose) | — |
| `wardrobe.default_look` | Garments in **named materials** (cream ribbed knit top, navy wool blazer) | From the brand world |
| `wardrobe.anchors` | **2–3 things in every frame** (a colour, an accessory, a prop) | Signature detail + 1 colour + 1 accessory |
| `palette` | 4–6 HEX for the whole look (skin, hair, wardrobe, accent) | Build from the wardrobe and brand |
| `world.*` | Setting, background, light (source, direction, Kelvin, fill), camera (body, lens, aperture, grain), grade | Template defaults: grey studio, window light upper camera-left 5200 K, Canon R5 85 mm f/2.0, light grain |
| `voice` | `none` / `real-read` / `tts-preset` / `cloned-with-consent` | `none` until a video needs one |
| `locks.identity_line` | Built by you (see below) | — |
| `locks.negatives` | Only drifts you have **seen** in QC | empty |
| `rights.origin` | `original` or `real-person-with-consent` (+ `consent_file`) | `original` |

## From one sentence to a bible

User: *"Make a warm Colombian woman for NOVA med-spa ads, late 30s."*

1. **Read** what was said: heritage Colombian · female · age 37 (late 30s → **37 is outside the bands** → use 35 or 40 and say so) · client NOVA · use: med-spa ads.
2. **Fill** the rest with defaults that fit the brand: curvy-average build, warm medium skin with olive undertone, faint melasma on the cheekbones and a small scar on the chin, long dark wavy hair, small gold hoops (signature + anchor), cream ribbed knit (anchor colour #F2E6DA), clinic-white world, 5200 K window light.
3. **Ask** at most 4 questions, recommended option first, only when the answer changes the output:
   - Age: 35 (Recommended) / 40
   - Vibe: Warm and approachable / Clinical expert / Glam
   - First deliverables: Hero + sheets only / + 6 ad photos / + a 10 s talking clip
4. **Write** `avatar.json` (`studio.py new --name … --client … --bible draft.json`) and show a 6-line card (name · age · heritage · build · signature · palette).

## The identity line (`locks.identity_line`)

This line is pasted at the start of **every** follow-up prompt. It has the name, 3 key traits and the anchors:

```
Use @Image1 as the single source of truth for VALERIA: same face, same long dark wavy hair, same warm olive skin with the faint melasma on the cheekbones, same small gold hoop earrings, same cream ribbed knit top.
```

When the face is not visible (macro, back, POV, silhouette), use the visible-only form:

```
Using @Image1 as reference: [only what is visible, e.g. her hands with short natural sheer-nude nails and the cream ribbed knit cuff].
```

## History

Append one line per meaningful change, for example:
`"2026-10-10 · hero chosen = 002 (most natural) · sheets 3-panel + 5-view built"`.
Changes to identity fields after the hero exists are **breaking**. Warn the user that the sheets and Soul ID must be rebuilt.
