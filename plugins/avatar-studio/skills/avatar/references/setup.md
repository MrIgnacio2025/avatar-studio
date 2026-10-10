# First run: Claude sets everything up (the user never types a command)

Triggers:
- "Set up Avatar Studio" / "Configura Avatar Studio"
- the first request on a new computer
- `doctor` reporting anything missing

Before starting, say in the user's language:

> I'll install what's needed. You'll only click **Allow** when I ask to run something, **Authorize** in a Higgsfield browser tab, and (on a Mac) **Install** if a developer-tools window appears.

1. **Python.** Try `python3 --version`, then `python --version`.
   - On a Mac with no Python, macOS shows an "install command line developer tools" window. The user clicks **Install**; wait, then retry.
   - Use whichever command works for every `studio.py` call.
2. **Check:** run `studio.py doctor`.
3. **Python libraries:** `<python> -m pip install --user pillow imageio-ffmpeg yt-dlp`. Add `faster-whisper` only if they want local speech-to-text.
4. **Higgsfield CLI** (if `higgsfield_bin` is null):
   - **macOS/Linux:** `curl -fsSL https://raw.githubusercontent.com/higgsfield-ai/cli/main/install.sh | sh`. This is the official installer and needs no Node.
   - **Windows:** `npm i -g @higgsfield/cli`. If `npm` is missing, ask the user to install Node.js LTS from nodejs.org with the default clicks, then retry.
   - Never call plain `hf`; it may be Hugging Face. `studio.py` finds and verifies the right binary.
5. **Log in:**
   - Run `higgsfield auth login` in the background.
   - Tell the user: "a Higgsfield tab just opened in your browser; click **Authorize**".
   - Wait for "Successfully authenticated".
6. **Workspace:**
   - Run `higgsfield workspace list --json`.
   - Ask with AskUserQuestion, showing each workspace's plan and credits, and recommend the paid one (the team's annual plan).
   - Run `higgsfield workspace set <id>`.
   - If only a `free` workspace exists, warn that it has 10 credits, no Seedream 5 Pro and no premium video; the team account must invite them.
7. **Team folder:**
   - Run `studio.py find-team`. It finds the folder that carries `AVATAR_STUDIO_TEAM.json`, wherever it sits in Drive.
   - Nothing found: ask for the folder name and run `studio.py find-folder "<name>"`.
   - Then `studio.py setup --team-root "<path>" --user "<name>" --engine cli`. Setup also creates `Agency/`, `Requests (from the console)/`, `Deliveries/` and `Library/Packs/` if they are missing (never overwrites).
   - If the team folder is shared with them but not visible, ask them to open Drive in the browser, right-click the folder in **Shared with me** → **Organize › Add shortcut** → **My Drive**, wait a minute, and retry. If there is no team folder yet, ask where to create one (inside Google Drive for desktop so teammates get it), create it and continue.
   - On a Mac the path starts with `~/Library/CloudStorage/GoogleDrive-…`.
8. **Connectors check:**
   - Google Drive is needed to read the HOUSE RULES Doc.
   - Figma (paid seat) gives editable deliverables.
   - Gamma and 21st are optional.
   - If one is missing, tell them where to turn it on: claude.ai › Customize › Connectors.
9. **Money basics (once per team):** run `studio.py agency`. If `missing` lists `credit_value` or `hourly_rate` and nobody set them yet, ask (one AskUserQuestion, "skip" allowed) what the Higgsfield plan costs per year and how many credits it gives, and the internal cost of one hour. Store with `agency --plan-price … --plan-credits …` and `agency --set hourly_rate=…`. Never guess them. See [agency.md](agency.md).
10. **Console:** run `studio.py console`, then tell them: "Your console is `Avatar Studio Console.html` in the team folder (double-click it). The live one is the link the team shares."
11. **Done:** "Ready. Ask for an avatar, a photo, a video, a costs report, or paste a link to analyze."

If the CLI can't be installed, use the `manual` engine: you write the prompts, the user generates on higgsfield.ai, drops the files in the Inbox, and you import them.
