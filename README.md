# Avatar Studio

**An AI avatar and content studio for agencies, inside Claude.** Say what you need in one sentence. Avatar Studio plans it,
quotes the credits, generates hyper-real avatars, product photos, videos and montages with Higgsfield, checks every result,
saves the finished files to your Google Drive, and accounts every credit and minute to a client project.

Made by **YucaProject**. Version 1.2.0.

## What it does

- **Creates** original, consistent AI characters (hero, identity sheets, Soul ID), model + product photos with exact labels,
  talking clips, multi-angle sets, carousels, reels and client approval PDFs.
- **Quality mode:** Test (cheap models) or Final (best model per role, 2K–4K / 1080p, upscale), with automatic fallback
  when your Higgsfield plan gates a model.
- **Checks** every output with a vision QC agent (face, product label, hands, skin, text) and learns your team's taste from
  your picks and 👍/👎.
- **Analyzes** any Instagram, TikTok, X, YouTube, Pinterest or Figma link and turns it into a reusable recipe.
- **Runs the agency side:** clients and projects (`NOVA-001`), automatic time tracking, the real cost of every run, budgets,
  cost reports for any period, estimates with margin, standard production packs, client delivery packs with the IPTC
  "AI-generated" label embedded, usage rights and a weekly digest.
- **Console:** an offline HTML dashboard in your team folder, plus an optional live console artifact.

## Requirements

- The Claude desktop app (Code tab) or Claude Code, with Python 3.
- A Higgsfield account (the plugin uses the Higgsfield CLI and the Higgsfield MCP connector with **your** login).
- Google Drive for desktop (recommended) for the shared team folder.

## Install

- **Claude app or claude.ai:** Customize › Plugins › browse the directory, or Add marketplace `MrIgnacio2025/avatar-studio`.
- **Claude Code:** `/plugin marketplace add MrIgnacio2025/avatar-studio`, then `/plugin install avatar-studio@avatar-studio-plugins`.

Then open the Code tab and write **"Set up Avatar Studio"**. Claude installs what is missing and asks only for clicks
(Allow, Authorize) and the team folder.

## Use

> "New client: Nova Skin, code NOVA. New project: November launch, due 20 Nov, budget 200 credits."
> "Create a 32-year-old Mediterranean woman holding the Nova SPF 50 tube to camera. 4 photos for Instagram ads."
> "Analyze this TikTok and make one like it for NOVA."
> "Prepare the delivery for NOVA-001." · "How much did NOVA cost in October?"

Claude never spends credits without showing the quote and getting your OK, and never deletes files.

## House rules built in

Adults only (25–35 or 40–50), original characters, no celebrities or strangers' faces, real people only with written
consent, only the client's own product and logo, AI content labelled.

## Privacy

See [PRIVACY.md](PRIVACY.md). In short: everything stays in your own folder and accounts; YucaProject collects nothing.

## License

Free to install and use; see [LICENSE](LICENSE).
