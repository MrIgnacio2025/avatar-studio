"""End-to-end test of Avatar Studio's agency layer with a fake Higgsfield CLI. Spends no credits.

Usage:  python tools/test_agency.py
Builds a throwaway team folder in a temp dir, serves fake result images over local HTTP and runs every
new command: clients, projects, time, runs with real cost capture, dedupe, multi-client guard, budgets,
versions, QC, reports, estimates, delivery with AI labels, rights, requests, digest, queue and console.
"""
import datetime as dt
import functools
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STUDIO = ROOT / "plugins" / "avatar-studio" / "skills" / "avatar" / "scripts" / "studio.py"
TMP = Path(tempfile.mkdtemp(prefix="avatar-studio-test-"))
TEAM = TMP / "Team folder"
SERVE = TMP / "serve"
PASSED, FAILED = [], []


def make_png(path: Path, color=(120, 160, 140)):
    from PIL import Image
    Image.new("RGB", (640, 800), color).save(path)


def start_server() -> int:
    SERVE.mkdir(parents=True)
    make_png(SERVE / "a.png")
    make_png(SERVE / "b.png", (200, 120, 110))
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(SERVE))
    http.server.SimpleHTTPRequestHandler.log_message = lambda *a, **k: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1]


def fake_cli(port: int) -> str:
    py = TMP / "fake_hf.py"
    py.write_text(f'''import json, sys
a = sys.argv[1:]
if a[:1] == ["version"]:
    print("higgsfield cli 1.1.26 (fake)"); sys.exit(0)
if a[:2] == ["generate", "cost"]:
    model = a[2]
    print(json.dumps({{"credits": {{"seedream_5_0_flash": 0.5, "seedream_v5_pro": 1.5, "nano_banana_pro": 2,
                        "text2image_soul_v2": 0.12, "kling3_0_turbo": 4, "kling3_0": 9, "bytedance_image_upscale": 1,
                        "seedance_2_5": 6, "seedream_v5_pro": 1.5, "gpt_image_2_5": 1}}.get(model, 1)}})); sys.exit(0)
if a[:2] == ["generate", "create"]:
    model = a[2]
    img = "b.png" if "--image-references" in a else "a.png"
    print(json.dumps({{"jobs": [{{"id": "job-" + model, "status": "completed",
                       "result_url": "http://127.0.0.1:{port}/" + img, "credits_cost": 0.5 if "flash" in model else None}}]}}))
    sys.exit(0)
print("Error: unknown fake command " + " ".join(a)); sys.exit(1)
''', encoding="utf-8")
    if os.name == "nt":
        cmd = TMP / "fake_hf.cmd"
        cmd.write_text(f'@"{sys.executable}" "{py}" %*\n', encoding="utf-8")
        return str(cmd)
    sh = TMP / "fake_hf"
    sh.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{py}" "$@"\n')
    sh.chmod(0o755)
    return str(sh)


ENV = {}


def studio(*args, ok=True):
    proc = subprocess.run([sys.executable, str(STUDIO), *map(str, args)], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env={**os.environ, **ENV}, timeout=300)
    try:
        res = json.loads(proc.stdout)
    except json.JSONDecodeError:
        res = {"ok": False, "error": "no JSON", "stdout": proc.stdout[-800:], "stderr": proc.stderr[-1500:]}
    if ok and not res.get("ok"):
        raise AssertionError(f"studio {' '.join(map(str, args))} failed: {json.dumps(res)[:1500]}")
    return res


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  → {detail}"))


