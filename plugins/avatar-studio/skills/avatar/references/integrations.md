# Integrations: use every paid tool the team has, for the job it does best

At the start of a job, check which connectors this session has (look at the tool list). Use a connector only for the part it does best; Higgsfield stays the generator. If a needed connector is missing or "needs auth", say so in one line and continue with the local fallback.

| Tool (team has it) | Use it for | How | Fallback |
|---|---|---|---|
| **Higgsfield** (annual, credits) | All image and video generation, Soul ID, upscalers, product photoshoot, marketing-studio modes | CLI via `studio.py` ([engines.md](engines.md), [higgsfield-advanced.md](higgsfield-advanced.md)) | website through Chrome, or a manual prompt pack |
| **Figma** (annual) | **Editable deliverables**: carousels and ad variants with real text layers in brand fonts; client approval boards; brand kit pages | Figma connector. Load the `figma-use` skill before `use_figma`. Start with `create_new_file` (or the brand's file), `upload_assets` for our images, one frame per format (1080×1350, 1080×1920, 1920×1080) and text as layers. Share the file link. | `studio.py carousel` / `card` (flat JPGs) |
| **Figma links** (any seat) | ANALYZE a design someone shares | `get_screenshot` + `get_design_context` | ask for a PNG export |
| **Gamma** | Client presentations: "here is the campaign", with the approved images and short copy | Gamma connector `generate` (deck) with our image URLs or a text outline. Export a PDF with `export_gamma` | `studio.py approval-pdf` |
| **21st video** | Reels with animated captions, titles and brand motion on top of our clips | `video_create_project` (9:16), `video_upload_asset`, `add_media_scene` per clip, `captions` from the script, `brand` colours and fonts, `video_export` | `studio.py reel` / `split` (no captions) |
| **Claude in Chrome** | Posts behind a login (IG carousels) for ANALYZE; the Higgsfield website for unlimited-plan models | One tab. Never type passwords or payment details; the user logs in themselves. | ask the user for a screenshot or file |
| **Google Drive connector** | Reading the HOUSE RULES Doc, creating Google Docs (guides, reports) | `search_files` / `read_file_content` / `create_file` (HTML → Doc) | local `HOUSE_RULES.md` cache |
| **Adobe for creativity** (if connected) | Batch retouch, resizing for placements, quick-cut video | its skills (`adobe-retouch-portraits`, `adobe-resize-photos-and-videos`, `adobe-edit-quick-cut`) | `studio.py reformat` |

## Figma deliverable recipe (`MON-FIGMA-CAROUSEL`)

1. Inputs: the approved images (keepers), brand (palette, fonts from `brand.json`), copy per slide in the client's language, keyword.
2. One page per format. Frames at 1080×1350 (feed), 1080×1920 (story/reel cover) and 1920×1080 (web).
   - Image = fill layer.
   - Headline + 2 lines = text layers in the brand fonts.
   - CTA slide uses the brand colour.
   - "IMAGEN CREADA CON IA" / "AI VISUALIZATION" tag as a small text layer.
3. A/B variants: duplicate the frame and change **only** the headline layer (5 hooks: pain · benefit · number · question · proof).
4. Hand over the Figma link plus a PNG export of each frame in `04_montage/figma-export/`.

**Seat check:** creating or editing files needs a paid Figma seat (Full or Dev) on the connector's account. A **View** seat can only read; then fall back to `studio.py carousel` and tell the user to connect the paid account in claude.ai › Connectors.

## Gamma client deck recipe (`MON-GAMMA-DECK`)

8–10 cards:
1. Cover (brand + campaign)
2. Concept (one line)
3. Meet the avatar (hero + 3 traits)
4. Product
5. Hero images 1–3 (one per card)
6. Formats (4:5 / 9:16 / 16:9)
7. Next steps and costs
8. Approval

Images go in by URL: use the Higgsfield `result_urls` from the run sidecars. Keep the copy short, in the client's language.
