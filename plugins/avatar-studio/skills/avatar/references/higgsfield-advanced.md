# Higgsfield advanced: get the full value of the annual plan

Sources:
- the official `higgsfield-ai/skills` repo (v0.13, read 2026-10-10)
- the CLI `higgsfield 1.1.26` (`--help`, `model get`, `preset list`)
- the Higgsfield help center
- Google's Nano Banana guide, the fal and Kling guides for Kling 3.0, Luma's Seedance guide and Runware's Seedream guide

Things marked **unverified** need one cheap test first; log the result in RUN_LOG.

## 1 · Model routing (which id for which job)

| Job | Model id | Settings to always pass | Notes |
|---|---|---|---|
| Hero options of a new person (UGC, editorial, lifestyle) | `text2image_soul_v2` | `--param quality=2k --param aspect_ratio=3:4` | 0.12 cr. Max **1** image reference. A **style** via `--param style_id=<uuid>` from `higgsfield preset list soul-v2` (33 styles, e.g. "Nature light", "Old smartphone", "Subtle flash", "Digital camera", "Warm vivid film"). `style_id` combines with `soul-id` but **not** with an image reference. `--param seed=N` gives reproducible variants. |
| Cinematic still of a person | `soul_cinematic` | `quality=2k` | Also takes a `--soul-id` trained with `--soul-cinematic` |
| Places with no people | `soul_location` | | |
| Multi-reference stills, exact text and labels | `nano_banana_pro` (**`nano_banana_2` is an alias of Nano Banana Pro**, not NB2) | `--param resolution=2k` (4k for finals), `aspect_ratio` | Up to 14 refs. Iterate at 1k, then 2k/4k. If 4k looks soft, render lower and upscale |
| Character sheets, a face from reference photos, face edits on a real photo, angle packs | `seedream_v5_pro` (**paid plan**) | `--param resolution=2k` | Up to 10 refs, `remove_bg`, `is_inpaint`. Iterate at 1.5k |
| Cheap multi-ref (free-plan fallback) | `seedream_5_0_flash` | `resolution=1k`/`2k` | 0.5 cr. Small text can garble (QF-11) |
| Design / text-heavy images | `gpt_image_2_5` | **`--param quality=high --param resolution=2k`** (the defaults are `low` and `1k`!) | up to 16 refs, `background=transparent` |
| Cheapest drafts | `z_image`, `nano_banana_2_lite` | | Drafts only |
| Video, default | `seedance_2_5` | `--param resolution=720p` (draft) → `1080p`. `--param draft=true` for cheap drafts (15 vs 35 cr for 5 s at 720p) | 4–30 s. Modes `t2v` (no media) / `omni_reference` (start and end frames, refs) / `video_edit` / `video_extension`. Up to 30 images. `generate_audio` is on by default. **Not included in Starter or Basic plans** |
| Video, image→video with dialogue | `kling3_0` | `--param mode=pro` (12.5 cr / 5 s), `sound=on/off`, `--start-image`, `--end-image` | 3–15 s. Drafts on `kling3_0_turbo`. Multi-shot: `kling_o3_image_reference` with `multi_shots=true` and `multi_prompt=@shots.json` |
| 4K video | `seedance_2_0` | | |
| Motion transfer (dance or gesture onto the avatar) | `generate workflow kling3_0_motion_control --image avatar.png --video ref.mp4 --mode pro` | | Reference: hands visible, plain background, **no cuts** |
| One detail edit on video | `gemini_omni_flash_1_1` | ≤10 s | |

Check the live schema with `studio.py models --get <id>` before first use each session. Docs and the schema sometimes disagree.

### Test vs Final tiers (what `studio.py tier` and `run --role … --quality …` use)

| Role | 🧪 Test | ⭐ Final | Final fallback if the plan gates it |
|---|---|---|---|
| `hero` | `text2image_soul_v2` quality 1.5k, 3:4, best-of-4 | `text2image_soul_v2` quality 2k, 3:4 (+ Soul ID) → upscale | — |
| `product` | `nano_banana_pro` 1k, 4:5 | `nano_banana_pro` 4k, 4:5 | — |
| `angle` | `seedream_5_0_flash` 1k, best-of-3 | `seedream_v5_pro` 2k → upscale | `nano_banana_pro` 2k → `seedream_5_0_flash` 2k |
| `edit` | `seedream_5_0_flash` 1k | `seedream_v5_pro` 2k | `nano_banana_pro` 2k |
| `text` | `gpt_image_2_5` medium, 1k | `gpt_image_2_5` high, 2k | — |
| `i2v` | `kling3_0_turbo` 720p, 5 s | `kling3_0` mode pro, 5 s, sound on | — |
| `video` | `seedance_2_5` 480p | `seedance_2_5` 1080p → video upscale | `seedance_2_0` 1080p, bitrate high |
| `upscale` | — | `bytedance_image_upscale` 4k | (alt `topaz_image`) |
| `video_upscale` | — | `bytedance_video_upscale` aigc, 4k | (alt `topaz_video`) |

Edit the table in `scripts/studio.py` (`QUALITY_TIERS`) when a test proves a better model; keep this table in sync.

## 2 · Identity at the top level

- **Soul ID** (paid plan):
  - Train with 15–20 sharp photos of at least 1024 px: varied angles (front, ¾ left and right, slightly up and down), lighting and expressions, at least **one full-body shot**, no sunglasses, hats, group shots or occlusion.
  - For invented characters, generate the portraits first, then train.
  - `--soul-cinematic` when the avatar is mainly for video.
  - Training takes 15–45 min.
  - Expect "the same person, not a pixel-identical face".
