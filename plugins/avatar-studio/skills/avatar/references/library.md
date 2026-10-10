# The Library: how Avatar Studio learns (no commands for the user)

The team teaches the plugin in three ways. **None of them needs a command.**

| The user… | You do |
|---|---|
| **Drops files** into `Library/Inbox (drop files here)`: docs, PDFs, screenshots, images of looks they like, a `.txt` with links | Ingest them at the start of the next request (below) |
| **Edits the Google Doc "HOUSE RULES — how we create"** (in `Library/`) in plain words | Read it at the start of every request |
| **Says it in chat**: "remember…", "from now on…", "for NOVA never…", "I like this one because…" | Write it to the right place right away, confirm in one line |

## Step 0 of EVERY request: load the library (silently, in about 10 seconds)

1. `studio.py library` → inbox items, house-rules cache, brands (rules, do-nots, products, avatars), recipes, references.
2. **House rules.** Read the Google Doc "HOUSE RULES — how we create" with the Google Drive connector (search the title, then `read_file_content`).
   - If it changed, save the text with `studio.py rules-cache --file <tmp.md>` so offline sessions get it too.
   - No connector: use `house_rules_cache` from step 1.
3. **Taste.** Read `Library/TASTE_PROFILE_<BRAND>.md` (and `TASTE_PROFILE.md`) for the brand in play. It says what the team keeps, rejects and says in its own words.
4. **Proven prompts.** Read `Library/Recipes/PROVEN_PROMPTS.md` and start from the proven prompt for a recipe instead of from scratch.
5. **Apply everything**, in this precedence: the user's words now > brand rules > house rules > taste profile > skill defaults.
   - When a rule changes the plan, say so in one short line ("Using NOVA rule: daylight only").
6. **Inbox.** If the inbox has items, ingest them **before** the user's request (below), unless the request is urgent. Then tell them in 1–3 lines what you learned.

## Ingesting an inbox item

| Item | What to do with it | Where it goes |
|---|---|---|
| Text / Google Doc / PDF with rules ("we like…", "never…") | Extract each rule as one plain line | House rules Doc and cache (general) or `brand-set --add-rule / --add-do-not` (one brand) |
| Image of a look, pose, light or set they like | Look at it. Describe in one line what to copy (light, lens, palette, pose, styling), **never the face** | `library-done --keep-in-references`, plus a reference line in house rules or brand rules |
| Product photo | Product-add for the right brand, with the exact label text read from the photo | `Library/Brands/<brand>/products/` |
| Logo / brand book | `brand-new` or `brand-set` (palette, fonts, tone), and copy the logo | `Library/Brands/<brand>/` |
| Link (IG, TikTok, X, YouTube, Pinterest, Figma) | Run the ANALYZE job ([analyze.md](analyze.md)) | `Library/Analyses/<date-name>/` + a recipe |
| A prompt that worked elsewhere | Tag its blocks ([prompt-system.md](prompt-system.md) §6), fill in what's missing | `recipe-add` (status: untested) |

Then always run `studio.py library-done --file "<item>" --learned "<one line>"`. It files the item under `Processed/` (never deleted) and writes `LIBRARY_LOG.md`.

**Conflicts:** if a new rule contradicts an existing one, don't pick silently. Ask once (AskUserQuestion: keep old / use new / brand-specific) and write the decision down.

## Learning from our own work (after every delivery)

- **Picks:** when the user chooses one option ("the 003"), run `pick --chosen <run> --rejected <runs> --reason "<their words>"`. If they gave no reason, ask in one short question what made it the one; that answer is the best signal you will get.
- **👍 / 👎:** any "I love this" or "this is wrong" → `rate --up/--down --note "<their words>"`.
- **Request log:** at the end of every job, `log-request` with the request, deliverables, outcome, the user's feedback and the credits spent.
- **Refresh:** run `taste --brand <brand>` and `learn` (recipes promoted to proven, PROVEN_PROMPTS.md rebuilt).
- **Lesson:** if the job taught something general (a model quirk, a prompt line that fixed a problem), add one line to "Learned from our work" in the HOUSE RULES Doc. Use the Drive connector to append if possible; otherwise add it to the cache and tell the user to paste it in. Keep it to one dated line.

## Folder map (team folder `Avatar Studio Team`)

```
Library/
├── Inbox (drop files here)/      ← anyone drops anything here
├── HOUSE RULES — how we create   ← Google Doc, plain words; HOUSE_RULES.md is the offline cache
├── TASTE_PROFILE_<BRAND>.md      ← auto: what we keep / reject / say
├── Brands/<brand>/brand.json · logo/ · products/<product>/product.json + images
├── Recipes/<id>.json · PROVEN_PROMPTS.md · proven-prompts.json
├── References/                   ← looks we like (style only, never identity)
├── Analyses/<date-name>/         ← deep analyses of links and files
├── Processed/YYYY-MM/            ← ingested inbox items (never deleted)
├── Packs/                        ← the team's own production packs (JSON)
└── LIBRARY_LOG.md                ← what was learned, when, from what
Outputs/   ← avatars, runs, RUN_LOG.csv, AVATAR_REGISTRY.csv, REQUESTS.jsonl, PREFERENCES.jsonl, BUDGETS.json, _console/
Agency/    ← clients, projects, time, settings, rate card, reports (see agency.md)
Requests (from the console)/ · Deliveries/ · Avatar Studio Console.html · AVATAR_STUDIO_TEAM.json
```

Rules sent from the console arrive in the Inbox as `RULE <date> <brand> <ALWAYS|NEVER|LESSON|REFERENCE>.txt`. Ingest them like any text item.
