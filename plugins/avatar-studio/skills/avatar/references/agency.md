# Agency mode: clients, projects, time and money

The studio works for several clients, always the same way. Every generation, every minute of work and every delivery belongs to a **client project** (`NOVA-001`). That gives the team the cost of each project for any period, at a glance, without anyone filling in a timesheet.

Everything lives in the team folder, one file per record (no Drive sync conflicts):

```
Agency/
├── SETTINGS.json          currency · credit_value (€ per credit) · hourly_rate · idle_minutes · drive_ids
├── RATECARD.json          our prices / hours per deliverable (overrides templates/ratecard.json)
├── Clients/<id>.json      name · code (used in project ids) · brands · contact
├── Projects/<ID>.json     status · due · fee / monthly_fee · budget_credits · deliverables · rights · history
├── Time/<user>.jsonl      time entries (automatic sessions + manual)
├── Reports/ Estimates/    generated HTML + CSV
└── PROJECTS.csv TIME.csv RIGHTS.csv   flat views for Sheets / Excel
Requests (from the console)/   briefs sent from the console (Done/ keeps the handled ones)
Deliveries/<CLIENT>/<ID_name>/ client-ready packs
Outputs/_console/avatar-studio-console.json + "Avatar Studio Console.html"
```

## First time (once per team, not per person)

Ask in one AskUserQuestion round, only what is missing (`studio.py agency` lists `missing`):
1. **Higgsfield plan price and credits per year** → `agency --plan-price 1188 --plan-credits 60000` (stores € per credit). Without it, reports show credits but no money.
2. **Internal cost of one hour** (optional) → `agency --set hourly_rate=35`.
3. Prices per deliverable are optional; only if they want client estimates: `ratecard --price photo=60 --price video5=120`.

Never invent these numbers. If the user doesn't know, leave them unset and say what the report will lack.

## Every job

1. **Which project?** At the brief, find the client (`client-list`) and its open projects (`project-list --client X`).
   - One open project that obviously fits → use it and say so in the plan card.
   - Otherwise ask one AskUserQuestion: the open projects + "New project". For a new one: `project-new --client X --name "…" [--due] [--fee] [--budget-credits] [--pack <id>]`. It becomes the active project.
   - New client → `client-add --name "…" [--code ABC]` (and `brand-new` for the Library if the brand is new too).
2. **Clock in:** `track start --project <ID>`. Active time is measured from the commands you run; gaps longer than `idle_minutes` count as that cap only, so a forgotten timer never inflates the numbers.
3. **Produce** as usual. `run` tags every generation with the active project, prices it with a free live quote, records the credits the engine reports and the generation time, and blocks:
   - a run whose avatar belongs to another client than the active project (multi-client guard);
   - an identical generation that already exists (reuse it; `--again` only if the user wants a new take);
   - a run over the project's credit budget (ask; then `--over-budget-ok`). At 80 % the plan card says so.
4. **Revisions:** an edit of an existing result passes `--parent <run>` → v2, v3… (`lineage --run R` shows the chain). Client feedback that sends work back: `project-set --revision "<their words>"` (counts revision rounds).
5. **Deliver:** `deliver --project <ID> [--formats 4:5,9:16,16:9,1:1] [--zip] [--final]` → `Deliveries/<CLIENT>/<ID_name>/` with files renamed `CLIENT_NNN_avatar_shot_vN`, every format, `MANIFEST.csv`, `README.txt`, and the **IPTC "AI-generated" marker** embedded in every image (Instagram/Facebook read it and show "AI info"). Then write `CAPTIONS.md` there (copy per asset, in the client's language). Tick deliverables with `project-set --done D2=3`.
6. **Clock out:** `track stop`. Add work done outside Claude (calls, briefings, client meetings) with `track add --minutes 30 --note "client call"`.
7. **Status:** `project-set --status review|approved|delivered|closed`. Usage rights when the client confirms them: `rights --project <ID> --usage "paid social" --territory ES --until 2027-10-31`.

The console data refreshes by itself after every run, QC, project change and timer stop.

## Questions about money and time

| They ask | You run | Then |
|---|---|---|
| "How much did NOVA cost in September?" | `report --client NOVA --month 2026-09` | 3–5 line answer + link to `report.html` |
| "Costs from 1 to 15 October for NOVA-001" | `report --project NOVA-001 --from 2026-10-01 --to 2026-10-15` | same |
| "What did we spend this month?" | `report` (month to date) | totals by client and project |
| "Which model gives us the most for our credits?" | `scoreboard [--client X]` | say how many graded runs back it |
| "How much should we charge for a launch pack?" | `estimate --client X --pack product-launch` | internal cost, price, margin; the client page if prices exist |
| "Where are we?" / Monday summary | `digest` | paste it; offer to schedule it weekly |
| "Do we already have a selfie of Lucía with the serum?" | `assets lucia selfie serum --verdict keep` | reuse before generating |

Cost = credits × € per credit + tracked hours × hourly rate. The report also shows **waste** (credits on dropped takes), **cost per keeper**, keep rate, revision rounds and margin against the fee. Say plainly when something is missing (no credit value, no hourly rate, runs made outside the CLI).

## Packs (the agency always works the same way)

`pack-list` shows the standard packs (`brand-character-kit`, `product-launch`, `monthly-content`, `ugc-ad-test`). A pack is a list of rate-card items plus the production order. Use it to: create a project with its deliverables (`project-new --pack`), estimate it (`estimate --pack`), and plan the work. Teams add their own as JSON in `Library/Packs/`.

## Batch work with a credit cap

For many generations (a 30-day pack): write the run arguments to a JSON list, `queue add --name oct-batch --spec items.json --project NOVA-002`, then `queue run --name oct-batch --dry-run` gives the total quote. Show it, get a clear yes **with the cap**, then `queue run --name oct-batch --max-credits <approved>`. It runs one by one, prices each item before spending and stops at the cap. Results stay in the queue file; re-running skips what is done.

## The console

`console` rewrites `Outputs/_console/avatar-studio-console.json` and the offline page `Avatar Studio Console.html` (team folder root; double-click on Mac or Windows). The live version is an Artifact that reads the same JSON through each viewer's Google Drive connector: overview, projects board, new request, teach, ask, costs report.

- **Requests from the console** land in `Requests (from the console)/`. At the start of a session (Step 0) run `requests`; if any are pending, tell the user in one line and offer to process them. Each is a brief: plan card → OK → produce → `request-done --file "<name>" --status done --note "…"` (moves it to `Done/`, never deletes).
- **Rules from the console** land in the Library Inbox as `RULE … .txt` and are ingested like any inbox item.
- If the console can't find Drive folders by name, store their ids once: `agency --drive-id inbox=<id> --drive-id requests=<id>` (ids from the Drive connector's `search_files`).

## Weekly digest

`digest` writes `Agency/Reports/DIGEST_<date>.md`: spend and hours by project, due dates in the next 7 days, budget alerts, rights expiring, requests waiting, recipes proven. If the user wants it every Monday, create a scheduled task in the Claude app that runs it and shows the result (only when they ask).