- **Identity-lock block** (from the official thumbnail skill; paste it whenever a face reference is attached):
  ```
  IMAGE REFERENCES: image 1 = <NAME> face reference; image 2 = <product> (absolute source of truth).
  <NAME>: the person from image 1. IDENTITY LOCK: reproduce this exact person with a photographic identity match: same bone structure, eye shape, nose, lips, jawline, skin tone, hairline and hair texture. Do not beautify, average or restyle the face. Expression: <…>.
  ```
- **Edit instead of re-rolling** (paid): `seedream_v5_pro --image <job_id> --param resolution=2k` with `Change ONLY <x>. Keep identity, pose, light and everything else EXACTLY unchanged, pixel-faithful.` Reuse **job ids** as inputs (`--image <job_id>`) instead of downloading and re-uploading. Fallback: `seedream_v4_5 --param quality=high`.
- **Multi-angle from one image** (unverified): `nano_banana_2_shots --image hero.png`. Use it for contact sheets and Soul training seeds.

## 3 · Products: use Higgsfield's prompt enhancer, never raw GPT

`higgsfield product-photoshoot create --mode <mode> --prompt "<short intent>" --image <product.png> [--image <avatar>] --count 3 --aspect_ratio 4:5 --brand_context "<brand tone + palette>" --product_context "<exact label text, size, material>"`

| Mode | Use for |
|---|---|
| `product_shot` | Studio or catalog shot |
| `lifestyle_scene` | Product in a real setting |
| **`closeup_product_with_person`** | Hands or a face applying or holding the product (our SPF case) |
| `moodboard_pin` | 2:3 Pinterest pin |
| `hero_banner` | Wide web or email header |
| `social_carousel` | 3–10 slides with a locked visual system |
| `ad_creative_pack` | Set of static ad variants |
| `virtual_model_tryout` | Product worn by an AI model |
| `conceptual_product` | Splash, levitation, CGI |
| `restyle` | Existing image, new aesthetic or season |

- `--enhance-only` returns the enhanced prompts **without spending**. Show them in the plan.
- The command waits on its own. File the URLs with `studio.py import --url … --engine cli --model product-photoshoot`.
- **Amazon-style cards:** `higgsfield marketplace-cards create --scope main|product-images|aplus|full-set --image product.png --product_context … --brand_context …`.

## 4 · Ads with UGC and avatars (Marketing Studio)

- `generate create marketing_studio_video --mode ugc|ugc_how_to|ugc_unboxing|product_showcase|product_review|tv_spot|virtual_try_on|ugc_virtual_try_on --product_ids @products.json --avatars @avatars.json [--hook_id … --setting_id …]`
- **Products** come from a URL (`higgsfield ms products fetch --url <shop url> --wait`) or from images (`ms products create`).
- **Avatars:** register ours as a custom avatar with `ms avatars create --name <NAME> --image <upload_id>`, then pass `[{"id":"…","type":"custom"}]`.
- **Hooks matter more than mode:** test 4 hooks × 1 mode before 1 hook × 4 modes (`ms hooks list --search …`).
- Preset libraries: `higgsfield preset list marketing-studio-v2 --type product_shots_people|ads|poster|ugc_v2|hypermotion …`. End-to-end use through the CLI is **unverified**; test once.
- **Virality check before delivery:** `generate create brain_activity --video final.mp4 --wait`. Report the hook peak second and the weak spots, and iterate if the hook is weak. It is an estimate, not a guarantee.

## 5 · Finishing (only on keepers)

| Need | Command |
|---|---|
| Image upscale | `bytedance_image_upscale --image X --param resolution=4k` (simplest), or `topaz_image --image X --param variant="High Fidelity V2" --param face_enhancement=true` (`Text Refine` for packaging text) |
| Video upscale and smoothing | `bytedance_video_upscale --video X --param preset=aigc --param resolution=4k`, `topaz_video`, `fps_boost`, `video_deflicker` |
| Cutouts and extensions | `image_background_remover`, `outpaint --image X --param aspect_ratio=9:16` (re-crop with new pixels), `generate workflow reframe --video … --aspect-ratio 9:16` |
| Relight to match a scene | `nano_banana_2_relight` (the light-source codes are **unverified**) |
| Skin realism | Prompt-side: "matte, pore-level skin". `nano_banana_2_skin_enhancer` needs a `preset_id` with no known source (**unverified**) |

## 6 · Prompt rules from the official guides

1. Write a narrative, not keyword tags. Start with a verb. Name the materials and the camera hardware.
2. Keep prompts **under ~200 tokens** for most models. Long prompts distort. Our 8-section hero is the exception; still keep every section tight.
3. Image→image and image→video: describe **what changes**, not the input again.
4. Positive phrasing ("tack sharp", not "no blur"). Keep only short negatives for drifts you have seen.
5. Seedance: bind every file with `@Image1` / `@Video1` / `@Audio1` and say what NOT to copy. Use one action and one camera move per beat, and timecoded beats for 10–15 s.
6. Kling: label shots, define subjects early and identically, and describe the action **before** the dialogue. Speaker format `Name (tone): "…"`. Use "Immediately," between speakers.
7. Text: quote the exact words and name the font style. For anything precise, overlay it as a layer (`studio.py card`, Figma), not in the generation.
8. Change one variable per iteration. **Two identical failures mean you must change the prompt or the parameters.** Never resubmit a job that is still running; rejoin it with `higgsfield generate wait <id> --timeout 30m`.
9. Errors:
   - `nsfw` / `ip_detected` → a real person, a trademark or sexual content in the prompt.
   - 429 → back off.
   - Captcha page → wait 30 s.
   - `Unknown params` → run `model get`.
