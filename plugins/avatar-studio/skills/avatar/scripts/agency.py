"""Avatar Studio · agency layer (loaded by studio.py).

Clients → projects → time, credits and money, for a multi-client agency that always works the same way:
clients and projects with IDs (NOVA-001), automatic time tracking, real cost per run (credits and €),
period reports, rate card + estimates, standard production packs, delivery packs with AI labels and
usage rights, a request queue fed by the console, weekly digests, a model scoreboard, asset search,
lineage and an unattended batch queue with a credit cap.

Storage is plain files in the team's Google Drive folder, one file per record where two people could
write at once (no sync conflicts):

    Agency/SETTINGS.json · RATECARD.json · Clients/<id>.json · Projects/<ID>.json · Time/<user>.jsonl
    Agency/Reports/ · Agency/Estimates/ · PROJECTS.csv · TIME.csv · RIGHTS.csv (views for Sheets)
    Requests (from the console)/ · Deliveries/<CLIENT>/<PROJECT>/ · Outputs/_queue/
    Outputs/_console/avatar-studio-console.json + "Avatar Studio Console.html" (team root)

Every command prints one JSON object, like the rest of studio.py.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

S = None  # the studio module, injected by register()

PROJECT_STATUSES = ("brief", "production", "review", "approved", "delivered", "closed", "on_hold", "cancelled")
OPEN_STATUSES = ("brief", "production", "review", "approved")
PROJECT_TYPES = ("campaign", "retainer", "pitch", "internal")
DEFAULT_SETTINGS = {
    "currency": "EUR",
    "credit_value": None,      # € per Higgsfield credit = plan price / plan credits (set once)
    "hourly_rate": None,       # internal cost of one hour of team time
    "idle_minutes": 20,        # gaps longer than this between actions don't count as work time
    "markup": None,            # suggested price = cost × markup when the rate card has no price
    "budget_warn_pct": 80,
    "drive_ids": {},           # Drive folder ids the console uses (inbox, requests, outputs)
}
REQUESTS_DIR = "Requests (from the console)"
CONSOLE_JSON = "avatar-studio-console.json"
CONSOLE_HTML = "Avatar Studio Console.html"
TEAM_MARKER = "AVATAR_STUDIO_TEAM.json"
IPTC_AI = "http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia"


# --------------------------------------------------------------------------- paths + small helpers

def team_root(cfg: dict | None = None) -> Path:
    cfg = cfg if cfg is not None else S.load_config()
    if cfg.get("team_root"):
        return Path(cfg["team_root"])
    if cfg.get("output_root"):
        return Path(cfg["output_root"]).parent
    S.fail("Team folder not set. Run: studio.py setup --team-root \"<team folder>\"")


def agency_root(cfg: dict | None = None) -> Path:
    cfg = cfg if cfg is not None else S.load_config()
    return Path(cfg["agency_root"]) if cfg.get("agency_root") else team_root(cfg) / "Agency"


def today() -> dt.date:
    return dt.date.today()


def parse_date(s: str | None) -> dt.date | None:
    if not s:
        return None
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except ValueError:
        S.fail(f"Bad date '{s}': use YYYY-MM-DD")


def day_of(stamp: str) -> str:
    return str(stamp or "")[:10]


def num(v, default=0.0) -> float:
    try:
        return float(v) if v not in (None, "") else default
    except (TypeError, ValueError):
        return default


def r2(v):
    return None if v is None else round(v, 2)


def kv_pairs(items: list[str] | None) -> dict:
    res = {}
    for item in items or []:
        if "=" not in item:
            S.fail(f"Expected key=value, got: {item}")
        k, v = item.split("=", 1)
        try:
            v = json.loads(v)
        except json.JSONDecodeError:
            pass
        res[k.strip()] = v
    return res


def user_name(cfg: dict) -> str:
    return cfg.get("user") or os.environ.get("USERNAME") or os.environ.get("USER") or "someone"


# --------------------------------------------------------------------------- settings

def settings(cfg: dict | None = None) -> dict:
    cfg = cfg if cfg is not None else S.load_config()
    path = agency_root(cfg) / "SETTINGS.json"
    data = S.read_json(path) if path.exists() else {}
    return {**DEFAULT_SETTINGS, **data}


def cmd_agency(a):
    """Show or change the agency settings (currency, € per credit, hourly rate, idle cap)."""
    cfg = S.load_config()
    path = agency_root(cfg) / "SETTINGS.json"
    st = settings(cfg)
    changed = kv_pairs(a.set)
    if a.plan_price is not None and a.plan_credits:
        changed["credit_value"] = round(a.plan_price / a.plan_credits, 5)
        changed["credit_value_note"] = f"{a.plan_price:g} {st['currency']} / {a.plan_credits:g} credits ({today().isoformat()})"
    for k, v in kv_pairs(a.drive_id).items():
        st.setdefault("drive_ids", {})[k] = v
        changed["drive_ids"] = st["drive_ids"]
    if changed:
        st.update(changed)
        S.write_json(path, {k: v for k, v in st.items()})
        refresh_console(cfg)
    missing = [k for k in ("credit_value", "hourly_rate") if st.get(k) in (None, "")]
    S.out({"ok": True, "settings": st, "path": str(path), "changed": list(changed),
           "missing": missing,
           "hint": ("Set the money basics once: agency --plan-price <annual price> --plan-credits <credits per year> "
                    "and agency --set hourly_rate=<internal € per hour>") if missing else None})


# --------------------------------------------------------------------------- clients

def clients_dir(cfg) -> Path:
    return agency_root(cfg) / "Clients"


def load_clients(cfg) -> list[dict]:
    d = clients_dir(cfg)
    return [S.read_json(p) for p in sorted(d.glob("*.json"))] if d.exists() else []


def find_client(name: str, cfg, required=True) -> dict | None:
    key = (name or "").strip().lower()
    for c in load_clients(cfg):
        if key in (c["id"], c["name"].lower(), c.get("code", "").lower()) or key in [b.lower() for b in c.get("brands", [])]:
            return c
    if required:
        S.fail(f"Client not found: {name}", clients=[c["name"] for c in load_clients(cfg)],
               hint="Create it with: client-add --name <NAME>")
    return None


def client_code(name: str) -> str:
    code = re.sub(r"[^A-Z0-9]", "", S.slugify(name).upper())
    return (code or "CLIENT")[:8]


def cmd_client_add(a):
    cfg = S.load_config()
    if find_client(a.name, cfg, required=False) and not a.force:
        S.fail(f"Client already exists: {a.name}")
    cid = S.slugify(a.name)
    brands = [b.strip() for b in (a.brand or [a.name]) if b.strip()]
    client = {"id": cid, "name": a.name, "code": (a.code or client_code(a.name)).upper(), "brands": brands,
              "contact": a.contact or "", "language": a.language or "", "notes": a.notes or "",
              "status": "active", "rate_card": {}, "created": S.now_iso(), "created_by": user_name(cfg)}
    S.write_json(clients_dir(cfg) / f"{cid}.json", client)
    refresh_console(cfg)
    S.out({"ok": True, "client": client,
           "next": "Create the first project: project-new --client " + client["code"] + " --name \"…\""})


def cmd_client_list(a):
    cfg = S.load_config()
    projects = load_projects(cfg)
    rows = []
    for c in load_clients(cfg):
        mine = [p for p in projects if p["client"] == c["id"]]
        rows.append({**c, "projects_open": sum(p["status"] in OPEN_STATUSES for p in mine), "projects_total": len(mine)})
    S.out({"ok": True, "clients": rows})


def cmd_client_set(a):
    cfg = S.load_config()
    c = find_client(a.client, cfg)
    for k, v in kv_pairs(a.set).items():
        if k in ("id", "created"):
            continue
        c[k] = v
    c["updated"] = S.now_iso()
    S.write_json(clients_dir(cfg) / f"{c['id']}.json", c)
    refresh_console(cfg)
    S.out({"ok": True, "client": c})


# --------------------------------------------------------------------------- projects

def projects_dir(cfg) -> Path:
    return agency_root(cfg) / "Projects"


def load_projects(cfg) -> list[dict]:
    d = projects_dir(cfg)
    return [S.read_json(p) for p in sorted(d.glob("*.json"))] if d.exists() else []


def get_project(pid: str, cfg, required=True) -> dict | None:
    key = (pid or "").strip().upper()
    for p in load_projects(cfg):
        if p["id"].upper() == key or S.slugify(p["name"]) == S.slugify(pid or ""):
            return p
    if required:
        S.fail(f"Project not found: {pid}", projects=[p["id"] for p in load_projects(cfg)])
    return None


def save_project(p: dict, cfg):
    p["updated"] = S.now_iso()
    S.write_json(projects_dir(cfg) / f"{p['id']}.json", p)


def add_history(p: dict, cfg, event: str, note: str = ""):
    p.setdefault("history", []).append({"date": S.now_iso(), "user": user_name(cfg), "event": event, "note": note})


def load_packs(cfg) -> dict:
    packs = {}
    for folder in (S.SKILL_DIR / "templates" / "packs", Path(S.team_path("library_root", cfg)) / "Packs"
                   if cfg.get("team_root") or cfg.get("library_root") else None):
        if folder and folder.exists():
            for f in sorted(folder.glob("*.json")):
                try:
                    pk = S.read_json(f)
                    pk["file"] = str(f)
                    packs[pk["id"]] = pk
                except (json.JSONDecodeError, KeyError):
                    continue
    return packs


def deliverables_from(items: list[str] | None, pack: dict | None) -> list[dict]:
    res = []
    for d in (pack or {}).get("deliverables", []):
        res.append({"item": d["item"], "label": d.get("label", d["item"]), "qty": d.get("qty", 1), "done": 0})
    for text in items or []:
        m = re.match(r"^\s*(\d+)\s*[x×]?\s*(.+)$", text)
        qty, label = (int(m.group(1)), m.group(2).strip()) if m else (1, text.strip())
        res.append({"item": S.slugify(label), "label": label, "qty": qty, "done": 0})
    for k, d in enumerate(res, start=1):
        d["id"] = f"D{k}"
    return res


def cmd_project_new(a):
    cfg = S.load_config()
    c = find_client(a.client, cfg)
    existing = [p for p in load_projects(cfg) if p["client"] == c["id"]]
    seq = max([int(re.sub(r"\D", "", p["id"].split("-")[-1]) or 0) for p in existing] + [0]) + 1
    pid = f"{c['code']}-{seq:03d}"
    pack = None
    if a.pack:
        pack = load_packs(cfg).get(a.pack)
        if not pack:
            S.fail(f"Pack not found: {a.pack}", packs=list(load_packs(cfg)))
    p = {"id": pid, "client": c["id"], "client_name": c["name"], "name": a.name, "type": a.type,
         "status": "brief", "owner": a.owner or user_name(cfg), "created": S.now_iso(),
         "due": a.due or "", "fee": a.fee, "monthly_fee": a.monthly_fee, "budget_credits": a.budget_credits,
         "quality": a.quality or "", "pack": a.pack or "", "avatars": [x for x in (a.avatar or []) if x],
         "deliverables": deliverables_from(a.deliverable, pack), "brief": a.brief or "",
         "rights": {}, "revision_rounds": 0, "history": []}
    add_history(p, cfg, "created", a.brief or "")
    save_project(p, cfg)
    if not a.no_use:
        cfg["active_project"] = pid
        S.save_config(cfg)
    refresh_console(cfg)
    S.out({"ok": True, "project": p, "active": not a.no_use,
           "next": "Every run, time entry and delivery is now tagged with " + pid})


def runs_for_project(pid: str, records: list[dict]) -> list[dict]:
    return [r for r in records if (r.get("project") or "").upper() == pid.upper()]


def project_totals(p: dict, records: list[dict], time_rows: list[dict], st: dict) -> dict:
    runs = runs_for_project(p["id"], records)
    tm = [t for t in time_rows if (t.get("project") or "").upper() == p["id"].upper()]
    m = metrics(runs, tm, st)
    if p.get("budget_credits"):
        m["budget_credits"] = p["budget_credits"]
        m["budget_pct"] = round(100 * m["credits"] / float(p["budget_credits"]), 1) if float(p["budget_credits"]) else None
    if p.get("fee") not in (None, ""):
        m["fee"] = float(p["fee"])
        if m.get("cost") is not None:
            m["margin"] = r2(m["fee"] - m["cost"])
            m["margin_pct"] = round(100 * m["margin"] / m["fee"], 1) if m["fee"] else None
    dl = p.get("deliverables") or []
    if dl:
        m["deliverables_done"] = sum(min(d.get("done", 0), d.get("qty", 1)) for d in dl)
        m["deliverables_total"] = sum(d.get("qty", 1) for d in dl)
    if p.get("due") and p["status"] in OPEN_STATUSES:
        m["days_left"] = (parse_date(p["due"]) - today()).days
    return m


def cmd_project_list(a):
    cfg = S.load_config()
    st = settings(cfg)
    records, time_rows = all_runs(cfg), load_time(cfg)
    rows = []
    for p in load_projects(cfg):
        if a.client and p["client"] != find_client(a.client, cfg)["id"]:
            continue
        if a.status and p["status"] != a.status:
            continue
        if not a.all and not a.status and p["status"] not in OPEN_STATUSES:
            continue
        rows.append({k: p.get(k) for k in ("id", "name", "client_name", "status", "type", "owner", "due", "fee")}
                    | {"totals": project_totals(p, records, time_rows, st)})
    S.out({"ok": True, "active_project": cfg.get("active_project"), "projects": rows})


def cmd_project_show(a):
    cfg = S.load_config()
    p = get_project(a.project or cfg.get("active_project"), cfg)
    st = settings(cfg)
    records, time_rows = all_runs(cfg), load_time(cfg)
    runs = runs_for_project(p["id"], records)
    S.out({"ok": True, "project": p, "totals": project_totals(p, records, time_rows, st),
           "recent_runs": [compact_run(r) for r in sorted(runs, key=lambda r: r.get("date", ""))[-15:]],
           "time": [t for t in time_rows if (t.get("project") or "") == p["id"]][-15:]})


def cmd_project_set(a):
    cfg = S.load_config()
    p = get_project(a.project or cfg.get("active_project"), cfg)
    notes = []
    if a.status:
        if a.status not in PROJECT_STATUSES:
            S.fail(f"Unknown status {a.status}", statuses=PROJECT_STATUSES)
        old = p["status"]
        p["status"] = a.status
        if a.status == "delivered":
            p["delivered"] = S.now_iso()
        add_history(p, cfg, f"status {old} → {a.status}", a.note or "")
        notes.append(f"status → {a.status}")
    for k, v in kv_pairs(a.set).items():
        if k in ("id", "client", "created", "history"):
            continue
        p[k] = v
        notes.append(f"{k} set")
    for item in a.done or []:  # D2=3 or D2 (= all done)
        did, _, val = item.partition("=")
        for d in p.get("deliverables", []):
            if d["id"].upper() == did.upper():
                d["done"] = int(val) if val else d.get("qty", 1)
                notes.append(f"{d['id']} {d['done']}/{d['qty']}")
    for text in a.add_deliverable or []:
        new = deliverables_from([text], None)[0]
        new["id"] = f"D{len(p.get('deliverables', [])) + 1}"
        p.setdefault("deliverables", []).append(new)
        notes.append(f"added {new['id']}")
    if a.revision:
        p["revision_rounds"] = int(p.get("revision_rounds") or 0) + 1
        add_history(p, cfg, f"client revision round {p['revision_rounds']}", a.revision)
        notes.append(f"revision round {p['revision_rounds']}")
    if a.avatar:
        p["avatars"] = sorted(set((p.get("avatars") or []) + a.avatar))
    if a.note and not a.status:
        add_history(p, cfg, "note", a.note)
    save_project(p, cfg)
    refresh_console(cfg)
    S.out({"ok": True, "project": p["id"], "changes": notes, "status": p["status"]})


def cmd_project_use(a):
    cfg = S.load_config()
    if a.project.lower() in ("none", "off", "-"):
        cfg.pop("active_project", None)
        S.save_config(cfg)
        S.out({"ok": True, "active_project": None})
    p = get_project(a.project, cfg)
    cfg["active_project"] = p["id"]
    S.save_config(cfg)
    S.out({"ok": True, "active_project": p["id"], "name": p["name"], "client": p["client_name"]})


def cmd_project_assign(a):
    """Tag runs that have no project (or all runs of an avatar) with a project. Fixes forgotten tags."""
    cfg = S.load_config()
    p = get_project(a.project, cfg)
    root = S.output_root(cfg)
    d0, d1 = (a.date_from or "0000"), (a.date_to or "9999")
    changed = []
    for f in sorted(root.glob("*/_runs/*.json")):
        r = S.read_json(f)
        if a.avatar and r.get("avatar") != a.avatar:
            continue
        if r.get("project") and not a.retag:
            continue
        if not (d0 <= day_of(r.get("date")) <= d1):
            continue
        r["project"] = p["id"]
        S.write_json(f, r)
        changed.append(r["run_id"])
    if a.avatar:
        p["avatars"] = sorted(set((p.get("avatars") or []) + [a.avatar]))
        save_project(p, cfg)
    S.rebuild_views(root)
    S.out({"ok": True, "project": p["id"], "tagged": len(changed), "runs": changed})


# --------------------------------------------------------------------------- time tracking

def timer_path() -> Path:
    return S.CONFIG_PATH.parent / "timer.json"


def load_time(cfg) -> list[dict]:
    d = agency_root(cfg) / "Time"
    rows = []
    if d.exists():
        for f in sorted(d.glob("*.jsonl")):
            rows += S.read_jsonl(f)
    return sorted(rows, key=lambda t: t.get("start") or t.get("date") or "")


def heartbeat(a=None):
    """Called before every studio.py command: active time = sum of gaps between actions, each capped."""
    path = timer_path()
    if not path.exists():
        return
    try:
        t = json.loads(path.read_text(encoding="utf-8"))
        cap = int(t.get("idle_minutes") or 20) * 60
        now = dt.datetime.now().timestamp()
        t["active_seconds"] = int(t.get("active_seconds", 0) + min(max(now - t.get("last", now), 0), cap))
        t["last"] = now
        t["actions"] = int(t.get("actions", 0)) + 1
        path.write_text(json.dumps(t), encoding="utf-8")
    except (OSError, ValueError):
        pass


def close_timer(cfg, note: str = "") -> dict | None:
    path = timer_path()
    if not path.exists():
        return None
    t = json.loads(path.read_text(encoding="utf-8"))
    minutes = max(1, round(t.get("active_seconds", 0) / 60)) if t.get("actions", 0) else 0
    entry = {"id": "T-" + dt.datetime.now().strftime("%Y%m%d-%H%M%S"), "user": t.get("user") or user_name(cfg),
             "project": t.get("project", ""), "client": t.get("client", ""),
             "date": day_of(t.get("start")), "start": t.get("start"), "end": S.now_iso(),
             "minutes": minutes, "kind": "session", "actions": t.get("actions", 0),
             "note": " · ".join(x for x in (t.get("note"), note) if x)}
    path.unlink()
    if minutes:
        S.append_jsonl(agency_root(cfg) / "Time" / f"{S.slugify(entry['user'])}.jsonl", entry)
    return entry


def cmd_track(a):
    cfg = S.load_config()
    st = settings(cfg)
    path = timer_path()
    if a.action == "start":
        closed = close_timer(cfg, "auto-closed by a new start") if path.exists() else None
        p = get_project(a.project or cfg.get("active_project"), cfg)
        now = dt.datetime.now()
        t = {"project": p["id"], "client": p["client"], "user": user_name(cfg), "start": S.now_iso(),
             "last": now.timestamp(), "active_seconds": 0, "actions": 1, "note": a.note or "",
             "idle_minutes": st.get("idle_minutes", 20)}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(t), encoding="utf-8")
        cfg["active_project"] = p["id"]
        S.save_config(cfg)
        if p["status"] == "brief":
            p["status"] = "production"
            add_history(p, cfg, "status brief → production", "timer started")
            save_project(p, cfg)
        S.out({"ok": True, "timer": "running", "project": p["id"], "previous": closed,
               "how": f"Counts active time only: gaps over {t['idle_minutes']} min between actions are capped."})
    if a.action == "stop":
        entry = close_timer(cfg, a.note or "")
        refresh_console(cfg)
        S.out({"ok": True, "stopped": entry is not None, "entry": entry})
    if a.action == "status":
        if not path.exists():
            S.out({"ok": True, "timer": "stopped", "active_project": cfg.get("active_project")})
        t = json.loads(path.read_text(encoding="utf-8"))
        S.out({"ok": True, "timer": "running", "project": t["project"], "since": t["start"],
               "active_minutes": round(t.get("active_seconds", 0) / 60), "actions": t.get("actions", 0)})
    if a.action == "add":
        p = get_project(a.project or cfg.get("active_project"), cfg)
        if not a.minutes:
            S.fail("Pass --minutes N (and --note what it was)")
        d = parse_date(a.date) or today()
        entry = {"id": "T-" + dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "-m", "user": a.user or user_name(cfg),
                 "project": p["id"], "client": p["client"], "date": d.isoformat(), "start": d.isoformat(),
                 "end": "", "minutes": int(a.minutes), "kind": "manual", "note": a.note or ""}
        S.append_jsonl(agency_root(cfg) / "Time" / f"{S.slugify(entry['user'])}.jsonl", entry)
        refresh_console(cfg)
        S.out({"ok": True, "entry": entry})
    if a.action == "list":
        d0, d1, label = period_of(a)
        rows = [t for t in load_time(cfg) if d0 <= t.get("date", "") <= d1
                and (not a.project or t.get("project", "").upper() == a.project.upper())]
        S.out({"ok": True, "period": label, "entries": rows,
               "hours": round(sum(num(t.get("minutes")) for t in rows) / 60, 2)})


# --------------------------------------------------------------------------- money: metrics, reports

def all_runs(cfg) -> list[dict]:
    try:
        return S.all_records(S.output_root(cfg))
    except SystemExit:
        return []


def run_kind(r: dict) -> str:
    files = r.get("files") or []
    if any(str(f).lower().endswith(S.VIDEO_EXT) for f in files):
        return "video"
    if any(str(f).lower().endswith(S.IMAGE_EXT) for f in files):
        return "image"
    return "other"


def metrics(runs: list[dict], time_rows: list[dict], st: dict) -> dict:
    cv, hr = st.get("credit_value"), st.get("hourly_rate")
    credits = sum(num(r.get("cost_credits")) for r in runs)
    graded = [r for r in runs if r.get("verdict") in ("keep", "fix", "drop")]
    keeps = [r for r in graded if r.get("verdict") == "keep"]
    waste = sum(num(r.get("cost_credits")) for r in runs if r.get("verdict") == "drop" or r.get("user_rating") == "down")
    eur_credits = None
    if cv not in (None, "") or any(r.get("credit_value") for r in runs):
        eur_credits = sum(num(r.get("cost_credits")) * num(r.get("credit_value") or cv) for r in runs)
    minutes = sum(num(t.get("minutes")) for t in time_rows)
    eur_time = minutes / 60 * float(hr) if hr not in (None, "") else None
    parts = [x for x in (eur_credits, eur_time) if x is not None]
    cost = sum(parts) if parts else None
    m = {"runs": len(runs), "outputs": sum(len(r.get("files") or []) for r in runs),
         "images": sum(run_kind(r) == "image" for r in runs), "videos": sum(run_kind(r) == "video" for r in runs),
         "graded": len(graded), "keeps": len(keeps),
         "keep_rate": round(len(keeps) / len(graded), 2) if graded else None,
         "credits": r2(credits), "credits_waste": r2(waste),
         "waste_pct": round(100 * waste / credits, 1) if credits else None,
         "credits_eur": r2(eur_credits), "hours": round(minutes / 60, 2), "time_eur": r2(eur_time),
         "cost": r2(cost), "gen_minutes": round(sum(num(r.get("gen_seconds")) for r in runs) / 60, 1),
         "cost_per_keep": r2(cost / len(keeps)) if cost is not None and keeps else None,
         "credits_per_keep": r2(credits / len(keeps)) if keeps else None}
    return m


def period_of(a) -> tuple[str, str, str]:
    t = today()
    if getattr(a, "month", None):
        y, mth = map(int, a.month.split("-"))
        d0 = dt.date(y, mth, 1)
        d1 = (dt.date(y + (mth == 12), mth % 12 + 1, 1) - dt.timedelta(days=1))
        return d0.isoformat(), d1.isoformat(), a.month
    if getattr(a, "date_from", None) or getattr(a, "date_to", None):
        d0 = parse_date(a.date_from) or dt.date(2000, 1, 1)
        d1 = parse_date(a.date_to) or t
        return d0.isoformat(), d1.isoformat(), f"{d0.isoformat()} → {d1.isoformat()}"
    if getattr(a, "days", None):
        d0 = t - dt.timedelta(days=int(a.days) - 1)
        return d0.isoformat(), t.isoformat(), f"last {a.days} days"
    if getattr(a, "all_time", False):
        return "0000-00-00", "9999-12-31", "all time"
    d0 = t.replace(day=1)
    return d0.isoformat(), t.isoformat(), t.strftime("%Y-%m") + " (month to date)"


def summarize(cfg, d0: str, d1: str, client: str | None = None, project: str | None = None) -> dict:
    st = settings(cfg)
    projects = {p["id"]: p for p in load_projects(cfg)}
    clients = {c["id"]: c for c in load_clients(cfg)}
    cid = find_client(client, cfg)["id"] if client else None
    records = all_runs(cfg)
    time_all = load_time(cfg)

    def client_of(row):
        pj = projects.get((row.get("project") or "").upper())
        if pj:
            return pj["client"]
        c = (row.get("client") or "").lower()
        hit = [x for x in clients.values() if c and (c in (x["id"], x["name"].lower()) or c in [b.lower() for b in x.get("brands", [])])]
        return hit[0]["id"] if hit else (S.slugify(c) if c else "-")

    def keep(row, date_key):
        if not (d0 <= day_of(row.get(date_key)) <= d1):
            return False
        if cid and client_of(row) != cid:
            return False
        if project and (row.get("project") or "").upper() != project.upper():
            return False
        return True

    runs = [r for r in records if keep(r, "date")]
    time_rows = [t for t in time_all if keep(t, "date")]

    def group(key_fn_run, key_fn_time):
        keys = sorted({key_fn_run(r) for r in runs} | {key_fn_time(t) for t in time_rows})
        res = []
        for k in keys:
            res.append({"key": k, **metrics([r for r in runs if key_fn_run(r) == k],
                                            [t for t in time_rows if key_fn_time(t) == k], st)})
        return res

    by_project = group(lambda r: (r.get("project") or "(no project)").upper(),
                       lambda t: (t.get("project") or "(no project)").upper())
    for row in by_project:
        pj = projects.get(row["key"])
        if pj:
            tot = project_totals(pj, records, time_all, st)
            row.update({"name": pj["name"], "client": clients.get(pj["client"], {}).get("name", pj["client"]),
                        "status": pj["status"], "due": pj.get("due", ""), "fee": pj.get("fee"),
                        "monthly_fee": pj.get("monthly_fee"), "to_date_cost": tot.get("cost"),
                        "to_date_credits": tot.get("credits"), "margin_to_date": tot.get("margin"),
                        "budget_pct": tot.get("budget_pct"), "revision_rounds": pj.get("revision_rounds", 0)})
            if pj.get("monthly_fee"):
                days = (parse_date(d1) - parse_date(d0)).days + 1 if d0 > "0000-00-00" else 30
                row["period_income"] = r2(float(pj["monthly_fee"]) * days / 30.44)
                if row.get("cost") is not None:
                    row["period_margin"] = r2(row["period_income"] - row["cost"])
    by_client = group(client_of, client_of)
    for row in by_client:
        row["name"] = clients.get(row["key"], {}).get("name", row["key"])
    by_user = group(lambda r: r.get("user") or "-", lambda t: t.get("user") or "-")
    by_model = []
    for k in sorted({r.get("model") or "-" for r in runs}):
        mine = [r for r in runs if (r.get("model") or "-") == k]
        by_model.append({"key": k, "roles": sorted({r.get("role") for r in mine if r.get("role")}), **metrics(mine, [], st)})
    by_day = []
    for k in sorted({day_of(r.get("date")) for r in runs} | {t.get("date") for t in time_rows}):
        by_day.append({"key": k, **metrics([r for r in runs if day_of(r.get("date")) == k],
                                           [t for t in time_rows if t.get("date") == k], st)})
    missing = []
    if st.get("credit_value") in (None, ""):
        missing.append("credit_value (€ per credit) not set: credits are not converted to money")
    if st.get("hourly_rate") in (None, ""):
        missing.append("hourly_rate not set: hours are not converted to money")
    unpriced = sum(1 for r in runs if r.get("cost_credits") in (None, "") and r.get("verdict") != "error")
    if unpriced:
        missing.append(f"{unpriced} runs without a recorded credit cost (made outside the CLI or before v1.2)")
    return {"period": {"from": d0, "to": d1}, "filters": {"client": client, "project": project},
            "currency": st.get("currency", "EUR"), "credit_value": st.get("credit_value"),
            "hourly_rate": st.get("hourly_rate"), "totals": metrics(runs, time_rows, st),
            "by_project": by_project, "by_client": by_client, "by_user": by_user, "by_model": by_model,
            "by_day": by_day, "missing": missing, "_runs": runs, "_time": time_rows}


# --------------------------------------------------------------------------- HTML documents (reports, estimates)

DOC_CSS = """
:root{--ink:#1d2421;--muted:#66706b;--line:#e3e6e1;--bg:#fbfbf9;--accent:#2f4a3a;--good:#2e7d4f;--bad:#b3402e}
*{box-sizing:border-box}body{font:14px/1.5 -apple-system,Segoe UI,Inter,Arial,sans-serif;color:var(--ink);background:var(--bg);margin:0;padding:32px}
main{max-width:1100px;margin:0 auto;background:#fff;border:1px solid var(--line);border-radius:14px;padding:36px 40px}
h1{font-size:26px;margin:0 0 4px}h2{font-size:17px;margin:30px 0 10px;border-bottom:2px solid var(--accent);padding-bottom:4px}
.sub{color:var(--muted);margin-bottom:22px}.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.kpi{border:1px solid var(--line);border-radius:10px;padding:12px 14px}.kpi b{display:block;font-size:22px}.kpi span{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.04em}
table{width:100%;border-collapse:collapse;font-size:13px;margin-top:6px}th,td{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line)}
th{font-size:11px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted)}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
.neg{color:var(--bad)}.pos{color:var(--good)}.note{background:#fff7e6;border:1px solid #f1d9a6;border-radius:8px;padding:10px 12px;margin:14px 0;font-size:13px}
.foot{color:var(--muted);font-size:12px;margin-top:28px}@media print{body{padding:0;background:#fff}main{border:0;padding:0}}
"""


def money(v, cur="EUR") -> str:
    if v is None:
        return "—"
    sym = {"EUR": "€", "USD": "$", "GBP": "£"}.get(cur, cur + " ")
    return f"{v:,.2f} {sym}".replace(",", "X").replace(".", ",").replace("X", ".") if cur == "EUR" else f"{sym}{v:,.2f}"


def fmt(v, digits=2) -> str:
    if v is None or v == "":
        return "—"
    if isinstance(v, float):
        return f"{v:,.{digits}f}"
    return html.escape(str(v))


def html_doc(title: str, body: str) -> str:
    return (f"<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<title>{html.escape(title)}</title><style>{DOC_CSS}</style></head><body><main>{body}</main></body></html>")


def table(rows: list[dict], cols: list[tuple[str, str, str]], cur: str) -> str:
    """cols: (key, header, kind) where kind is '', 'n', 'eur', 'pct'."""
    head = "".join(f"<th class='{'n' if k2 else ''}'>{html.escape(h)}</th>" for _, h, k2 in cols)
    body = []
    for r in rows:
        cells = []
        for key, _, kind in cols:
            v = r.get(key)
            if kind == "eur":
                cls = "neg" if isinstance(v, (int, float)) and v < 0 and "margin" in key else ""
                cells.append(f"<td class='n {cls}'>{money(v, cur)}</td>")
            elif kind == "pct":
                cells.append(f"<td class=n>{'—' if v is None else f'{v:g} %'}</td>")
            elif kind == "n":
                cells.append(f"<td class=n>{fmt(v)}</td>")
            else:
                cells.append(f"<td>{fmt(v)}</td>")
        body.append("<tr>" + "".join(cells) + "</tr>")
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table>"


def report_html(s: dict, title: str, label: str) -> str:
    cur, t = s["currency"], s["totals"]
    kpis = [("Credits", fmt(t["credits"])), ("Credits €", money(t["credits_eur"], cur)), ("Hours", fmt(t["hours"])),
            ("Time €", money(t["time_eur"], cur)), ("Total cost", money(t["cost"], cur)), ("Outputs", fmt(t["outputs"])),
            ("Keep rate", "—" if t["keep_rate"] is None else f"{round(100 * t['keep_rate'])} %"),
            ("Waste", "—" if t["waste_pct"] is None else f"{t['waste_pct']} %"),
            ("Cost per keeper", money(t["cost_per_keep"], cur))]
    body = [f"<h1>{html.escape(title)}</h1><div class=sub>{html.escape(label)} · generated {S.now_iso()[:16].replace('T', ' ')}"
            f" · 1 credit = {s['credit_value'] if s['credit_value'] is not None else '—'} {cur} · 1 h = "
            f"{s['hourly_rate'] if s['hourly_rate'] is not None else '—'} {cur}</div>",
            "<div class=kpis>" + "".join(f"<div class=kpi><span>{k}</span><b>{v}</b></div>" for k, v in kpis) + "</div>"]
    for m in s["missing"]:
        body.append(f"<div class=note>⚠ {html.escape(m)}</div>")
    body.append("<h2>By project</h2>" + table(s["by_project"], [
        ("key", "Project", ""), ("name", "Name", ""), ("status", "Status", ""), ("credits", "Credits", "n"),
        ("hours", "Hours", "n"), ("cost", "Period cost", "eur"), ("to_date_cost", "Cost to date", "eur"),
        ("fee", "Fee", "eur"), ("margin_to_date", "Margin to date", "eur"), ("keeps", "Keepers", "n"),
        ("revision_rounds", "Rounds", "n")], cur))
    body.append("<h2>By client</h2>" + table(s["by_client"], [
        ("name", "Client", ""), ("runs", "Runs", "n"), ("credits", "Credits", "n"), ("credits_eur", "Credits €", "eur"),
        ("hours", "Hours", "n"), ("time_eur", "Time €", "eur"), ("cost", "Total", "eur")], cur))
    body.append("<h2>By person</h2>" + table(s["by_user"], [
        ("key", "Person", ""), ("runs", "Runs", "n"), ("credits", "Credits", "n"), ("hours", "Hours", "n"),
        ("cost", "Cost", "eur")], cur))
    body.append("<h2>Models (what our credits buy)</h2>" + table(s["by_model"], [
        ("key", "Model", ""), ("runs", "Runs", "n"), ("credits", "Credits", "n"), ("keep_rate", "Keep rate", "n"),
        ("credits_per_keep", "Credits / keeper", "n"), ("waste_pct", "Waste", "pct"), ("gen_minutes", "Gen min", "n")], cur))
    body.append("<h2>By day</h2>" + table(s["by_day"], [
        ("key", "Day", ""), ("runs", "Runs", "n"), ("credits", "Credits", "n"), ("hours", "Hours", "n"),
        ("cost", "Cost", "eur")], cur))
    body.append("<div class=foot>Avatar Studio · costs = credits × € per credit + tracked hours × hourly rate. "
                "Hours are active time (idle gaps capped) plus manual entries. Print this page to save it as PDF.</div>")
    return html_doc(title, "".join(body))


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None):
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or sorted({k for r in rows for k in r if not k.startswith("_")})
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v) for k, v in r.items()})


def cmd_report(a):
    cfg = S.load_config()
    d0, d1, label = period_of(a)
    s = summarize(cfg, d0, d1, a.client, a.project)
    who = (a.project or (find_client(a.client, cfg)["code"] if a.client else "ALL")).upper()
    span = "all-time" if d0.startswith("0000") else (f"{d0}_to-date" if d1.startswith("9999") else f"{d0}_{d1}")
    out_dir = Path(a.out_dir) if a.out_dir else agency_root(cfg) / "Reports" / who / span
    title = f"Avatar Studio report · {who}"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.html").write_text(report_html(s, title, label), encoding="utf-8")
    write_csv(out_dir / "summary-by-project.csv", s["by_project"])
    write_csv(out_dir / "runs.csv", [compact_run(r) for r in s["_runs"]])
    write_csv(out_dir / "time.csv", s["_time"])
    res = {k: v for k, v in s.items() if not k.startswith("_") and k != "by_day"}
    S.out({"ok": True, "label": label, **res, "files": {"html": str(out_dir / "report.html"),
           "by_project_csv": str(out_dir / "summary-by-project.csv"), "runs_csv": str(out_dir / "runs.csv"),
           "time_csv": str(out_dir / "time.csv")}})


def cmd_scoreboard(a):
    """Which model gives us keepers for the fewest credits, per role."""
    cfg = S.load_config()
    d0, d1, label = period_of(a) if (a.days or a.month or a.date_from or a.date_to) else ("0000", "9999", "all time")
    st = settings(cfg)
    runs = [r for r in all_runs(cfg) if d0 <= day_of(r.get("date")) <= d1
            and (not a.client or (r.get("client") or "").lower() == a.client.lower())]
    rows = []
    for key in sorted({(r.get("role") or "-", r.get("model") or "-") for r in runs}):
        mine = [r for r in runs if (r.get("role") or "-", r.get("model") or "-") == key]
        m = metrics(mine, [], st)
        rows.append({"role": key[0], "model": key[1], **{k: m[k] for k in ("runs", "graded", "keeps", "keep_rate",
                     "credits", "credits_per_keep", "waste_pct", "gen_minutes")}})
    best = {}
    for row in rows:
        if row["keeps"] and (row["role"] not in best or row["credits_per_keep"] < best[row["role"]]["credits_per_keep"]):
            best[row["role"]] = row
    S.out({"ok": True, "period": label, "scoreboard": rows,
           "best_value": {k: f"{v['model']} ({v['credits_per_keep']} cr per keeper, {v['keeps']}/{v['graded']} kept)"
                          for k, v in best.items()},
           "note": "Needs graded runs (qc / rate / pick). Few runs = weak evidence; say so."})


# --------------------------------------------------------------------------- rate card + estimates + packs

def ratecard(cfg) -> dict:
    path = agency_root(cfg) / "RATECARD.json"
    base = S.read_json(S.SKILL_DIR / "templates" / "ratecard.json")
    if path.exists():
        mine = S.read_json(path)
        for k, v in mine.get("items", {}).items():
            base["items"][k] = {**base["items"].get(k, {}), **v}
        base["currency"] = mine.get("currency", base.get("currency"))
    return base


def cmd_ratecard(a):
    cfg = S.load_config()
    path = agency_root(cfg) / "RATECARD.json"
    mine = S.read_json(path) if path.exists() else {"items": {}}
    changed = []
    for field, pairs in (("price", a.price), ("hours", a.hours)):
        for k, v in kv_pairs(pairs).items():
            mine.setdefault("items", {}).setdefault(k, {})[field] = v
            changed.append(f"{k}.{field}={v}")
    if changed:
        S.write_json(path, mine)
        refresh_console(cfg)
    rc = ratecard(cfg)
    S.out({"ok": True, "ratecard": rc, "changed": changed,
           "unpriced": [k for k, v in rc["items"].items() if v.get("price") in (None, "")]})


def cmd_pack_list(a):
    cfg = S.load_config()
    packs = load_packs(cfg)
    if a.id:
        if a.id not in packs:
            S.fail(f"Pack not found: {a.id}", packs=list(packs))
        S.out({"ok": True, "pack": packs[a.id]})
    S.out({"ok": True, "packs": [{"id": k, "title": v.get("title"), "for": v.get("for", ""),
                                  "deliverables": [f"{d.get('qty', 1)} × {d.get('label', d['item'])}" for d in v.get("deliverables", [])]}
                                 for k, v in packs.items()],
           "add_your_own": "Drop a JSON like templates/packs/*.json into Library/Packs/"})


def quote_role(role: str, mode: str, cache: dict, cfg) -> float | None:
    tier = (S.QUALITY_TIERS.get(role) or {}).get(mode)
    if not tier:
        return None
    key = json.dumps([tier["model"], tier["params"]], sort_keys=True)
    if key not in cache:
        cache[key] = S.try_quote(tier["model"], tier["params"], cfg)
    return cache[key]


def cmd_estimate(a):
    """Internal cost (credits + hours) vs the rate-card price for a pack or a list of items."""
    cfg = S.load_config()
    st = settings(cfg)
    rc = ratecard(cfg)
    cur = st.get("currency") or rc.get("currency", "EUR")
    wanted: list[tuple[str, int]] = []
    if a.pack:
        pk = load_packs(cfg).get(a.pack)
        if not pk:
            S.fail(f"Pack not found: {a.pack}", packs=list(load_packs(cfg)))
        wanted += [(d["item"], int(d.get("qty", 1))) for d in pk.get("deliverables", [])]
    for k, v in kv_pairs(a.items.split(",") if a.items else []).items():
        wanted.append((k, int(v)))
    if not wanted:
        S.fail("Pass --pack <id> or --items photo=6,video5=1", items=list(rc["items"]))
    cache, lines = {}, []
    cv, hr = st.get("credit_value"), st.get("hourly_rate")
    for item, qty in wanted:
        spec = rc["items"].get(item)
        if not spec:
            S.fail(f"Unknown rate-card item: {item}", items=list(rc["items"]))
        unit_credits, unknown = 0.0, []
        for step in spec.get("roles", []):
            mode = a.mode if a.mode and step.get("mode") != "test" else step.get("mode", a.mode or "final")
            if (S.QUALITY_TIERS.get(step["role"]) or {}).get(mode, 0) is None:
                continue  # finishing step (upscale) that only exists in final mode
            c = None if a.no_quote else quote_role(step["role"], mode, cache, cfg)
            if c is None:
                unknown.append(f"{step['role']}/{mode}")
            unit_credits += (c or 0) * int(step.get("count", 1))
        hours = num(spec.get("hours")) * qty
        credits = unit_credits * qty
        cost = None
        if cv not in (None, "") and hr not in (None, ""):
            cost = credits * float(cv) + hours * float(hr)
        price = num(spec.get("price"), None) * qty if spec.get("price") not in (None, "") else (
            cost * float(st["markup"]) if cost is not None and st.get("markup") else None)
        lines.append({"item": item, "label": spec.get("label", item), "qty": qty, "credits": r2(credits),
                      "hours": r2(hours), "cost": r2(cost), "price": r2(price),
                      "price_source": "rate card" if spec.get("price") not in (None, "") else ("markup" if price else None),
                      "margin": r2(price - cost) if price is not None and cost is not None else None,
                      "unquoted_steps": unknown})
    tot = {k: r2(sum(num(l[k]) for l in lines)) if all(l[k] is not None for l in lines) else None
           for k in ("credits", "hours", "cost", "price", "margin")}
    tot["credits"] = r2(sum(num(l["credits"]) for l in lines))
    res = {"ok": True, "client": a.client, "pack": a.pack, "mode": a.mode, "currency": cur, "lines": lines, "totals": tot,
           "missing": [m for m in ("credit_value" if cv in (None, "") else "", "hourly_rate" if hr in (None, "") else "") if m]}
    if a.client and tot.get("price") is not None and not a.internal_only:
        c = find_client(a.client, cfg)
        n = len(list((agency_root(cfg) / "Estimates").glob(f"{c['code']}_*.html"))) + 1
        path = agency_root(cfg) / "Estimates" / f"{c['code']}_{today().isoformat()}_{n:02d}.html"
        rows = "".join(f"<tr><td>{html.escape(l['label'])}</td><td class=n>{l['qty']}</td><td class=n>{money(l['price'], cur)}</td></tr>"
                       for l in lines)
        body = (f"<h1>Estimate · {html.escape(c['name'])}</h1><div class=sub>{today().isoformat()}"
                f"{' · ' + html.escape(a.title) if a.title else ''} · AI-generated visuals, labelled as AI on publication</div>"
                f"<table><thead><tr><th>Deliverable</th><th class=n>Qty</th><th class=n>Price</th></tr></thead><tbody>{rows}"
                f"<tr><td><b>Total (excl. taxes)</b></td><td></td><td class=n><b>{money(tot['price'], cur)}</b></td></tr></tbody></table>"
                f"<div class=foot>Includes test rounds, quality control and delivery in every format listed. "
                f"Valid 30 days.</div>")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(html_doc(f"Estimate {c['name']}", body), encoding="utf-8")
        res["client_estimate"] = str(path)
    S.out(res)


# --------------------------------------------------------------------------- assets, lineage, dedupe

def compact_run(r: dict) -> dict:
    return {"run_id": r.get("run_id"), "date": r.get("date"), "user": r.get("user"), "client": r.get("client"),
            "project": r.get("project", ""), "avatar": r.get("avatar"), "stage": r.get("stage"), "shoot": r.get("shoot"),
            "shot": r.get("shot"), "recipe": r.get("recipe"), "model": r.get("model"), "role": r.get("role", ""),
            "quality": r.get("quality", ""), "credits": r.get("cost_credits"), "cost_source": r.get("cost_source", ""),
            "verdict": r.get("verdict"), "rating": r.get("user_rating", ""), "files": r.get("files") or [],
            "gen_seconds": r.get("gen_seconds"), "parent": r.get("parent", ""), "version": r.get("version", 1),
            "credit_value": r.get("credit_value")}


def cmd_assets(a):
    cfg = S.load_config()
    root = S.output_root(cfg)
    terms = [t.lower() for t in a.terms or []]
    hits = []
    for r in S.all_records(root):
        if a.client and (r.get("client") or "").lower() != a.client.lower():
            continue
        if a.project and (r.get("project") or "").upper() != a.project.upper():
            continue
        if a.avatar and r.get("avatar") != a.avatar:
            continue
        if a.verdict and r.get("verdict") != a.verdict:
            continue
        if a.kind and run_kind(r) != a.kind:
            continue
        if not r.get("files"):
            continue
        blob = " ".join(str(r.get(k, "")) for k in ("shot", "shoot", "recipe", "prompt", "notes", "model", "avatar")).lower()
        if terms and not all(t in blob for t in terms):
            continue
        adir = root / r.get("avatar", "")
        hits.append({**compact_run(r), "paths": [str(adir / f) for f in r["files"]]})
    hits.sort(key=lambda h: h["date"] or "", reverse=True)
    res = {"ok": True, "matches": len(hits), "assets": hits[: a.limit]}
    if a.sheet and hits:
        imgs = [p for h in hits[: a.limit] for p in h["paths"] if p.lower().endswith(S.IMAGE_EXT) and Path(p).exists()]
        if imgs:
            tmp = Path(a.sheet).with_suffix("")
            tmp.mkdir(parents=True, exist_ok=True)
            for k, p in enumerate(imgs[:24], start=1):
                shutil.copy2(p, tmp / f"{k:02d}-{Path(p).name}")
            res["sheet_dir"] = str(tmp)
            res["tip"] = f"Make the contact sheet with: sheet --dir \"{tmp}\" --out \"{a.sheet}\""
    S.out(res)


def cmd_lineage(a):
    cfg = S.load_config()
    recs = {r["run_id"]: r for r in S.all_records(S.output_root(cfg))}
    if a.run not in recs:
        S.fail(f"Run not found: {a.run}")
    chain, cur = [], recs[a.run]
    while cur:
        chain.append(compact_run(cur))
        cur = recs.get(cur.get("parent") or "")
        if cur and cur["run_id"] in [c["run_id"] for c in chain]:
            break
    children = [compact_run(r) for r in recs.values() if r.get("parent") == a.run]
    S.out({"ok": True, "chain_newest_first": chain, "children": children})


def prompt_hash(model: str, prompt: str, params: dict, refs: list[str]) -> str:
    key = json.dumps([model, (prompt or "").strip(), {k: str(v) for k, v in sorted((params or {}).items())},
                      sorted(Path(x.split("=", 1)[-1]).name for x in refs or [])], ensure_ascii=False)
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


def find_duplicate(root: Path, h: str) -> dict | None:
    for r in S.all_records(root):
        if r.get("prompt_hash") == h and r.get("verdict") not in ("drop", "error") and r.get("files"):
            return r
    return None


# --------------------------------------------------------------------------- delivery packs (+ AI labels, rights)

def xmp_packet(desc: str, tool: str) -> bytes:
    x = (f'<?xpacket begin="﻿" id="W5M0MpCehiHzreSzNTczkc9d"?>'
         f'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
         f'<rdf:Description rdf:about="" xmlns:Iptc4xmpExt="http://iptc.org/std/Iptc4xmpExt/2008-02-29/" '
         f'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:xmp="http://ns.adobe.com/xap/1.0/" '
         f'Iptc4xmpExt:DigitalSourceType="{IPTC_AI}" xmp:CreatorTool="{html.escape(tool)}">'
         f'<dc:description><rdf:Alt><rdf:li xml:lang="x-default">{html.escape(desc)}</rdf:li></rdf:Alt></dc:description>'
         f'</rdf:Description></rdf:RDF></x:xmpmeta><?xpacket end="w"?>')
    return x.encode("utf-8")


def label_ai(path: Path, desc: str, tool: str) -> str:
    """Write the IPTC 'AI-generated' marker (DigitalSourceType = trainedAlgorithmicMedia) without re-encoding."""
    ext = path.suffix.lower()
    try:
        if ext in (".jpg", ".jpeg"):
            data = path.read_bytes()
            if data[:2] != b"\xff\xd8" or b"trainedAlgorithmicMedia" in data[:65536]:
                return "skipped"
            payload = b"http://ns.adobe.com/xap/1.0/\x00" + xmp_packet(desc, tool)
            seg = b"\xff\xe1" + (len(payload) + 2).to_bytes(2, "big") + payload
            path.write_bytes(data[:2] + seg + data[2:])
            return "xmp"
        if ext == ".png":
            from PIL import Image, PngImagePlugin
            im = Image.open(path)
            info = PngImagePlugin.PngInfo()
            for k, v in (im.info or {}).items():
                if isinstance(v, str) and k not in ("XML:com.adobe.xmp",):
                    info.add_text(k, v)
            info.add_itxt("XML:com.adobe.xmp", xmp_packet(desc, tool).decode("utf-8"))
            info.add_text("Description", desc)
            info.add_text("Software", tool)
            im.save(path, pnginfo=info)
            return "xmp"
        if ext in S.VIDEO_EXT:
            ff = S.ffmpeg_bin()
            if not ff:
                return "no-ffmpeg"
            tmp = path.with_name(path.stem + ".labelled" + ext)
            proc = subprocess.run([ff, "-y", "-loglevel", "error", "-i", str(path), "-map", "0", "-c", "copy",
                                   "-metadata", f"comment={desc}", "-metadata", f"description={desc}",
                                   "-metadata", f"encoder={tool}", str(tmp)], capture_output=True, text=True)
            if proc.returncode == 0 and tmp.exists():
                os.replace(tmp, path)
                return "metadata"
            return "ffmpeg-error"
    except Exception as exc:  # labelling must never break a delivery
        return f"error: {exc}"
    return "n/a"


def cmd_deliver(a):
    """Client-ready pack: approved files renamed to the agency convention, all formats, AI labels, manifest, zip."""
    cfg = S.load_config()
    p = get_project(a.project or cfg.get("active_project"), cfg)
    c = find_client(p["client"], cfg)
    root = S.output_root(cfg)
    records = runs_for_project(p["id"], S.all_records(root))
    if a.runs:
        wanted = {x.strip() for x in a.runs.split(",") if x.strip()}
        chosen = [r for r in S.all_records(root) if r["run_id"] in wanted]
    else:
        chosen = [r for r in records if r.get("verdict") == "keep" and r.get("user_rating") != "down"]
    chosen = [r for r in chosen if r.get("files")]
    if not chosen:
        S.fail("Nothing to deliver: no kept runs in this project (or pass --runs R1,R2)", project=p["id"])
    num_part = p["id"].split("-")[-1]
    dest = team_root(cfg) / "Deliveries" / c["code"] / f"{p['id']}_{S.slugify(p['name'])}"
    stamp = today().isoformat()
    if dest.exists() and any(dest.iterdir()) and not a.add:
        dest = dest.with_name(dest.name + f"_{stamp}")
    if a.dry_run:
        S.out({"ok": True, "dry_run": True, "destination": str(dest), "runs": [r["run_id"] for r in chosen],
               "files": sum(len(r["files"]) for r in chosen)})
    dest.mkdir(parents=True, exist_ok=True)
    manifest, formats_done = [], []
    rights = p.get("rights") or {}
    for r in sorted(chosen, key=lambda x: x.get("date", "")):
        adir = root / r["avatar"]
        for k, f in enumerate(r["files"], start=1):
            src = adir / f
            if not src.exists():
                continue
            base = f"{c['code']}_{num_part}_{S.slugify(r.get('avatar', '')).split('-')[0]}_{S.slugify(r.get('shot') or r.get('shoot') or 'asset')}_v{r.get('version', 1)}"
            if len(r["files"]) > 1:
                base += f"-{k}"
            target = dest / (base + src.suffix.lower())
            n = 2
            while target.exists():
                target = dest / f"{base}-{n}{src.suffix.lower()}"
                n += 1
            shutil.copy2(src, target)
            label = "skipped"
            if not a.no_label:
                label = label_ai(target, f"AI-generated visual for {c['name']} ({p['id']}). Original synthetic character.",
                                 f"Avatar Studio · Higgsfield {r.get('model', '')}")
            row = {"file": target.name, "run": r["run_id"], "avatar": r.get("avatar"), "shot": r.get("shot"),
                   "recipe": r.get("recipe"), "model": r.get("model"), "quality": r.get("quality", ""),
                   "qc": r.get("verdict"), "rating": r.get("user_rating", ""), "ai_label": label,
                   "usage": rights.get("usage", ""), "territory": rights.get("territory", ""),
                   "valid_until": rights.get("until", ""), "source": f"{r['avatar']}/{f}"}
            manifest.append(row)
            if a.formats and target.suffix.lower() in S.IMAGE_EXT:
                fdir = dest / "formats"
                proc = subprocess.run([sys.executable, str(Path(S.__file__).resolve()), "reformat", "--image", str(target),
                                       "--formats", a.formats, "--mode", a.format_mode, "--out-dir", str(fdir)],
                                      capture_output=True, text=True, encoding="utf-8", errors="replace")
                try:
                    made = json.loads(proc.stdout).get("files", [])
                except json.JSONDecodeError:
                    made = []
                for m in made:
                    if not a.no_label:
                        label_ai(Path(m), f"AI-generated visual for {c['name']} ({p['id']}).", "Avatar Studio")
                formats_done += made
    write_csv(dest / "MANIFEST.csv", manifest, list(manifest[0].keys()))
    readme = [f"# {c['name']} · {p['id']} {p['name']}", f"Delivered {stamp} by {user_name(cfg)}", "",
              f"- Files: {len(manifest)} masters" + (f" + {len(formats_done)} format versions in formats/" if formats_done else ""),
              "- All visuals are AI-generated (IPTC DigitalSourceType = trainedAlgorithmicMedia is embedded; "
              "Instagram and Facebook read it and show the 'AI info' label).",
              "- Characters are original synthetic people, not real persons.",
              f"- Usage: {rights.get('usage') or 'as agreed'} · territory: {rights.get('territory') or 'as agreed'}"
              f" · valid until: {rights.get('until') or 'no limit agreed'}", "",
              "Naming: CLIENT_PROJECT_avatar_shot_vVERSION. MANIFEST.csv lists the source run of every file."]
    (dest / "README.txt").write_text("\n".join(readme) + "\n", encoding="utf-8")
    zpath = None
    if a.zip:
        zpath = dest.with_suffix(".zip")
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
            for fp in sorted(dest.rglob("*")):
                if fp.is_file():
                    z.write(fp, Path(dest.name) / fp.relative_to(dest))
    p.setdefault("deliveries", []).append({"date": S.now_iso(), "folder": str(dest), "files": len(manifest),
                                           "formats": len(formats_done), "zip": str(zpath) if zpath else ""})
    for d in p.get("deliverables", []):
        if d.get("done", 0) < d.get("qty", 1) and a.mark_done:
            d["done"] = d["qty"]
    if a.final:
        add_history(p, cfg, f"status {p['status']} → delivered", f"{len(manifest)} files")
        p["status"], p["delivered"] = "delivered", S.now_iso()
    save_project(p, cfg)
    refresh_console(cfg)
    S.out({"ok": True, "folder": str(dest), "files": len(manifest), "formats": len(formats_done), "zip": str(zpath) if zpath else None,
           "manifest": str(dest / "MANIFEST.csv"), "labels": sorted({m["ai_label"] for m in manifest}),
           "next": "Write CAPTIONS.md in the folder (copy per asset in the client's language), then share the folder link."})


def cmd_rights(a):
    cfg = S.load_config()
    if a.project:
        p = get_project(a.project, cfg)
        r = p.setdefault("rights", {})
        for k in ("usage", "territory", "until", "consent", "talent", "notes"):
            v = getattr(a, k, None)
            if v:
                r[k] = v
        add_history(p, cfg, "rights updated", json.dumps(r, ensure_ascii=False))
        save_project(p, cfg)
    rows, alerts = [], []
    horizon = (today() + dt.timedelta(days=a.days)).isoformat()
    for p in load_projects(cfg):
        r = p.get("rights") or {}
        if not r:
            continue
        rows.append({"project": p["id"], "name": p["name"], "client": p.get("client_name", p["client"]), **r})
        if r.get("until") and r["until"] <= horizon:
            alerts.append({"project": p["id"], "until": r["until"], "expired": r["until"] < today().isoformat()})
    write_csv(agency_root(cfg) / "RIGHTS.csv", rows, ["project", "name", "client", "usage", "territory", "until",
                                                    "talent", "consent", "notes"])
    refresh_console(cfg)
    S.out({"ok": True, "rights": rows, "expiring_within_days": a.days, "alerts": alerts})


# --------------------------------------------------------------------------- requests from the console

def requests_dir(cfg) -> Path:
    return team_root(cfg) / REQUESTS_DIR


def parse_request(path: Path) -> dict:
    text = path.read_text(encoding="utf-8", errors="replace")
    head, _, body = text.partition("\n---")
    meta = {"file": str(path), "name": path.name}
    for line in head.splitlines():
        m = re.match(r"^\s*([a-z_ ]+):\s*(.*)$", line, re.I)
        if m and not line.startswith("- "):
            meta[m.group(1).strip().lower().replace(" ", "_")] = m.group(2).strip()
    title = re.search(r"^#\s*(.+)$", head, re.M)
    meta["title"] = title.group(1).strip() if title else path.stem
    meta["text"] = text[:6000]
    meta["request"] = body.strip()[:3000]
    return meta


def pending_requests(cfg) -> list[dict]:
    d = requests_dir(cfg)
    if not d.exists():
        return []
    return [parse_request(p) for p in sorted(d.glob("*")) if p.is_file() and p.suffix.lower() in (".md", ".txt")]


def cmd_requests(a):
    cfg = S.load_config()
    S.out({"ok": True, "folder": str(requests_dir(cfg)), "pending": pending_requests(cfg),
           "how": "Treat each as a brief: plan card → user's OK → produce → request-done."})


def cmd_request_done(a):
    cfg = S.load_config()
    src = Path(a.file)
    if not src.exists():
        cand = requests_dir(cfg) / a.file
        src = cand if cand.exists() else src
    if not src.exists():
        S.fail(f"Request not found: {a.file}")
    done = requests_dir(cfg) / "Done" / today().strftime("%Y-%m")
    done.mkdir(parents=True, exist_ok=True)
    with open(src, "a", encoding="utf-8") as fh:
        fh.write(f"\n\n---\nOUTCOME ({S.now_iso()[:16]}, {user_name(cfg)}): {a.status}. {a.note or ''}\n")
    target = done / src.name
    shutil.move(str(src), target)
    refresh_console(cfg)
    S.out({"ok": True, "moved_to": str(target), "status": a.status})


# --------------------------------------------------------------------------- digest

def cmd_digest(a):
    cfg = S.load_config()
    a.month = a.date_from = a.date_to = None
    d0, d1, label = period_of(a)
    s = summarize(cfg, d0, d1)
    st = settings(cfg)
    cur = s["currency"]
    t = s["totals"]
    projects = load_projects(cfg)
    records, time_all = all_runs(cfg), load_time(cfg)
    soon = (today() + dt.timedelta(days=7)).isoformat()
    due = [p for p in projects if p["status"] in OPEN_STATUSES and p.get("due") and p["due"] <= soon]
    budget_alerts = []
    for p in projects:
        if p["status"] in OPEN_STATUSES and p.get("budget_credits"):
            tot = project_totals(p, records, time_all, st)
            if (tot.get("budget_pct") or 0) >= st.get("budget_warn_pct", 80):
                budget_alerts.append(f"{p['id']} at {tot['budget_pct']} % of its {p['budget_credits']} credit budget")
    rights_soon = [p for p in projects if (p.get("rights") or {}).get("until") and p["rights"]["until"] <= (today() + dt.timedelta(days=30)).isoformat()]
    status = S.recipe_status(records)
    reqs = pending_requests(cfg)
    lines = [f"# Avatar Studio · weekly digest ({label})", "",
             f"**{fmt(t['credits'])} credits** ({money(t['credits_eur'], cur)}) · **{fmt(t['hours'])} h** "
             f"({money(t['time_eur'], cur)}) · total {money(t['cost'], cur)} · {t['outputs']} outputs · "
             f"keep rate {'—' if t['keep_rate'] is None else str(round(100 * t['keep_rate'])) + ' %'} · "
             f"waste {'—' if t['waste_pct'] is None else str(t['waste_pct']) + ' %'}", "", "## By project"]
    lines += [f"- {r['key']} {r.get('name', '')}: {fmt(r['credits'])} cr · {fmt(r['hours'])} h · {money(r['cost'], cur)}"
              f"{' · margin to date ' + money(r['margin_to_date'], cur) if r.get('margin_to_date') is not None else ''}"
              for r in s["by_project"]] or ["- no activity"]
    lines += ["", "## Due in the next 7 days"] + ([f"- {p['id']} {p['name']} · due {p['due']} · {p['status']}" for p in due] or ["- nothing due"])
    lines += ["", "## Alerts"] + ([f"- ⚠ {x}" for x in budget_alerts]
                                  + [f"- ⚠ usage rights of {p['id']} end {p['rights']['until']}" for p in rights_soon]
                                  + [f"- ⚠ {m}" for m in s["missing"]] or ["- none"])
    lines += ["", f"## Requests waiting in the console queue: {len(reqs)}"] + [f"- {r['title']}" for r in reqs]
    lines += ["", f"## Recipes proven so far: {sum(v == 'proven' for v in status.values())} of {len(status)}"]
    text = "\n".join(lines) + "\n"
    path = agency_root(cfg) / "Reports" / f"DIGEST_{today().isoformat()}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    S.out({"ok": True, "digest": text, "file": str(path)})


# --------------------------------------------------------------------------- batch queue (unattended, capped)

def queue_dir(cfg) -> Path:
    return S.output_root(cfg) / "_queue"


def cmd_queue(a):
    cfg = S.load_config()
    qd = queue_dir(cfg)
    if a.action == "add":
        items = S.read_json(Path(a.spec))
        items = items.get("items", items) if isinstance(items, dict) else items
        name = S.slugify(a.name)
        q = {"name": name, "created": S.now_iso(), "by": user_name(cfg), "project": a.project or cfg.get("active_project", ""),
             "max_credits": a.max_credits, "items": [{"n": k, "status": "pending", "args": it} for k, it in enumerate(items, 1)]}
        S.write_json(qd / f"{name}.json", q)
        S.out({"ok": True, "queue": name, "items": len(q["items"]), "file": str(qd / f"{name}.json"),
               "next": "Quote it (queue run --dry-run), get the user's OK on the total, then queue run."})
    if a.action == "list":
        rows = []
        for f in sorted(qd.glob("*.json")) if qd.exists() else []:
            q = S.read_json(f)
            rows.append({"name": q["name"], "items": len(q["items"]),
                         "done": sum(i["status"] == "done" for i in q["items"]),
                         "failed": sum(i["status"] == "failed" for i in q["items"]), "max_credits": q.get("max_credits")})
        S.out({"ok": True, "queues": rows})
    if a.action == "run":
        path = qd / f"{S.slugify(a.name)}.json"
        if not path.exists():
            S.fail(f"Queue not found: {a.name}")
        q = S.read_json(path)
        cap = a.max_credits if a.max_credits is not None else q.get("max_credits")
        if cap is None and not a.dry_run:
            S.fail("Set a credit cap (--max-credits N) that the user approved")
        spent, results = 0.0, []
        script = str(Path(S.__file__).resolve())
        for item in q["items"]:
            if item["status"] == "done":
                continue
            argv = ["run"]
            for k, v in item["args"].items():
                flag = "--" + k.replace("_", "-")
                for val in (v if isinstance(v, list) else [v]):
                    if val is True:
                        argv.append(flag)
                    elif val not in (None, False, ""):
                        argv += [flag, str(val)]
            if q.get("project") and "project" not in item["args"]:
                argv += ["--project", q["project"]]

            def call(extra):
                proc = subprocess.run([sys.executable, script, *argv, *extra], capture_output=True, text=True,
                                      encoding="utf-8", errors="replace", timeout=3600)
                try:
                    return json.loads(proc.stdout)
                except json.JSONDecodeError:
                    return {"ok": False, "error": (proc.stdout + proc.stderr)[-600:]}

            pre = call(["--dry-run"])  # free: lint, duplicate check, budget and the live quote
            est = num(pre.get("quote_total"))
            if a.dry_run:
                spent += est
                results.append({"n": item["n"], "ok": pre.get("ok"), "quote": est, "error": pre.get("error")})
                continue
            if not pre.get("ok"):
                item.update({"status": "failed", "result": {"error": pre.get("error")}, "at": S.now_iso()})
                results.append({"n": item["n"], "ok": False, "error": pre.get("error")})
                S.write_json(path, q)
                continue
            if cap is not None and spent + est > float(cap):
                results.append({"n": item["n"], "stopped": "credit cap reached", "spent": round(spent, 2), "next_quote": est})
                break
            res = call([])
            runs = res.get("runs") or ([res] if res.get("run_id") else [])
            cost = sum(num(r.get("cost_credits")) for r in runs) or est
            spent += cost
            item.update({"status": "done" if res.get("ok") else "failed", "result": {
                "runs": [r.get("run_id") for r in runs], "credits": cost, "error": res.get("error")}, "at": S.now_iso()})
            results.append({"n": item["n"], "ok": res.get("ok"), "credits": cost})
            S.write_json(path, q)
        S.out({"ok": True, "queue": q["name"], "dry_run": a.dry_run, "credits": round(spent, 2), "cap": cap, "results": results})


# --------------------------------------------------------------------------- console data + local console

def console_snapshot(cfg) -> dict:
    st = settings(cfg)
    records, time_all = all_runs(cfg), load_time(cfg)
    projects = load_projects(cfg)
    try:
        out_root = S.output_root(cfg)
    except SystemExit:
        out_root = None
    troot = team_root(cfg)
    runs = sorted(records, key=lambda r: r.get("date", ""))[-3000:]
    compact = []
    for r in runs:
        c = compact_run(r)
        c["files"] = [os.path.relpath(out_root / r.get("avatar", "") / f, troot).replace("\\", "/") for f in c["files"]] if out_root else []
        compact.append(c)
    registry = []
    if out_root and (out_root / "AVATAR_REGISTRY.csv").exists():
        with open(out_root / "AVATAR_REGISTRY.csv", encoding="utf-8-sig") as fh:
            for row in csv.DictReader(fh):
                hero = row.get("hero") and os.path.relpath(Path(row["folder"]) / row["hero"], troot).replace("\\", "/")
                registry.append({k: row.get(k) for k in ("avatar_id", "name", "client", "status", "age", "gender",
                                                         "heritage", "images", "videos", "runs", "keep_rate", "last_run")}
                                | {"hero": hero or ""})
    budgets = {}
    try:
        bp = S.budgets_path(cfg)
        budgets = S.read_json(bp) if bp.exists() else {}
    except SystemExit:
        pass
    brands = []
    try:
        for bp in sorted(Path(S.team_path("brands_root", cfg)).glob("*/brand.json")):
            b = S.read_json(bp)
            brands.append({"name": b.get("name"), "language": b.get("language"), "keyword": b.get("keyword"),
                           "palette": b.get("palette", []), "tone": b.get("tone", ""), "rules": b.get("rules", []),
                           "do_not": b.get("do_not", []),
                           "products": [S.read_json(p).get("name") for p in sorted((bp.parent / "products").glob("*/product.json"))]})
    except SystemExit:
        pass
    status = S.recipe_status(records)
    packs = load_packs(cfg)
    rc = ratecard(cfg)
    return {
        "schema": 1, "generated": S.now_iso(), "generated_by": user_name(cfg), "team": troot.name,
        "settings": {k: st.get(k) for k in ("currency", "credit_value", "hourly_rate", "idle_minutes", "budget_warn_pct", "drive_ids")},
        "clients": load_clients(cfg),
        "projects": [p | {"totals": project_totals(p, records, time_all, st)} for p in projects],
        "runs": compact, "time": time_all[-5000:], "avatars": registry,
        "recipes": {"proven": sum(v == "proven" for v in status.values()), "tested": sum(v == "tested" for v in status.values()),
                    "untested": sum(v == "untested" for v in status.values()), "status": status},
        "budgets": budgets, "brands": brands,
        "requests": [{k: r.get(k) for k in ("name", "title", "client", "project", "quality", "due", "from", "status")}
                     for r in pending_requests(cfg)],
        "packs": [{"id": k, "title": v.get("title"), "for": v.get("for", ""), "deliverables": v.get("deliverables", [])}
                  for k, v in packs.items()],
        "ratecard": rc,
        "quality_tiers": {r: {m: (t[m] or {}).get("model") for m in ("test", "final")} for r, t in S.QUALITY_TIERS.items()},
    }


def console_template() -> str:
    return (S.SKILL_DIR / "console" / "console.html").read_text(encoding="utf-8")


def write_console(cfg, html_too: bool = True) -> dict:
    data = console_snapshot(cfg)
    try:
        out_root = S.output_root(cfg)
    except SystemExit:
        return {}
    jpath = out_root / "_console" / CONSOLE_JSON
    S.write_json(jpath, data)
    res = {"json": str(jpath)}
    ag = agency_root(cfg)
    if ag.exists():  # flat views anyone can open in Sheets/Excel
        write_csv(ag / "PROJECTS.csv", [{**{k: v for k, v in p.items() if k not in ("history", "deliverables", "totals", "rights", "deliveries")},
                                         **{f"total_{k}": v for k, v in p["totals"].items()}} for p in data["projects"]])
        write_csv(ag / "TIME.csv", data["time"], ["date", "user", "project", "client", "minutes", "kind", "note", "start", "end", "id"])
    if html_too:
        raw = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
        page = ("<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
                "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"></head><body>"
                + console_template().replace("/*__CONSOLE_DATA__*/null", raw, 1) + "</body></html>")
        hpath = team_root(cfg) / CONSOLE_HTML
        tmp = hpath.with_suffix(".tmp")
        tmp.write_text(page, encoding="utf-8")
        os.replace(tmp, hpath)
        res["html"] = str(hpath)
    return res


def refresh_console(cfg=None):
    """Keep the console data fresh after anything that changes numbers. Never breaks the caller."""
    try:
        cfg = cfg if cfg is not None else S.load_config()
        if cfg.get("output_root") or cfg.get("team_root"):
            write_console(cfg)
    except Exception:
        pass


def cmd_console(a):
    cfg = S.load_config()
    res = write_console(cfg)
    if not res:
        S.fail("Set up the team folder first (setup --team-root …)")
    if a.open and res.get("html"):
        try:
            if sys.platform == "darwin":
                subprocess.Popen(["open", res["html"]])
            elif os.name == "nt":
                os.startfile(res["html"])  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", res["html"]])
        except OSError:
            pass
    S.out({"ok": True, **res, "live_console": settings(cfg).get("console_url") or None,
           "tip": "Double-click 'Avatar Studio Console.html' in the team folder; it works offline on Mac and Windows."})


# --------------------------------------------------------------------------- setup helpers

def setup_team(team: Path, cfg: dict):
    """Folders + defaults the agency layer needs. Safe to run again (never overwrites)."""
    ag = team / "Agency"
    for sub in ("Clients", "Projects", "Time", "Reports", "Estimates"):
        (ag / sub).mkdir(parents=True, exist_ok=True)
    (team / REQUESTS_DIR / "Done").mkdir(parents=True, exist_ok=True)
    (team / "Deliveries").mkdir(exist_ok=True)
    (team / "Library" / "Packs").mkdir(parents=True, exist_ok=True)
    if not (ag / "SETTINGS.json").exists():
        S.write_json(ag / "SETTINGS.json", dict(DEFAULT_SETTINGS))
    if not (ag / "RATECARD.json").exists():
        S.write_json(ag / "RATECARD.json", {"currency": "EUR", "items": {},
                                            "_comment": "Overrides of the plugin rate card: items.<id>.price / hours"})
    marker = team / TEAM_MARKER
    if not marker.exists():
        S.write_json(marker, {"app": "Avatar Studio", "created": S.now_iso(), "by": user_name(cfg),
                              "note": "Marks the team folder so every teammate's Claude finds it. Don't delete."})
    cfg["agency_root"] = str(ag)


def cmd_find_team(a):
    """Find team folders on Google Drive (they carry AVATAR_STUDIO_TEAM.json)."""
    import time
    deadline = time.time() + a.seconds
    hits = []
    for root in S.drive_roots():
        stack = [(root, 0)]
        while stack and time.time() < deadline:
            folder, depth = stack.pop()
            try:
                entries = list(os.scandir(folder))
            except OSError:
                continue
            if any(e.name == TEAM_MARKER for e in entries):
                hits.append(str(folder))
                continue
            for e in entries:
                if e.is_dir() and depth < a.depth and not e.name.startswith((".tmp", "$")):
                    stack.append((Path(e.path), depth + 1))
    S.out({"ok": True, "team_folders": hits, "timed_out": time.time() >= deadline,
           "next": "setup --team-root \"<one of these>\" --user \"<name>\"" if hits else
                   "Not found: ask the user for the folder name, then find-folder \"<name>\""})


# --------------------------------------------------------------------------- CLI registration

def add_period_args(p):
    p.add_argument("--month", help="YYYY-MM")
    p.add_argument("--from", dest="date_from", help="YYYY-MM-DD")
    p.add_argument("--to", dest="date_to", help="YYYY-MM-DD")
    p.add_argument("--days", type=int, help="last N days")


def register(sub, studio_module):
    global S
    S = studio_module

    p = sub.add_parser("agency", help="agency settings: currency, € per credit, hourly rate, idle cap, Drive ids")
    p.add_argument("--set", action="append", help="key=value (credit_value, hourly_rate, currency, idle_minutes, markup, console_url)")
    p.add_argument("--plan-price", type=float, help="what the Higgsfield plan costs (per year)")
    p.add_argument("--plan-credits", type=float, help="credits that plan gives (per year)")
    p.add_argument("--drive-id", action="append", help="inbox=<id>, requests=<id>, outputs=<id> (for the console)")
    p.set_defaults(func=cmd_agency)

    p = sub.add_parser("client-add", help="new client (code used in project ids, e.g. NOVA-001)")
    p.add_argument("--name", required=True)
    p.add_argument("--code")
    p.add_argument("--brand", action="append", help="Library brand(s) of this client (default: the name)")
    p.add_argument("--contact")
    p.add_argument("--language")
    p.add_argument("--notes")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_client_add)
    sub.add_parser("client-list", help="clients with open projects").set_defaults(func=cmd_client_list)
    p = sub.add_parser("client-set")
    p.add_argument("--client", required=True)
    p.add_argument("--set", action="append", required=True)
    p.set_defaults(func=cmd_client_set)

    p = sub.add_parser("project-new", help="new project for a client (becomes the active project)")
    p.add_argument("--client", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--type", default="campaign", choices=PROJECT_TYPES)
    p.add_argument("--due", help="YYYY-MM-DD")
    p.add_argument("--fee", type=float, help="agreed price (one-off)")
    p.add_argument("--monthly-fee", type=float, help="retainer fee per month")
    p.add_argument("--budget-credits", type=float, help="credit cap for this project")
    p.add_argument("--quality", choices=["test", "final", "test-then-final"])
    p.add_argument("--pack", help="standard pack id (pack-list)")
    p.add_argument("--deliverable", action="append", help='"6 angle photos", "1 reel 15 s"')
    p.add_argument("--avatar", action="append")
    p.add_argument("--owner")
    p.add_argument("--brief")
    p.add_argument("--no-use", action="store_true", help="don't make it the active project")
    p.set_defaults(func=cmd_project_new)
    p = sub.add_parser("project-list", help="open projects with credits, hours, cost, budget and margin")
    p.add_argument("--client")
    p.add_argument("--status", choices=PROJECT_STATUSES)
    p.add_argument("--all", action="store_true")
    p.set_defaults(func=cmd_project_list)
    p = sub.add_parser("project-show")
    p.add_argument("--project")
    p.set_defaults(func=cmd_project_show)
    p = sub.add_parser("project-set", help="status, deliverables done, client revision rounds, any field")
    p.add_argument("--project")
    p.add_argument("--status", choices=PROJECT_STATUSES)
    p.add_argument("--set", action="append")
    p.add_argument("--done", action="append", help="D2=3 or D2 (all)")
    p.add_argument("--add-deliverable", action="append")
    p.add_argument("--revision", help="client feedback that opens a new revision round")
    p.add_argument("--avatar", action="append")
    p.add_argument("--note")
    p.set_defaults(func=cmd_project_set)
    p = sub.add_parser("project-use", help="set the active project (or 'none')")
    p.add_argument("project")
    p.set_defaults(func=cmd_project_use)
    p = sub.add_parser("project-assign", help="tag untagged runs (of an avatar / dates) with a project")
    p.add_argument("--project", required=True)
    p.add_argument("--avatar")
    p.add_argument("--from", dest="date_from")
    p.add_argument("--to", dest="date_to")
    p.add_argument("--retag", action="store_true", help="also move runs that already have a project")
    p.set_defaults(func=cmd_project_assign)

    p = sub.add_parser("track", help="time: start | stop | status | add | list")
    p.add_argument("action", choices=["start", "stop", "status", "add", "list"])
    p.add_argument("--project")
    p.add_argument("--minutes", type=float)
    p.add_argument("--date")
    p.add_argument("--user")
    p.add_argument("--note")
    add_period_args(p)
    p.set_defaults(func=cmd_track)

    p = sub.add_parser("report", help="cost report for a period: credits, €, hours, margin by project/client/person/model")
    p.add_argument("--client")
    p.add_argument("--project")
    add_period_args(p)
    p.add_argument("--all-time", action="store_true")
    p.add_argument("--out-dir")
    p.set_defaults(func=cmd_report)
    p = sub.add_parser("scoreboard", help="credits per keeper by role and model (which model gives us the most for the least)")
    p.add_argument("--client")
    add_period_args(p)
    p.set_defaults(func=cmd_scoreboard)

    p = sub.add_parser("ratecard", help="show / set prices and hours per deliverable")
    p.add_argument("--price", action="append", help="item=price")
    p.add_argument("--hours", action="append", help="item=hours")
    p.set_defaults(func=cmd_ratecard)
    p = sub.add_parser("pack-list", help="standard production packs (or --id X for one)")
    p.add_argument("--id")
    p.set_defaults(func=cmd_pack_list)
    p = sub.add_parser("estimate", help="internal cost vs price for a pack or items, plus a client estimate page")
    p.add_argument("--client")
    p.add_argument("--pack")
    p.add_argument("--items", help="photo=6,video5=1")
    p.add_argument("--mode", choices=["test", "final"], default="final")
    p.add_argument("--title")
    p.add_argument("--no-quote", action="store_true")
    p.add_argument("--internal-only", action="store_true")
    p.set_defaults(func=cmd_estimate)

    p = sub.add_parser("assets", help="search everything we made (reuse before you regenerate)")
    p.add_argument("terms", nargs="*")
    p.add_argument("--client")
    p.add_argument("--project")
    p.add_argument("--avatar")
    p.add_argument("--verdict", choices=["keep", "fix", "drop", "error"])
    p.add_argument("--kind", choices=["image", "video"])
    p.add_argument("--limit", type=int, default=40)
    p.add_argument("--sheet", help="copy the matches to a folder for a contact sheet")
    p.set_defaults(func=cmd_assets)
    p = sub.add_parser("lineage", help="versions of a shot: parent chain and children")
    p.add_argument("--run", required=True)
    p.set_defaults(func=cmd_lineage)

    p = sub.add_parser("deliver", help="client pack: kept files renamed, formats, AI labels, manifest, zip")
    p.add_argument("--project")
    p.add_argument("--runs", help="R1,R2 (default: every kept run of the project)")
    p.add_argument("--formats", help="4:5,9:16,16:9,1:1")
    p.add_argument("--format-mode", default="blur", choices=["crop", "blur", "pad"])
    p.add_argument("--zip", action="store_true")
    p.add_argument("--no-label", action="store_true")
    p.add_argument("--final", action="store_true", help="mark the project delivered")
    p.add_argument("--mark-done", action="store_true", help="tick every deliverable")
    p.add_argument("--add", action="store_true", help="add to the existing delivery folder")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_deliver)
    p = sub.add_parser("rights", help="usage rights per project (usage, territory, until) and expiry alerts")
    p.add_argument("--project")
    p.add_argument("--usage")
    p.add_argument("--territory")
    p.add_argument("--until")
    p.add_argument("--consent")
    p.add_argument("--talent")
    p.add_argument("--notes")
    p.add_argument("--days", type=int, default=30)
    p.set_defaults(func=cmd_rights)

    sub.add_parser("requests", help="briefs waiting in the console queue").set_defaults(func=cmd_requests)
    p = sub.add_parser("request-done", help="file a console request with its outcome (never deletes)")
    p.add_argument("--file", required=True)
    p.add_argument("--status", required=True, choices=["done", "declined", "merged"])
    p.add_argument("--note")
    p.set_defaults(func=cmd_request_done)

    p = sub.add_parser("digest", help="weekly summary: spend, hours, due dates, alerts, queue")
    p.add_argument("--days", type=int, default=7)
    p.set_defaults(func=cmd_digest)

    p = sub.add_parser("queue", help="batch generations with a credit cap: add | list | run")
    p.add_argument("action", choices=["add", "list", "run"])
    p.add_argument("--name")
    p.add_argument("--spec", help="JSON list of run args, e.g. [{\"avatar\":…, \"stage\":\"photos\", \"role\":\"angle\", …}]")
    p.add_argument("--project")
    p.add_argument("--max-credits", type=float)
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_queue)

    p = sub.add_parser("console", help="refresh the console data and the offline console page")
    p.add_argument("--open", action="store_true")
    p.set_defaults(func=cmd_console)
    p = sub.add_parser("find-team", help="find the team folder on Google Drive (AVATAR_STUDIO_TEAM.json)")
    p.add_argument("--depth", type=int, default=5)
    p.add_argument("--seconds", type=int, default=30)
    p.set_defaults(func=cmd_find_team)