def main():
    port = start_server()
    ENV.update({"AVATAR_STUDIO_CONFIG": str(TMP / "cfg" / "config.json"), "HIGGSFIELD_BIN": fake_cli(port)})
    TEAM.mkdir(parents=True)
    today = dt.date.today()
    month = today.strftime("%Y-%m")

    r = studio("setup", "--team-root", TEAM, "--user", "Tester", "--engine", "cli")
    check("setup creates Agency, Requests, Deliveries, marker", all((TEAM / p).exists() for p in (
        "Agency/Clients", "Agency/Projects", "Agency/Time", "Requests (from the console)/Done", "Deliveries",
        "Library/Packs", "AVATAR_STUDIO_TEAM.json")), r)

    r = studio("agency", "--plan-price", 600, "--plan-credits", 12000)
    check("credit value from plan price", abs(r["settings"]["credit_value"] - 0.05) < 1e-9, r["settings"])
    studio("agency", "--set", "hourly_rate=40")

    studio("brand-new", "--name", "NOVA", "--language", "es", "--palette", "#2F4A3A,#E7EFE3")
    studio("client-add", "--name", "NOVA")
    studio("client-add", "--name", "Acme Dental", "--code", "ACME")
    r = studio("client-list")
    check("two clients", len(r["clients"]) == 2, r)

    studio("new", "--name", "Lucia", "--client", "NOVA")
    studio("new", "--name", "Marta", "--client", "Acme Dental")

    due = (today + dt.timedelta(days=3)).isoformat()
    r = studio("project-new", "--client", "NOVA", "--name", "October launch", "--pack", "product-launch",
               "--fee", 1500, "--budget-credits", 4, "--due", due)
    pid = r["project"]["id"]
    check("project id NOVA-001 with pack deliverables", pid == "NOVA-001" and len(r["project"]["deliverables"]) == 7, r["project"])

    r = studio("track", "start", "--project", pid)
    check("timer starts and moves brief → production", r["timer"] == "running", r)

    prompt = TMP / "p.txt"
    prompt.write_text("Lucia, 32, holds the NOVA SPF tube at chest height, low angle, soft daylight, visible pores, "
                      "unretouched skin, no text, no logos.", encoding="utf-8")
    r = studio("run", "--avatar", "lucia-nova", "--stage", "photos", "--shoot", "oct", "--shot", "low-angle",
               "--recipe", "PH-ANGLE-13", "--type", "T3", "--role", "angle", "--quality", "test",
               "--prompt-file", prompt, "--dry-run")
    check("dry run shows quote and project", r.get("quote_credits") == 0.5 and r.get("project") == pid, r)
    check("dry run creates no folder", not (TEAM / "Outputs/lucia-nova/02_photos/oct").exists())

    r = studio("run", "--avatar", "lucia-nova", "--stage", "photos", "--shoot", "oct", "--shot", "low-angle",
               "--recipe", "PH-ANGLE-13", "--type", "T3", "--role", "angle", "--quality", "test",
               "--prompt-file", prompt, "--n", 2)
    runs = [x["run_id"] for x in r["runs"]]
    rec = json.loads((TEAM / "Outputs/lucia-nova/_runs" / f"{runs[0]}.json").read_text(encoding="utf-8"))
    check("run tagged with project, engine cost, timing, credit value",
          rec["project"] == pid and rec["cost_credits"] == 0.5 and rec["cost_source"] == "engine"
          and rec["gen_seconds"] is not None and rec["credit_value"] == 0.05, rec)

    r = studio("run", "--avatar", "lucia-nova", "--stage", "photos", "--shoot", "oct", "--shot", "low-angle",
               "--recipe", "PH-ANGLE-13", "--type", "T3", "--role", "angle", "--quality", "test",
               "--prompt-file", prompt, ok=False)
    check("identical generation is blocked (reuse)", not r["ok"] and "duplicate_of" in r, r)

    r = studio("run", "--avatar", "marta-acme-dental", "--stage", "photos", "--shot", "smile", "--role", "angle",
               "--quality", "test", "--prompt", "Marta, dentist, warm smile, visible pores, no text, no logos", ok=False)
    check("multi-client guard blocks a NOVA project on an Acme avatar", not r["ok"] and "active project" in r["error"], r)

    r = studio("run", "--avatar", "lucia-nova", "--stage", "photos", "--shoot", "oct", "--shot", "selfie",
               "--role", "angle", "--quality", "final", "--prompt", "Lucia selfie with the NOVA tube, visible pores, no text, no logos",
               "--n", 3, ok=False)
    check("project credit budget blocks an over-budget run", not r["ok"] and r.get("budget", {}).get("blocked"), r)

    studio("qc", "--avatar", "lucia-nova", "--run", runs[0], "--verdict", "keep", "--check", "face_match=pass")
    studio("qc", "--avatar", "lucia-nova", "--run", runs[1], "--verdict", "drop", "--notes", "hand melted")
    r = studio("run", "--avatar", "lucia-nova", "--stage", "photos", "--shoot", "oct", "--shot", "low-angle",
               "--recipe", "PH-ANGLE-13", "--type", "T3", "--role", "angle", "--quality", "final", "--parent", runs[0],
               "--prompt-file", prompt, "--over-budget-ok")
    v2 = r["run_id"]
    rec2 = json.loads((TEAM / "Outputs/lucia-nova/_runs" / f"{v2}.json").read_text(encoding="utf-8"))
    check("revision is version 2 and priced by quote", rec2["version"] == 2 and rec2["cost_source"] == "quote"
          and rec2["cost_credits"] == 1.5 and "-v2-" in rec2["files"][0], rec2)
    studio("rate", "--avatar", "lucia-nova", "--run", v2, "--up", "--note", "warmer light, love it")

    r = studio("track", "add", "--project", pid, "--minutes", 30, "--note", "client call")
    r = studio("track", "stop")
    check("timer stop writes a session entry", r["stopped"] and r["entry"]["minutes"] >= 1, r)

    r = studio("project-set", "--project", pid, "--status", "review", "--revision", "smile a bit less", "--done", "D2=2")
    check("project status + revision round", r["status"] == "review", r)
    r = studio("project-show", "--project", pid)
    t = r["totals"]
    check("project totals: credits, hours, cost, margin", t["credits"] == 2.5 and t["hours"] >= 0.5
          and t["cost"] is not None and t["margin"] is not None and t["budget_pct"] > 40, t)

    r = studio("report", "--month", month)
    check("report files + money", Path(r["files"]["html"]).exists() and abs(r["totals"]["credits_eur"] - 0.125) < 0.01
          and r["totals"]["waste_pct"] is not None, r["totals"])
    r = studio("report", "--client", "NOVA", "--from", today.isoformat(), "--to", today.isoformat())
    check("client report filters", r["by_project"][0]["key"] == pid, r["by_project"])

    r = studio("scoreboard")
    check("scoreboard best value per role", "angle" in r["best_value"], r)

    r = studio("estimate", "--pack", "product-launch", "--internal-only")
    check("estimate prices credits from quotes", r["totals"]["credits"] > 0 and r["totals"]["price"] is None, r["totals"])
    studio("ratecard", "--price", "packshot=80", "--price", "photo=60", "--price", "video5=120", "--price", "carousel=90",
           "--price", "reel=150", "--price", "formats=10", "--price", "approval=20")
    r = studio("estimate", "--client", "NOVA", "--pack", "product-launch")
    check("client estimate page with margin", r.get("client_estimate") and Path(r["client_estimate"]).exists()
          and r["totals"]["margin"] is not None, r)

    r = studio("assets", "low", "angle", "--project", pid)
    check("asset search", r["matches"] >= 2, r)
    r = studio("lineage", "--run", v2)
    check("lineage chain", len(r["chain_newest_first"]) == 2, r)

    r = studio("rights", "--project", pid, "--usage", "paid social", "--territory", "ES",
               "--until", (today + dt.timedelta(days=10)).isoformat())
    check("rights alert within 30 days", len(r["alerts"]) == 1, r)

    r = studio("deliver", "--project", pid, "--formats", "4:5,9:16", "--zip", "--final")
    folder = Path(r["folder"])
    masters = [p for p in folder.iterdir() if p.suffix == ".png"]
    xmp_ok = all(b"trainedAlgorithmicMedia" in p.read_bytes() for p in masters)
    jpgs = list((folder / "formats").glob("*.jpg"))
    check("delivery: renamed masters, formats, manifest, zip", masters and masters[0].name.startswith("NOVA_001_lucia_")
          and len(jpgs) == 2 * len(masters) and (folder / "MANIFEST.csv").exists() and Path(r["zip"]).exists(), r)
    check("AI label (IPTC trainedAlgorithmicMedia) in PNG and JPEG", xmp_ok and all(b"trainedAlgorithmicMedia" in j.read_bytes() for j in jpgs))
    r = studio("project-show", "--project", pid)
    check("project marked delivered", r["project"]["status"] == "delivered", r["project"]["status"])

    req = TEAM / "Requests (from the console)" / "REQ 2026-10-10 1200 NOVA.md"
    req.write_text("# REQUEST · NOVA · photos\nstatus: new\nfrom: Alex\nclient: NOVA\nproject: NOVA-001\nquality: test\n"
                   "deliverables:\n- 2 × Final photo\n---\nFor NOVA: 2 photos.", encoding="utf-8")
    r = studio("requests")
    check("console request parsed", r["pending"] and r["pending"][0]["client"] == "NOVA" and r["pending"][0]["from"] == "Alex", r)
    r = studio("request-done", "--file", req.name, "--status", "done", "--note", "made 2 photos")
    check("request filed under Done (not deleted)", Path(r["moved_to"]).exists() and not req.exists(), r)

    r = studio("digest")
    check("digest written", Path(r["file"]).exists() and "NOVA-001" in r["digest"], r)

    studio("project-use", "none")
    spec = TMP / "queue.json"
    spec.write_text(json.dumps([{"avatar": "marta-acme-dental", "stage": "photos", "shoot": "batch", "shot": f"pose-{k}",
                                 "role": "angle", "quality": "test",
                                 "prompt": f"Marta pose {k}, visible pores, unretouched, no text, no logos"} for k in range(3)]),
                    encoding="utf-8")
    studio("project-new", "--client", "ACME", "--name", "Clinic ads", "--no-use")
    studio("queue", "add", "--name", "acme batch", "--spec", spec, "--project", "ACME-001")
    r = studio("queue", "run", "--name", "acme batch", "--dry-run")
    check("queue dry run quotes the batch", abs(r["credits"] - 1.5) < 1e-9, r)
    r = studio("queue", "run", "--name", "acme batch", "--max-credits", 1.0)
    done = [x for x in r["results"] if x.get("ok")]
    check("queue stops at the credit cap", len(done) == 2 and any(x.get("stopped") for x in r["results"]), r)

    r = studio("console")
    html = Path(r["html"]).read_text(encoding="utf-8")
    data = json.loads(Path(r["json"]).read_text(encoding="utf-8"))
    check("console JSON + offline HTML with embedded data", "NOVA-001" in html and "/*__CONSOLE_DATA__*/null" not in html
          and len(data["projects"]) == 2 and data["runs"], r)
    check("views PROJECTS.csv + TIME.csv", (TEAM / "Agency/PROJECTS.csv").exists() and (TEAM / "Agency/TIME.csv").exists())

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed · test folder: {TMP}")
    if "--keep" not in sys.argv:
        print("(the temp folder stays for inspection; it is in your temp directory)")
    sys.exit(1 if FAILED else 0)


if __name__ == "__main__":
    main()
