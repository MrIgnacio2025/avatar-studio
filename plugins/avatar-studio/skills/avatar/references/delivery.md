# Delivery: folders, names, logs

## Where files go

The default is the team folder chosen at setup, written through **Google Drive for desktop** so files appear in Drive within seconds.
- Windows: `G:\My Drive\…\<team folder>`
- macOS: `~/Library/CloudStorage/GoogleDrive-<account>/…`

A request can name another folder ("save it in the NOVA folder"). Resolve it with `studio.py find-folder "<name>"`, then pass `new --root <path>` for that job.

```
Avatar Studio Team/
├── avatar-studio-yucaproject.zip · INSTALL GUIDE (PDF) · HANDBOOK · Avatar Studio Console.html
├── Library/        knowledge (see library.md)
├── Agency/         clients · projects · time · settings · rate card · reports (see agency.md)
├── Requests (from the console)/   briefs waiting · Done/
├── Deliveries/<CLIENT>/<ID_name>/ client packs: renamed masters · formats/ · MANIFEST.csv · README.txt · CAPTIONS.md · .zip
├── Outputs/
│   ├── AVATAR_REGISTRY.csv · RUN_LOG.csv · REQUESTS.jsonl · PREFERENCES.jsonl · BUDGETS.json · _console/ · _queue/
│   └── <avatar-slug>/
│       ├── avatar.json            the bible
│       ├── 01_identity/           hero candidates · sheets · product packshots · _contact-sheet.jpg
│       ├── 02_photos/<shoot>/     NNN-<shot>-<model>.png … + _contact-sheet.jpg
│       ├── 03_video/<shoot>/      NNN-<shot>-<model>.mp4
│       ├── 04_montage/<name>/     carousels · reels · formats · approval PDF · figma-export
│       ├── _prompts/              prompt .txt files
│       └── _runs/                 R-….json (prompt, model, params, refs, urls, files, cost, QC, rating)
└── _plugin-source/   the plugin code (don't edit by hand)
```

- **Names** are made by `studio.py`: `NNN-<shot>-<model>[-k].<ext>` (`-v2` for revisions). Client packs use `CLIENT_NNN_avatar_shot_vN.<ext>` (made by `deliver`). Don't rename files by hand.
- **AI label:** `deliver` embeds the IPTC DigitalSourceType `trainedAlgorithmicMedia` (the "AI-generated" marker that Instagram and Facebook read) in every JPEG/PNG, without re-encoding, and a comment in MP4s.
- **The source of truth** is the `_runs/*.json` files and `avatar.json`. The CSVs are views rebuilt automatically, so teammates' work merges as Drive syncs.
- **Never delete.** Dropped takes keep `verdict=drop`. If something really must go, rename it `DELETE — <what>` (house rule).

## End-of-job summary (always, max 5 lines)

1. What was made, and which recipes.
2. Folder + contact sheet: what to open first.
3. Credits quoted vs spent; the project's cost so far and budget left.
4. QC: keeps, fixes, drops (one-line reasons). Anything to check by eye or ear (lip-sync, audio).
5. Next best step, offered as a choice (formats / approval PDF / Figma / deck / video).
