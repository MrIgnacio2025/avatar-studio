# Engines

All four engines use the same bible, recipes, prompts and QC. Only how the pixels get made changes. The choice is stored in the config (`studio.py setup --engine …`). Switch whenever the user asks, e.g. "use the website, it's on the unlimited plan".

| Engine | Use when | Spends |
|---|---|---|
| `cli` (default) | Claude Code on the user's computer, CLI logged in | Higgsfield plan credits (quote first) |
| `mcp` | claude.ai or Claude Desktop chat with the Higgsfield connector | plan credits |
| `chrome` | The user wants the **website's unlimited-plan models** (a common team rule) | unlimited-plan models: no extra credits |
| `manual` | No access, or a teammate without Claude Code | 0. The user generates and Claude organises and checks |

## cli: Higgsfield CLI (`@higgsfield/cli`)

**One-time setup** (the user runs it; it opens a browser for login):

```
npm i -g @higgsfield/cli
higgsfield auth login
higgsfield workspace list
higgsfield workspace set <workspace_id>
```

**Then:**
- `studio.py doctor` should show `higgsfield_ready: true`.
- The binary is called `higgsfield` (alias `higgs`). **Never call plain `hf`**: on many machines that is the Hugging Face CLI. `studio.py` finds and verifies the right binary itself.

**Day to day (via studio.py):**
- `studio.py models` / `models --get <id>`: live model ids and their accepted params. Read them before using a param you haven't used this session.
- `studio.py cost --model <id> --prompt-file p.txt --param resolution=1k --image hero.png`: credits, spends nothing.
- `studio.py run … --dry-run`: shows the exact command and destination.
- `studio.py run …`: submits, waits, downloads into the avatar folder and logs. Pass `--cost <quoted>` so the log carries the spend.
- `studio.py soul …`: Soul ID training.

**Param names follow the CLI** (`--param aspect_ratio=4:5 --param resolution=2k`, `--param duration=5`, `--param mode=pro`, `--param sound=off`, `--param soul-id=<id>`). Media: `--image` (image references), `--start-image`, `--end-image`, `--video`, `--audio`. Local paths upload automatically.

Account balance: run `higgsfield account status` directly when the user asks how many credits are left.

## mcp: Higgsfield connector (claude.ai / Desktop)

1. Connector URL: `https://mcp.higgsfield.ai/mcp`, signed in with Higgsfield (OAuth).
2. List its tools, map them to roles (generate image, generate video, character / Soul ID, history) and use the same prompts.
3. Results come back as URLs. If a filesystem is available, file them with `studio.py import --engine mcp --url <url> …`. If not (claude.ai chat), give the user the links and the target folder path, and list the files with the names `studio.py` would use.

Large media can't be pushed through the Google Drive connector (base64 limits), so the filesystem route is preferred.

## chrome: Higgsfield website through Claude in Chrome

- One tab only: Chrome's "allow multiple downloads" permission resets in a new tab.
- Open higgsfield.ai, choose the model named in the plan (Image → Nano Banana Pro / Soul 2.0 / Seedream; Video → Kling 3.0 / Seedance 2.5 / Genjutsu), upload the references in the stated order, paste the prompt and set the ratio, resolution and count. Generate, then download.
- File the downloads with `studio.py import --engine chrome --files "<Downloads>/<file>" --model … --prompt-file …` (add `--move` to tidy Downloads).
- Never type credentials or payment details. If a login or paywall appears, stop and hand control to the user.

## manual: prompt pack

When nobody can generate right now, deliver a **prompt pack**: one `.txt` per shot in `<avatar>/_prompts/` and a checklist (model · refs in order · ratio · resolution · count). The user generates and drops the files in the shoot folder. Claude then runs `import`, QC and the contact sheet.

## Cost notes (from our research; always trust the live quote)

| Model | Cost |
|---|---|
| Kling 3.0 | ~30 credits per 15 s at 720p |
| Seedance 2.5 | ~30–120 credits per 10 s, depending on resolution |
| Genjutsu, 15 s | ~40 (480p) / 104 (720p) / 144 (1080p) credits |
| Construction-style 10 s at 1080p | ~90 credits |
| Omni | ~$0.15/s, max 10 s at 720p |
| fal, Seedance edit, 20 s | ~$5 (480p) / $9 (720p) / $27 (1080p) |

Budget 2–3 test runs per video shot, and always draft at the lowest resolution.
