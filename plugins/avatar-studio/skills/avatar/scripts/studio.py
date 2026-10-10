#!/usr/bin/env python3
"""Avatar Studio helper.

Deterministic plumbing for the `avatar` skill: engine calls (Higgsfield CLI),
downloads into the Drive output folder, file naming, per-run sidecars, the
RUN_LOG / AVATAR_REGISTRY views, contact sheets, sheet templates, carousels,
end cards, reels and split-screens.

Only the standard library is required for the core commands. Pillow is needed
for images (sheet, template5, erase, carousel, card) and ffmpeg (PATH or the
`imageio-ffmpeg` package) for video montage (reel, split).

Every command prints one JSON object on stdout so Claude can read the result.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agency  # noqa: E402  clients, projects, time, money, console (agency.py next to this file)

agency.S = sys.modules[__name__]

SKILL_DIR = Path(__file__).resolve().parent.parent
TEMPLATE_BIBLE = SKILL_DIR / "templates" / "avatar.example.json"
CONFIG_PATH = Path(os.environ.get("AVATAR_STUDIO_CONFIG", Path.home() / ".avatar-studio" / "config.json"))

STAGES = {"identity": "01_identity", "photos": "02_photos", "video": "03_video", "montage": "04_montage"}
ENGINES = ("cli", "mcp", "chrome", "manual")
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp")
VIDEO_EXT = (".mp4", ".mov", ".webm", ".m4v")
AUDIO_EXT = (".mp3", ".wav", ".m4a", ".aac")
MEDIA_EXT = IMAGE_EXT + VIDEO_EXT + AUDIO_EXT + (".glb",)
QC_CHECKS = ("face_match", "product_match", "hands", "focus_skin", "text_logos", "motion_timing", "cast_rights")

# Same columns as the PROMPT LAB sheet, plus engine/cost/file/recipe/avatar.
RUN_FIELDS = [
    "run_id", "date", "user", "avatar", "client", "project", "stage", "shoot", "shot", "recipe", "type", "engine",
    "model", "role", "quality", "settings", "refs", "prompt", "job_ids", "result_urls", "files", "cost_credits",
    "cost_source", "gen_seconds", "parent", "version",
    *QC_CHECKS, "verdict", "user_rating", "fix_id", "status", "notes",
]
REGISTRY_FIELDS = [
    "avatar_id", "name", "client", "status", "age", "gender", "heritage", "build", "soul_id",
    "hero", "sheet_3panel", "sheet_5view", "images", "videos", "montage", "runs", "keep_rate",
    "last_run", "created_by", "created", "folder",
]


# --------------------------------------------------------------------------- utils

def out(obj, code: int = 0):
    print(json.dumps(obj, ensure_ascii=False, indent=2))
    sys.exit(code)


def fail(msg: str, **extra):
    out({"ok": False, "error": msg, **extra}, 1)


def now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def slugify(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[áàäâ]", "a", text)
    text = re.sub(r"[éèëê]", "e", text)
    text = re.sub(r"[íìïî]", "i", text)
    text = re.sub(r"[óòöô]", "o", text)
    text = re.sub(r"[úùüû]", "u", text)
    text = text.replace("ñ", "n")
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text or "untitled"


def load_config() -> dict:
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {}


def save_config(cfg: dict):
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


def output_root(cfg: dict | None = None, override: str | None = None) -> Path:
    cfg = cfg if cfg is not None else load_config()
    root = override or cfg.get("output_root")
    if not root:
        fail("No output folder set. Run: studio.py setup --output-root \"<Drive folder path>\"")
    return Path(root)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def deep_merge(base: dict, extra: dict) -> dict:
    merged = dict(base)
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def avatar_dir(path_or_slug: str, cfg: dict | None = None) -> Path:
    p = Path(path_or_slug)
    if p.is_dir() and (p / "avatar.json").exists():
        return p
    candidate = output_root(cfg) / path_or_slug
    if (candidate / "avatar.json").exists():
        return candidate
    fail(f"Avatar not found: {path_or_slug}")


def next_index(folder: Path) -> int:
    highest = 0
    if folder.exists():
        for f in folder.iterdir():
            m = re.match(r"^(\d{3})-", f.name)
            if m:
                highest = max(highest, int(m.group(1)))
    return highest + 1


def rel(path: Path, base: Path) -> str:
    try:
        return path.resolve().relative_to(base.resolve()).as_posix()
    except ValueError:
        return str(path)


def is_drive_path(p: Path) -> bool:
    s = str(p).lower()
    return any(k in s for k in ("google drive", "my drive", "mi unidad", "shared drives", "unidades compartidas",
                                ".shortcut-targets-by-id", "googledrive", "cloudstorage")) or bool(re.match(r"^[g-z]:\\", s))


# --------------------------------------------------------------------------- engine (Higgsfield CLI)

_HF_CACHE: dict[str, bool] = {}


def is_higgsfield(binary: str) -> bool:
    """`hf` is also the Hugging Face CLI's name, so check what the binary really is."""
    if binary not in _HF_CACHE:
        try:
            proc = subprocess.run([binary, "version"], capture_output=True, text=True, timeout=30,
                                  encoding="utf-8", errors="replace")
            _HF_CACHE[binary] = "higgsfield" in (proc.stdout + proc.stderr).lower()
        except (OSError, subprocess.SubprocessError):
            _HF_CACHE[binary] = False
    return _HF_CACHE[binary]


def find_hf_bin(cfg: dict | None = None) -> str | None:
    cfg = cfg if cfg is not None else load_config()
    candidates = [os.environ.get("HIGGSFIELD_BIN"), cfg.get("hf_bin")]
    for name in ("higgsfield", "higgs"):  # never plain `hf`: that is usually Hugging Face
        found = shutil.which(name)
        if not found:
            continue
        if found.lower().endswith((".cmd", ".ps1", ".bat")) or (os.name == "nt" and not found.lower().endswith(".exe")):
            # npm shim: call the native binary directly so cmd.exe never re-parses prompts.
            candidates.append(str(Path(found).parent / "node_modules" / "@higgsfield" / "cli" / "vendor" / "hf.exe"))
        else:
            candidates.append(found)
    if os.name == "nt":
        npm_global = Path(os.environ.get("APPDATA", "")) / "npm" / "node_modules" / "@higgsfield" / "cli" / "vendor" / "hf.exe"
        candidates.append(str(npm_global))
        npx_cache = Path(os.environ.get("LOCALAPPDATA", "")) / "npm-cache" / "_npx"
        candidates += sorted(glob.glob(str(npx_cache / "*" / "node_modules" / "@higgsfield" / "cli" / "vendor" / "hf.exe")),
                             key=os.path.getmtime, reverse=True)
    for c in candidates:
        if c and Path(c).exists() and is_higgsfield(c):
            return c
    return None


def hf(args: list[str], timeout: int = 1800, cfg: dict | None = None) -> tuple[int, str, str]:
    binary = find_hf_bin(cfg)
    if not binary:
        fail("Higgsfield CLI not found. Install: npm i -g @higgsfield/cli  then: higgsfield auth login")
    proc = subprocess.run([binary, *args], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)
    code = proc.returncode
    if code == 0 and re.search(r"^Error:", proc.stdout + proc.stderr, re.M):
        code = 1  # the CLI sometimes prints errors with exit 0
    return code, proc.stdout, proc.stderr


def parse_json_loose(text: str):
    text = text.strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # Progress lines can surround the JSON: collect top-level JSON values only, keep the last one.
    decoder = json.JSONDecoder()
    found, i = [], 0
    while i < len(text):
        if text[i] in "{[":
            try:
                obj, end = decoder.raw_decode(text, i)
                found.append(obj)
                i = end
                continue
            except json.JSONDecodeError:
                pass
        i += 1
    return found[-1] if found else None


SKIP_KEYS = {"params", "input", "inputs", "request", "style", "styles", "preset", "references", "image_references"}
RESULT_KEYS = ("result_url", "result_urls", "results", "outputs", "output_url", "video_url", "image_url", "raw_url")


def walk(obj, key=None, skip=True):
    """Yield (key, leaf) pairs, skipping echoed inputs (params, style presets, references)."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if skip and str(k).lower() in SKIP_KEYS:
                continue
            yield from walk(v, k, skip)
    elif isinstance(obj, list):
        for v in obj:
            yield from walk(v, key, skip)
    else:
        yield key, obj


def extract_media_urls(obj, raw_text: str = "") -> list[str]:
    # 1) explicit result fields (Higgsfield: result_url / min_result_url per job)
    explicit = [v for k, v in walk(obj) if (k or "").lower() in RESULT_KEYS and isinstance(v, str) and v.startswith("http")]
    if explicit:
        return list(dict.fromkeys(explicit))
    urls = []
    for key, value in walk(obj):
        if isinstance(value, str) and value.startswith("http"):
            path = urllib.parse.urlparse(value).path.lower()
            keyname = (key or "").lower()
            if path.endswith(MEDIA_EXT) or keyname in ("url", "result_url", "raw_url", "video_url", "image_url",
                                                         "output_url", "download_url", "min_url"):
                urls.append(value)
    if not urls and raw_text:
        for m in re.findall(r"https?://[^\s\"'<>]+", raw_text):
            if urllib.parse.urlparse(m).path.lower().endswith(MEDIA_EXT):
                urls.append(m)
    # Keep the largest rendition only when the API returns raw/min pairs of the same asset.
    deduped = []
    for u in urls:
        if u not in deduped:
            deduped.append(u)
    def is_min(u: str) -> bool:
        name = urllib.parse.urlparse(u).path.lower().split("/")[-1]
        return bool(re.search(r"(^|[_.\-])(min|thumb|thumbnail|preview)([_.\-]|$)", name))
    raws = [u for u in deduped if not is_min(u)]
    return raws or deduped


def extract_ids(obj) -> list[str]:
    ids = []
    for key, value in walk(obj):
        if (key or "").lower() in ("id", "job_id", "jobid", "job_set_id") and isinstance(value, str):
            if value not in ids:
                ids.append(value)
    return ids


def extract_cost(obj) -> float | None:
    for key, value in walk(obj):
        k = (key or "").lower()
        if k in ("credits", "cost", "total_cost", "credits_cost", "price", "total") and isinstance(value, (int, float)):
            return float(value)
    return None


def build_hf_args(a) -> tuple[list[str], dict, list[str]]:
    prompt = a.prompt
    if a.prompt_file:
        prompt = Path(a.prompt_file).read_text(encoding="utf-8").strip()
    args: list[str] = []
    if prompt:
        args += ["--prompt", prompt]
    params = dict(getattr(a, "tier_params", None) or {})  # quality-tier defaults; explicit --param wins
    for item in a.param or []:
        if "=" not in item:
            fail(f"--param expects key=value, got: {item}")
        k, v = item.split("=", 1)
        params[k.strip()] = v.strip()
    for k, v in params.items():
        args += [f"--{k}", str(v)]
    refs = []
    for flag, values in (("--image-references", a.image), ("--start-image", a.start_image), ("--end-image", a.end_image),
                         ("--video-references", a.video), ("--audio-references", a.audio)):
        for v in values or []:
            if not v:
                continue
            if not re.fullmatch(r"[0-9a-fA-F-]{32,36}", v) and not Path(v).exists():
                fail(f"Reference file not found: {v}")
            args += [flag, v]
            refs.append(f"{flag[2:]}={v}")
    return args, {"prompt": prompt or "", "params": params}, refs


def download(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "avatar-studio/1.0"})
    with urllib.request.urlopen(req, timeout=600) as resp, open(dest, "wb") as fh:
        shutil.copyfileobj(resp, fh)
    return dest


def ext_from_url(url: str, default: str) -> str:
    path = urllib.parse.urlparse(url).path.lower()
    for ext in MEDIA_EXT:
        if path.endswith(ext):
            return ext
    return default


# --------------------------------------------------------------------------- run records

def new_run_id() -> str:
    return "R-" + dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]


def stage_folder(adir: Path, stage: str, shoot: str | None, create: bool = True) -> Path:
    if stage not in STAGES:
        fail(f"Unknown stage '{stage}'. Use one of: {', '.join(STAGES)}")
    folder = adir / STAGES[stage]
    if shoot:
        folder = folder / slugify(shoot)
    if create:
        folder.mkdir(parents=True, exist_ok=True)
    return folder


def store_run(adir: Path, record: dict) -> dict:
    write_json(adir / "_runs" / f"{record['run_id']}.json", record)
    rebuild_views(adir.parent)
    return record


def active_project(a, cfg: dict) -> dict | None:
    """--project, else the user's active project. None when neither is set."""
    pid = getattr(a, "project", None) or cfg.get("active_project")
    if not pid or str(pid).lower() in ("none", "-"):
        return None
    return agency.get_project(pid, cfg, required=bool(getattr(a, "project", None)))


def base_record(a, adir: Path, engine: str, model: str, prompt: str, params: dict, refs: list[str]) -> dict:
    bible = read_json(adir / "avatar.json")
    cfg = load_config()
    project = active_project(a, cfg)
    parent = getattr(a, "parent", "") or ""
    version = 1
    if parent:
        prev = adir / "_runs" / f"{parent}.json"
        version = int(read_json(prev).get("version", 1)) + 1 if prev.exists() else 2
    credit_value = agency.settings(cfg).get("credit_value") if (cfg.get("team_root") or cfg.get("output_root")) else None
    return {
        "run_id": new_run_id(),
        "date": now_iso(),
        "user": cfg.get("user") or os.environ.get("USERNAME") or os.environ.get("USER") or "",
        "avatar": bible.get("id") or adir.name,
        "client": bible.get("client", "") or ((project or {}).get("client_name") or ""),
        "project": (project or {}).get("id", ""),
        "parent": parent,
        "version": version,
        "prompt_hash": agency.prompt_hash(model, prompt, params, refs),
        "credit_value": credit_value,
        "cost_source": "",
        "gen_seconds": None,
        "stage": a.stage,
        "shoot": getattr(a, "shoot", "") or "",
        "shot": getattr(a, "shot", "") or "",
        "recipe": getattr(a, "recipe", "") or "",
        "type": getattr(a, "type", "") or "",
        "engine": engine,
        "model": model,
        "quality": getattr(a, "quality", "") or "",
        "role": getattr(a, "role", "") or "",
        "params": params,
        "refs": refs,
        "prompt": prompt,
        "job_ids": [],
        "result_urls": [],
        "files": [],
        "cost_credits": None,
        "qc": {},
        "verdict": "",
        "fix_id": "",
        "notes": getattr(a, "notes", "") or "",
    }


def name_for(folder: Path, shot: str, model: str, ext: str, k: int | None = None) -> Path:
    idx = next_index(folder)
    stem = f"{idx:03d}-{slugify(shot or 'shot')}-{slugify(model or 'model')}"
    if k:
        stem += f"-{k}"
    return folder / f"{stem}{ext}"


# --------------------------------------------------------------------------- views (RUN_LOG, REGISTRY)

def recipe_status(records: list[dict]) -> dict[str, str]:
    stats: dict[str, dict] = {}
    for r in records:
        rid = r.get("recipe") or ""
        if not rid:
            continue
        s = stats.setdefault(rid, {"runs": 0, "keeps": 0, "graded": 0})
        s["runs"] += 1
        if r.get("verdict") in ("keep", "fix", "drop"):
            s["graded"] += 1
        if r.get("verdict") == "keep":
            s["keeps"] += 1
    status = {}
    for rid, s in stats.items():
        status[rid] = "proven" if s["keeps"] >= 3 else ("tested" if s["graded"] else "untested")
    return status


def all_records(root: Path) -> list[dict]:
    recs = []
    for f in sorted(root.glob("*/_runs/*.json")):
        try:
            recs.append(read_json(f))
        except (json.JSONDecodeError, OSError):
            continue
    return recs


def rebuild_views(root: Path) -> dict:
    root.mkdir(parents=True, exist_ok=True)
    records = all_records(root)
    status = recipe_status(records)
    run_log = root / "RUN_LOG.csv"
    with open(run_log, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=RUN_FIELDS)
        w.writeheader()
        for r in sorted(records, key=lambda x: x.get("date", "")):
            row = {k: r.get(k, "") for k in RUN_FIELDS}
            row["settings"] = " · ".join(f"{k}={v}" for k, v in (r.get("params") or {}).items())
            row["refs"] = " | ".join(r.get("refs") or [])
            row["job_ids"] = " ".join(r.get("job_ids") or [])
            row["result_urls"] = " ".join(r.get("result_urls") or [])
            row["files"] = " | ".join(r.get("files") or [])
            for c in QC_CHECKS:
                row[c] = (r.get("qc") or {}).get(c, "")
            row["status"] = status.get(r.get("recipe", ""), "untested")
            w.writerow(row)

    registry = root / "AVATAR_REGISTRY.csv"
    rows = []
    for bible_path in sorted(root.glob("*/avatar.json")):
        adir = bible_path.parent
        try:
            b = read_json(bible_path)
        except json.JSONDecodeError:
            continue
        mine = [r for r in records if r.get("avatar") == (b.get("id") or adir.name)]
        graded = [r for r in mine if r.get("verdict") in ("keep", "fix", "drop")]
        keeps = [r for r in graded if r.get("verdict") == "keep"]
        files = [p for p in adir.rglob("*") if p.is_file() and not p.name.startswith("_") and "_runs" not in p.parts]
        assets = b.get("assets", {})
        identity = b.get("identity", {})
        rows.append({
            "avatar_id": b.get("id", adir.name), "name": b.get("name", ""), "client": b.get("client", ""),
            "status": b.get("status", ""), "age": identity.get("age", ""), "gender": identity.get("gender", ""),
            "heritage": identity.get("heritage", ""), "build": (identity.get("body") or {}).get("build", ""),
            "soul_id": (b.get("soul") or {}).get("id", ""), "hero": assets.get("hero", ""),
            "sheet_3panel": assets.get("sheet_3panel", ""), "sheet_5view": assets.get("sheet_5view", ""),
            "images": sum(p.suffix.lower() in IMAGE_EXT for p in files),
            "videos": sum(p.suffix.lower() in VIDEO_EXT for p in files),
            "montage": sum(1 for p in files if STAGES["montage"] in p.parts),
            "runs": len(mine), "keep_rate": f"{len(keeps)}/{len(graded)}" if graded else "",
            "last_run": max((r.get("date", "") for r in mine), default=""),
            "created_by": b.get("created_by", ""), "created": b.get("created", ""), "folder": str(adir),
        })
    with open(registry, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=REGISTRY_FIELDS)
        w.writeheader()
        w.writerows(rows)
    agency.refresh_console()  # console data + PROJECTS/TIME views follow every change
    return {"run_log": str(run_log), "registry": str(registry), "runs": len(records), "avatars": len(rows),
            "recipes": status}


# --------------------------------------------------------------------------- commands: setup / doctor / new

def cmd_setup(a):
    cfg = load_config()
    if a.team_root:
        team = Path(a.team_root).expanduser()
        if not team.exists():
            fail(f"Team folder not found: {team}")
        cfg["team_root"] = str(team)
        for key, sub in (("output_root", "Outputs"), ("library_root", "Library"), ("brands_root", "Library/Brands"),
                         ("recipes_root", "Library/Recipes")):
            (team / sub).mkdir(parents=True, exist_ok=True)
            cfg[key] = str(team / sub)
        for sub in (INBOX_DIR, "References", "Processed"):
            (team / "Library" / sub).mkdir(parents=True, exist_ok=True)
        agency.setup_team(team, cfg)
    if a.output_root:
        root = Path(a.output_root).expanduser()
        if not root.exists():
            if not root.parent.exists():
                fail(f"Parent folder does not exist: {root.parent}")
            root.mkdir(parents=True)
        cfg["output_root"] = str(root)
    if a.engine:
        cfg["engine"] = a.engine
    if a.user:
        cfg["user"] = a.user
    if a.hf_bin:
        cfg["hf_bin"] = a.hf_bin
    if a.quality_mode:
        cfg["quality_mode"] = a.quality_mode
    cfg.setdefault("engine", "cli")
    cfg.setdefault("quality_mode", "ask")
    save_config(cfg)
    root = cfg.get("output_root")
    out({"ok": True, "config_path": str(CONFIG_PATH), "config": cfg,
         "drive_synced_guess": is_drive_path(Path(root)) if root else None})


def ffmpeg_bin() -> str | None:
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg  # type: ignore
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def cmd_doctor(a):
    cfg = load_config()
    report = {"python": sys.version.split()[0], "config_path": str(CONFIG_PATH), "config": cfg}
    try:
        import PIL  # type: ignore
        report["pillow"] = PIL.__version__
    except ImportError:
        report["pillow"] = None
    report["ffmpeg"] = ffmpeg_bin()
    binary = find_hf_bin(cfg)
    report["higgsfield_bin"] = binary
    if binary:
        code, so, se = hf(["version"], timeout=60, cfg=cfg)
        report["higgsfield_version"] = (so or se).strip().splitlines()[0] if (so or se).strip() else None
        code, so, se = hf(["account", "status", "--json"], timeout=60, cfg=cfg)
        text = (so + se).strip()
        report["higgsfield_account"] = parse_json_loose(so) if code == 0 else None
        report["higgsfield_ready"] = code == 0
        c2, so2, _ = hf(["workspace", "list", "--json"], timeout=60, cfg=cfg)
        if c2 == 0:
            ws = parse_json_loose(so2)
            ws = ws if isinstance(ws, list) else (ws or {}).get("workspaces", [])
            report["higgsfield_workspaces"] = [{k: w.get(k) for k in ("id", "name", "plan_type", "credits", "is_selected")} for w in ws]
            sel = [w for w in ws if w.get("is_selected")]
            if sel and sel[0].get("plan_type") == "free":
                report["higgsfield_warning"] = ("You are on a FREE workspace (few credits, no premium models). Ask the team "
                                                "owner to invite you to the paid workspace, then select it.")
        if code != 0:
            report["higgsfield_problem"] = text[:400]
            if "workspace" in text.lower():
                report["next_step"] = "Run: higgsfield auth login  →  higgsfield workspace list  →  higgsfield workspace set <id>"
            else:
                report["next_step"] = "Run: higgsfield auth login"
    root = cfg.get("output_root")
    if root:
        rp = Path(root)
        report["output_root_exists"] = rp.exists()
        report["output_root_writable"] = os.access(rp, os.W_OK) if rp.exists() else False
        report["drive_synced_guess"] = is_drive_path(rp)
    else:
        report["output_root_exists"] = False
        report["next_step_folder"] = "Ask the user for the Drive folder, then: studio.py setup --output-root \"<path>\""
    out({"ok": True, **report})


def drive_roots() -> list[Path]:
    """Google Drive for desktop mount points on this computer (Windows drive letters, macOS CloudStorage)."""
    names = ("My Drive", "Mi unidad", "Shared drives", "Unidades compartidas", ".shortcut-targets-by-id")
    bases: list[Path] = []
    if os.name == "nt":
        for letter in "DEFGHIJKLMNOPQRSTUVWXYZ":
            base = Path(f"{letter}:/")
            try:
                if base.exists() and any((base / n).exists() for n in names):
                    bases.append(base)
            except OSError:
                continue
    else:
        bases += [Path(p) for p in glob.glob(str(Path.home() / "Library" / "CloudStorage" / "GoogleDrive-*"))]
        if Path("/Volumes/GoogleDrive").exists():
            bases.append(Path("/Volumes/GoogleDrive"))
    roots = []
    for base in bases:
        for n in names:
            if (base / n).exists():
                roots.append(base / n)
    return roots


def cmd_drive_roots(a):
    out({"ok": True, "roots": [str(r) for r in drive_roots()]})


def cmd_find_folder(a):
    """Find folders by (part of) their name inside Google Drive, depth-limited so streaming drives stay fast."""
    import time
    query = a.name.lower()
    deadline = time.time() + a.seconds
    hits = []
    for root in drive_roots():
        stack = [(root, 0)]
        while stack and len(hits) < 25 and time.time() < deadline:
            folder, depth = stack.pop()
            try:
                entries = [e for e in os.scandir(folder) if e.is_dir()]
            except OSError:
                continue
            for e in entries:
                if query in e.name.lower():
                    hits.append(e.path)
                if depth < a.depth and not e.name.startswith((".tmp", "$")):
                    stack.append((Path(e.path), depth + 1))
    out({"ok": True, "query": a.name, "matches": hits, "timed_out": time.time() >= deadline})


def cmd_new(a):
    cfg = load_config()
    root = output_root(cfg, a.root)
    slug = a.slug or slugify(f"{a.name} {a.client or ''}")
    adir = root / slug
    if (adir / "avatar.json").exists() and not a.force:
        fail(f"Avatar already exists: {adir}", folder=str(adir))
    for sub in STAGES.values():
        (adir / sub).mkdir(parents=True, exist_ok=True)
    (adir / "_runs").mkdir(exist_ok=True)
    bible = read_json(TEMPLATE_BIBLE) if TEMPLATE_BIBLE.exists() else {}
    bible.pop("_comment", None)
    if a.bible:
        bible = deep_merge(bible, read_json(Path(a.bible)))
    bible.update({
        "id": slug, "name": a.name, "client": a.client or bible.get("client", ""),
        "status": bible.get("status") or "draft",
        "created": now_iso(), "created_by": cfg.get("user") or os.environ.get("USERNAME", ""),
        "updated": now_iso(),
    })
    write_json(adir / "avatar.json", bible)
    views = rebuild_views(root)
    out({"ok": True, "avatar": slug, "folder": str(adir), "bible": str(adir / "avatar.json"), "views": views})


def cmd_bible(a):
    adir = avatar_dir(a.avatar)
    path = adir / "avatar.json"
    bible = read_json(path)
    if a.merge:
        bible = deep_merge(bible, read_json(Path(a.merge)))
    for item in a.set or []:
        key, value = item.split("=", 1)
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            pass
        node = bible
        parts = key.split(".")
        for p in parts[:-1]:
            node = node.setdefault(p, {})
        node[parts[-1]] = value
    if a.merge or a.set:
        bible["updated"] = now_iso()
        write_json(path, bible)
        rebuild_views(adir.parent)
    out({"ok": True, "bible": bible, "path": str(path)})


# --------------------------------------------------------------------------- quality mode: test vs final tiers

QUALITY_MODES = ("test", "final")
# role -> mode -> model + params. "fallback" is tried when the paid workspace's plan gates the first model.
QUALITY_TIERS = {
    "hero": {
        "what": "new face / hero options of a person",
        "test": {"model": "text2image_soul_v2", "params": {"quality": "1.5k", "aspect_ratio": "3:4"}, "n": 4,
                 "note": "0.12 cr each. Explore faces fast."},
        "final": {"model": "text2image_soul_v2", "params": {"quality": "2k", "aspect_ratio": "3:4"}, "n": 2,
                  "finish": "upscale", "note": "Use --soul-id when the avatar has one."},
    },
    "product": {
        "what": "product packshot or model + product with exact label text (multi-reference)",
        "test": {"model": "nano_banana_pro", "params": {"resolution": "1k", "aspect_ratio": "4:5"}, "n": 2,
                 "note": "2 cr. Check the label text before going final."},
        "final": {"model": "nano_banana_pro", "params": {"resolution": "4k", "aspect_ratio": "4:5"}, "n": 1,
                  "note": "4 cr. If 4k looks soft, render 2k and upscale."},
    },
    "angle": {
        "what": "same person in a new angle, pose or scene (hero + product refs)",
        "test": {"model": "seedream_5_0_flash", "params": {"resolution": "1k"}, "n": 3, "note": "0.5 cr."},
        "final": {"model": "seedream_v5_pro", "params": {"resolution": "2k"}, "n": 2, "finish": "upscale",
                  "fallback": [{"model": "nano_banana_pro", "params": {"resolution": "2k"}},
                               {"model": "seedream_5_0_flash", "params": {"resolution": "2k"}}],
                  "note": "seedream_v5_pro needs the Basic plan or higher."},
    },
    "edit": {
        "what": "change ONE thing in an existing image, keep everything else",
        "test": {"model": "seedream_5_0_flash", "params": {"resolution": "1k"}, "n": 2},
        "final": {"model": "seedream_v5_pro", "params": {"resolution": "2k"}, "n": 1,
                  "fallback": [{"model": "nano_banana_pro", "params": {"resolution": "2k"}}]},
    },
    "text": {
        "what": "design or text-heavy image (poster, card, layout)",
        "test": {"model": "gpt_image_2_5", "params": {"quality": "medium", "resolution": "1k"}, "n": 2},
        "final": {"model": "gpt_image_2_5", "params": {"quality": "high", "resolution": "2k"}, "n": 1,
                  "note": "quality xhigh / max exist for key visuals (more credits, unverified)."},
    },
    "i2v": {
        "what": "animate a still / make the avatar talk (image to video)",
        "test": {"model": "kling3_0_turbo", "params": {"resolution": "720p", "duration": "5"}, "n": 2},
        "final": {"model": "kling3_0", "params": {"mode": "pro", "duration": "5", "sound": "on"}, "n": 1,
                  "note": "mode=4k exists for hero spots."},
    },
    "video": {
        "what": "multi-reference or text-to-video, longer beats (4-30 s)",
        "test": {"model": "seedance_2_5", "params": {"resolution": "480p"}, "n": 1,
                 "note": "draft=true halves the cost (unverified). Not in Starter/Basic plans."},
        "final": {"model": "seedance_2_5", "params": {"resolution": "1080p"}, "n": 1, "finish": "video_upscale",
                  "fallback": [{"model": "seedance_2_0", "params": {"resolution": "1080p", "bitrate_mode": "high"}}]},
    },
    "upscale": {
        "what": "finish a keeper image",
        "test": None,
        "final": {"model": "bytedance_image_upscale", "params": {"resolution": "4k"}, "n": 1,
                  "note": "Alt: topaz_image variant='High Fidelity V2' face_enhancement=true ('Text Refine' for labels)."},
    },
    "video_upscale": {
        "what": "finish a keeper video",
        "test": None,
        "final": {"model": "bytedance_video_upscale", "params": {"preset": "aigc", "resolution": "4k"}, "n": 1},
    },
}
MODE_RULES = {
    "test": "Cheap models, 1K / 720p / 480p, best-of-3-4, no upscale, quick QC. For exploring and internal reviews.",
    "final": "Best models, 2K-4K / 1080p, Kling pro, upscale keepers, strict QC + benchmark, every format. For clients.",
}


def resolve_quality(a, cfg: dict) -> str | None:
    mode = getattr(a, "quality", None) or cfg.get("quality_mode")
    return mode if mode in QUALITY_MODES else None


def apply_tier(a, cfg: dict):
    """--role R [--quality test|final] fills --model and default params from QUALITY_TIERS (explicit flags win)."""
    a.tier_params = {}
    role = getattr(a, "role", None)
    if not role:
        if not a.model:
            fail("Pass --model, or --role with --quality (see: studio.py tier)")
        return None
    if role not in QUALITY_TIERS:
        fail(f"Unknown role '{role}'", roles=list(QUALITY_TIERS))
    mode = resolve_quality(a, cfg)
    if not mode:
        fail("Quality mode not chosen. Ask the user: Test (cheap) or Final (best)? Then pass --quality test|final.",
             modes=MODE_RULES)
    a.quality = mode
    tier = QUALITY_TIERS[role][mode]
    if tier is None:
        fail(f"'{role}' is a finishing step: only used in final mode")
    if not a.model:
        a.model = tier["model"]
        a.tier_params = dict(tier["params"])
    return tier


def cmd_tier(a):
    cfg = load_config()
    if a.role:
        if a.role not in QUALITY_TIERS:
            fail(f"Unknown role '{a.role}'", roles=list(QUALITY_TIERS))
        modes = [a.mode] if a.mode else list(QUALITY_MODES)
        res = {}
        for m in modes:
            t = QUALITY_TIERS[a.role][m]
            res[m] = None if t is None else {**t, "cli": " ".join(f"--param {k}={v}" for k, v in t["params"].items())}
        out({"ok": True, "role": a.role, "what": QUALITY_TIERS[a.role]["what"], "tiers": res,
             "default_mode": cfg.get("quality_mode", "ask")})
    table = [{"role": r, "what": t["what"],
              "test": t["test"] and f"{t['test']['model']} {t['test']['params']}",
              "final": t["final"] and f"{t['final']['model']} {t['final']['params']}"} for r, t in QUALITY_TIERS.items()]
    out({"ok": True, "default_mode": cfg.get("quality_mode", "ask"), "modes": MODE_RULES, "roles": table})


# --------------------------------------------------------------------------- commands: engine

def cmd_models(a):
    args = ["model", "list", "--json"] + (["--video"] if a.video else []) + (["--image"] if a.image_only else [])
    if a.get:
        args = ["model", "get", a.get, "--json"]
    code, so, se = hf(args, timeout=120)
    if code != 0:
        fail("Higgsfield CLI error", detail=(so + se).strip()[:800])
    out({"ok": True, "result": parse_json_loose(so)})


def cmd_cost(a):
    apply_tier(a, load_config())
    args, meta, refs = build_hf_args(a)
    code, so, se = hf(["generate", "cost", a.model, *args, "--json"], timeout=300)
    if code != 0:
        fail("Higgsfield cost error", detail=(so + se).strip()[:800])
    parsed = parse_json_loose(so)
    out({"ok": True, "model": a.model, "credits": extract_cost(parsed), "raw": parsed})


def engine_cost(obj) -> float | None:
    """Credits the engine says it charged (strict keys only, sane range)."""
    for key, value in walk(obj):
        if (key or "").lower() in ("credits_cost", "credits_used", "credits_spent", "credits_charged", "cost_credits") \
                and isinstance(value, (int, float)) and 0 <= value < 1000:
            return float(value)
    return None


def try_quote(model: str, params: dict, cfg: dict | None = None) -> float | None:
    """Free price check (`generate cost`). None when the CLI is missing, logged out or the model is unknown."""
    try:
        if not find_hf_bin(cfg):
            return None
        args = ["generate", "cost", model, "--prompt", "quote", "--json"]
        for k, v in (params or {}).items():
            args += [f"--{k}", str(v)]
        code, so, _ = hf(args, timeout=120, cfg=cfg)
        return extract_cost(parse_json_loose(so)) if code == 0 else None
    except (SystemExit, Exception):
        return None


def generate_once(a, cfg: dict, adir: Path, folder: Path, cmd: list[str], meta: dict, refs: list[str]) -> dict:
    import time
    record = base_record(a, adir, "cli", a.model, meta["prompt"], meta["params"], refs)
    timeout_s = int(re.sub(r"\D", "", a.timeout) or 20) * 60 + 120
    t0 = time.time()
    code, so, se = hf(cmd, timeout=timeout_s, cfg=cfg)
    record["gen_seconds"] = round(time.time() - t0, 1)
    parsed = parse_json_loose(so)
    record["job_ids"] = extract_ids(parsed)
    urls = extract_media_urls(parsed, so)
    if code != 0 and not urls:
        record["notes"] = ("ENGINE ERROR: " + (so + se).strip())[:1000]
        record["verdict"] = "error"
        record["cost_credits"], record["cost_source"] = 0, "failed (not charged)"
        store_run(adir, record)
        return {"ok": False, "run_id": record["run_id"], "detail": (so + se).strip()[:800]}
    if not urls:
        for jid in record["job_ids"][:4]:
            c2, so2, _ = hf(["generate", "get", jid, "--json"], timeout=120, cfg=cfg)
            if c2 == 0:
                urls += extract_media_urls(parse_json_loose(so2), so2)
    record["result_urls"] = urls
    files = []
    shot = a.shot + (f"-v{record['version']}" if record["version"] > 1 else "")
    for k, url in enumerate(urls, start=1):
        default_ext = ".mp4" if a.stage == "video" else ".png"
        dest = name_for(folder, shot, a.model, ext_from_url(url, default_ext), k if len(urls) > 1 else None)
        try:
            download(url, dest)
            files.append(rel(dest, adir))
        except Exception as exc:  # keep the URL so nothing is lost
            record["notes"] += f" download failed for {url}: {exc};"
    record["files"] = files
    charged = engine_cost(parsed)
    if charged is not None:
        record["cost_credits"], record["cost_source"] = charged, "engine"
    elif a.cost is not None:
        record["cost_credits"], record["cost_source"] = a.cost, getattr(a, "cost_source", "") or "user"
    store_run(adir, record)
    return {"ok": True, "run_id": record["run_id"], "files": [str(adir / f) for f in files], "urls": urls,
            "job_ids": record["job_ids"], "cost_credits": record.get("cost_credits"),
            "raw": parsed if not files else None}


def cmd_run(a):
    cfg = load_config()
    adir = avatar_dir(a.avatar, cfg)
    folder = stage_folder(adir, a.stage, a.shoot, create=not a.dry_run)
    explicit_model = bool(a.model)
    tier = apply_tier(a, cfg)
    args, meta, refs = build_hf_args(a)
    cmd = ["generate", "create", a.model, *args, "--wait", "--wait-timeout", a.timeout, "--json"]
    lint = lint_prompt(meta["prompt"], a.type, a.model, refs, meta["params"], adir) if meta["prompt"] else None
    if lint and lint["errors"] and not a.skip_lint:
        fail("Prompt failed the pre-flight lint (fix it or pass --skip-lint)", lint=lint)
    # multi-client safety: the active project must belong to this avatar's client
    project = active_project(a, cfg)
    avatar_client = (read_json(adir / "avatar.json").get("client") or "").lower()
    if project and avatar_client:
        owner = agency.find_client(project["client"], cfg, required=False) or {}
        names = {project["client"], (project.get("client_name") or "").lower(), (owner.get("code") or "").lower(),
                 *[b.lower() for b in owner.get("brands", [])]}
        if avatar_client not in names and slugify(avatar_client) not in names:
            fail(f"The active project {project['id']} is for {project.get('client_name')}, but this avatar is for "
                 f"{avatar_client.upper()}. Pass --project <the right one> (project-list) or project-use none.")
    # identical generation already made? reuse it instead of paying again
    dup = agency.find_duplicate(output_root(cfg), agency.prompt_hash(a.model, meta["prompt"], meta["params"], refs))
    if dup and not a.again:
        fail("This exact generation (same model, prompt, settings and references) already exists. Reuse it, or "
             "pass --again if a new take is really wanted.", duplicate_of=dup["run_id"], files=dup.get("files"))
    if a.cost is None:  # always know the price before spending: the quote is free
        a.cost = try_quote(a.model, meta["params"], cfg)
        a.cost_source = "quote" if a.cost is not None else ""
    total_cost = (a.cost or 0) * a.n
    budget = budget_check(adir, total_cost, cfg, project)
    if budget["blocked"] and not a.over_budget_ok:
        fail("This run would exceed the budget (ask the user, then pass --over-budget-ok)", budget=budget)
    quality = {"mode": a.quality, "role": a.role, "model": a.model, "params": meta["params"],
               "finish": (tier or {}).get("finish")} if tier else None
    if a.dry_run:
        preview = [c if len(c) < 120 else c[:117] + "..." for c in cmd]
        out({"ok": True, "dry_run": True, "binary": find_hf_bin(cfg), "command": preview, "n": a.n,
             "destination": str(folder), "prompt_chars": len(meta["prompt"]), "lint": lint, "budget": budget,
             "quality": quality, "quote_credits": a.cost, "quote_total": round(total_cost, 2),
             "project": (project or {}).get("id")})
    results = [generate_once(a, cfg, adir, folder, cmd, meta, refs) for _ in range(a.n)]
    ok = [r for r in results if r["ok"]]
    # plan-gated model (fails fast, costs nothing) -> next model of the same tier
    gated = lambda rs: any("plan_required" in (r.get("detail") or "") for r in rs)
    for fb in ((tier or {}).get("fallback") or []) if not ok and not explicit_model else []:
        if not gated(results):
            break
        a.model, a.tier_params = fb["model"], dict(fb["params"])
        args, meta, refs = build_hf_args(a)
        if getattr(a, "cost_source", "") == "quote":  # re-price for the fallback model
            a.cost = try_quote(a.model, meta["params"], cfg)
        cmd = ["generate", "create", a.model, *args, "--wait", "--wait-timeout", a.timeout, "--json"]
        a.notes = (a.notes + " " if a.notes else "") + "fallback: first model is plan-gated"
        results = [generate_once(a, cfg, adir, folder, cmd, meta, refs) for _ in range(a.n)]
        ok = [r for r in results if r["ok"]]
        quality = {**(quality or {}), "model": a.model, "params": meta["params"], "fallback_used": True}
    if not ok:
        fail("Generation failed", runs=results)
    if a.n == 1:
        out({**ok[0], "lint": lint, "quality": quality})
    out({"ok": True, "n": a.n, "runs": results, "lint": lint, "quality": quality,
         "next": "Send all files to the avatar-qc agent, keep the best (best-of-N), record verdicts with `qc`."})


def cmd_soul(a):
    adir = avatar_dir(a.avatar)
    images = []
    for pattern in a.images:
        images += sorted(glob.glob(pattern)) or [pattern]
    images = [i for i in images if Path(i).suffix.lower() in IMAGE_EXT or re.fullmatch(r"[0-9a-fA-F-]{32,36}", i)]
    if not 5 <= len(images) <= 20:
        fail(f"Soul ID needs 5–20 images, got {len(images)}")
    bible = read_json(adir / "avatar.json")
    args = ["soul-id", "create", "--name", a.name or bible.get("name", adir.name), "--soul-2" if not a.cinematic else "--soul-cinematic"]
    for i in images:
        args += ["--image", i]
    if a.dry_run:
        out({"ok": True, "dry_run": True, "args": args})
    code, so, se = hf(args + ["--json"], timeout=600)
    parsed = parse_json_loose(so)
    if code != 0:
        fail("Soul ID creation failed", detail=(so + se).strip()[:800])
    ids = extract_ids(parsed)
    soul_id = ids[0] if ids else None
    if soul_id and not a.no_wait:
        hf(["soul-id", "wait", soul_id], timeout=3600)
    bible.setdefault("soul", {}).update({"id": soul_id, "model": "soul-cinematic" if a.cinematic else "soul-2",
                                          "trained_on": [rel(Path(i), adir) for i in images], "created": now_iso()})
    bible["updated"] = now_iso()
    write_json(adir / "avatar.json", bible)
    rebuild_views(adir.parent)
    out({"ok": True, "soul_id": soul_id, "raw": parsed})


# --------------------------------------------------------------------------- commands: import / qc / views

def cmd_import(a):
    adir = avatar_dir(a.avatar)
    folder = stage_folder(adir, a.stage, a.shoot)
    prompt = Path(a.prompt_file).read_text(encoding="utf-8").strip() if a.prompt_file else (a.prompt or "")
    params = dict(p.split("=", 1) for p in (a.param or []))
    record = base_record(a, adir, a.engine, a.model or "unknown", prompt, params, a.ref or [])
    files = []
    sources = list(a.files or [])
    for k, url in enumerate(a.url or [], start=1):
        tmp = Path(tempfile.mkdtemp()) / f"dl{k}{ext_from_url(url, '.png')}"
        download(url, tmp)
        sources.append(str(tmp))
        record["result_urls"].append(url)
    for k, src in enumerate(sources, start=1):
        sp = Path(src)
        if not sp.exists():
            fail(f"File not found: {src}")
        dest = name_for(folder, a.shot, a.model or a.engine, sp.suffix.lower(), k if len(sources) > 1 else None)
        (shutil.move if a.move else shutil.copy2)(str(sp), dest)
        files.append(rel(dest, adir))
    record["files"] = files
    if a.cost is not None:
        record["cost_credits"], record["cost_source"] = a.cost, "user"
    store_run(adir, record)
    out({"ok": True, "run_id": record["run_id"], "files": [str(adir / f) for f in files]})


def cmd_qc(a):
    adir = avatar_dir(a.avatar)
    path = adir / "_runs" / f"{a.run}.json"
    if not path.exists():
        fail(f"Run not found: {a.run}")
    rec = read_json(path)
    for item in a.check or []:
        k, v = item.split("=", 1)
        if k not in QC_CHECKS:
            fail(f"Unknown check '{k}'. Use: {', '.join(QC_CHECKS)}")
        rec.setdefault("qc", {})[k] = v
    rec["verdict"] = a.verdict
    if a.fix:
        rec["fix_id"] = a.fix
    if a.notes:
        rec["notes"] = (rec.get("notes", "") + " " + a.notes).strip()
    rec["qc_date"] = now_iso()
    write_json(path, rec)
    views = rebuild_views(adir.parent)
    out({"ok": True, "run_id": a.run, "verdict": a.verdict, "recipe_status": views["recipes"].get(rec.get("recipe"))})


def cmd_registry(a):
    out({"ok": True, **rebuild_views(output_root(override=a.root))})


def cmd_stats(a):
    root = output_root(override=a.root)
    records = all_records(root)
    status = recipe_status(records)
    table = {}
    for r in records:
        rid = r.get("recipe") or "(none)"
        t = table.setdefault(rid, {"runs": 0, "keep": 0, "fix": 0, "drop": 0, "credits": 0.0})
        t["runs"] += 1
        if r.get("verdict") in ("keep", "fix", "drop"):
            t[r["verdict"]] += 1
        t["credits"] += float(r.get("cost_credits") or 0)
        t["status"] = status.get(rid, "untested")
    out({"ok": True, "recipes": table})


def cmd_find(a):
    root = output_root(override=a.root)
    terms = [t.lower() for t in a.terms]
    hits = []
    for bible_path in sorted(root.glob("*/avatar.json")):
        text = bible_path.read_text(encoding="utf-8")
        if all(t in text.lower() for t in terms):
            b = json.loads(text)
            hits.append({"avatar": b.get("id"), "name": b.get("name"), "client": b.get("client"),
                         "status": b.get("status"), "folder": str(bible_path.parent)})
    out({"ok": True, "matches": hits})


# --------------------------------------------------------------------------- team library: brands, products, recipes, inbox

INBOX_DIR = "Inbox (drop files here)"
TEXT_EXT = (".md", ".txt", ".csv", ".json", ".url", ".html")


def team_path(key: str, cfg: dict | None = None) -> Path:
    cfg = cfg if cfg is not None else load_config()
    if cfg.get(key):
        return Path(cfg[key])
    if key == "library_root" and cfg.get("team_root"):
        return Path(cfg["team_root"]) / "Library"
    if key in ("brands_root", "recipes_root") and cfg.get("team_root"):
        return Path(cfg["team_root"]) / "Library" / ("Brands" if key == "brands_root" else "Recipes")
    fail(f"'{key}' is not set. Run: studio.py setup --team-root \"<Avatar Studio Team path>\"")


def brand_dir(name: str, cfg: dict | None = None) -> Path:
    root = team_path("brands_root", cfg)
    d = root / slugify(name)
    if not (d / "brand.json").exists():
        hits = [p.parent for p in root.glob("*/brand.json") if read_json(p).get("name", "").lower() == name.lower()]
        if hits:
            return hits[0]
    return d


def cmd_brand_new(a):
    d = brand_dir(a.name)
    if (d / "brand.json").exists() and not a.force:
        fail(f"Brand already exists: {d}", folder=str(d))
    (d / "products").mkdir(parents=True, exist_ok=True)
    (d / "logo").mkdir(exist_ok=True)
    brand = {
        "name": a.name, "id": slugify(a.name), "language": a.language or "en", "keyword": a.keyword or "",
        "palette": [c.strip() for c in (a.palette or "").split(",") if c.strip()],
        "fonts": [f.strip() for f in (a.fonts or "").split(",") if f.strip()],
        "tone": a.tone or "", "website": a.website or "", "rules": [], "do_not": [],
        "created": now_iso(), "created_by": load_config().get("user", ""),
    }
    for logo in a.logo or []:
        shutil.copy2(logo, d / "logo" / Path(logo).name)
    write_json(d / "brand.json", brand)
    out({"ok": True, "brand": brand, "folder": str(d)})


def brand_summary(d: Path, cfg: dict) -> dict:
    b = read_json(d / "brand.json")
    products = [read_json(p) for p in sorted((d / "products").glob("*/product.json"))]
    avatars = []
    try:
        for bp in output_root(cfg).glob("*/avatar.json"):
            bb = read_json(bp)
            if bb.get("client", "").lower() in (b["name"].lower(), b["id"]):
                avatars.append({"avatar": bb.get("id"), "name": bb.get("name"), "status": bb.get("status"),
                                "hero": str(bp.parent / bb.get("assets", {}).get("hero", "")) if bb.get("assets", {}).get("hero") else ""})
    except SystemExit:
        pass
    return {"brand": b, "products": products, "avatars": avatars, "folder": str(d),
            "logos": [str(p) for p in (d / "logo").glob("*") if p.is_file()]}


def cmd_brand_list(a):
    cfg = load_config()
    root = team_path("brands_root", cfg)
    out({"ok": True, "brands": [brand_summary(p.parent, cfg) for p in sorted(root.glob("*/brand.json"))]})


def cmd_brand_show(a):
    cfg = load_config()
    d = brand_dir(a.brand, cfg)
    if not (d / "brand.json").exists():
        fail(f"Brand not found: {a.brand}")
    out({"ok": True, **brand_summary(d, cfg)})


def cmd_brand_set(a):
    d = brand_dir(a.brand)
    path = d / "brand.json"
    if not path.exists():
        fail(f"Brand not found: {a.brand}")
    b = read_json(path)
    for item in a.set or []:
        k, v = item.split("=", 1)
        try:
            v = json.loads(v)
        except json.JSONDecodeError:
            pass
        b[k] = v
    for rule in a.add_rule or []:
        b.setdefault("rules", []).append(rule)
    for rule in a.add_do_not or []:
        b.setdefault("do_not", []).append(rule)
    b["updated"] = now_iso()
    write_json(path, b)
    out({"ok": True, "brand": b})


def cmd_product_add(a):
    d = brand_dir(a.brand)
    if not (d / "brand.json").exists():
        fail(f"Brand not found: {a.brand}. Create it first with brand-new.")
    pd = d / "products" / slugify(a.name)
    pd.mkdir(parents=True, exist_ok=True)
    images = []
    for img in a.image or []:
        dest = pd / Path(img).name
        if Path(img).resolve() != dest.resolve():
            shutil.copy2(img, dest)
        images.append(dest.name)
    label = a.label or ""
    product = {
        "name": a.name, "id": slugify(a.name), "brand": read_json(d / "brand.json")["name"],
        "status": a.status, "label_text": label, "description": a.description or "", "images": images,
        "lock": ("Use the attached product image as the absolute source of truth for the product. Preserve the exact "
                 "design, proportions, colours, materials, label text"
                 + (f' ("{label}")' if label else "") + " and packaging. Do not redesign it. Do not invent text."),
        "updated": now_iso(),
    }
    write_json(pd / "product.json", product)
    out({"ok": True, "product": product, "folder": str(pd)})


def cmd_recipe_add(a):
    root = team_path("recipes_root")
    root.mkdir(parents=True, exist_ok=True)
    rid = a.id.upper()
    prompt = Path(a.prompt_file).read_text(encoding="utf-8") if a.prompt_file else (a.prompt or "")
    recipe = {"id": rid, "title": a.title, "job": a.job, "model": a.model or "", "params": dict(p.split("=", 1) for p in (a.param or [])),
              "prompt_template": prompt, "source": a.source or "", "benchmark": "", "notes": a.notes or "",
              "status": "untested", "added_by": load_config().get("user", ""), "added": now_iso()}
    if a.benchmark:
        dest = root / f"{slugify(rid)}-benchmark{Path(a.benchmark).suffix.lower()}"
        shutil.copy2(a.benchmark, dest)
        recipe["benchmark"] = dest.name
    write_json(root / f"{slugify(rid)}.json", recipe)
    out({"ok": True, "recipe": recipe})


def cmd_recipe_list(a):
    root = team_path("recipes_root")
    recipes = [read_json(p) for p in sorted(root.glob("*.json")) if p.name != "proven-prompts.json"]
    try:
        status = recipe_status(all_records(output_root()))
    except SystemExit:
        status = {}
    for r in recipes:
        r["status"] = status.get(r["id"], r.get("status", "untested"))
        r.pop("prompt_template", None) if not a.full else None
    out({"ok": True, "recipes": recipes})


def cmd_library(a):
    """Everything Claude should load at the start of a request: inbox items, house-rules cache, brands, recipes."""
    cfg = load_config()
    lib = team_path("library_root", cfg)
    inbox = lib / INBOX_DIR
    items = []
    if inbox.exists():
        for p in sorted(inbox.rglob("*")):
            if p.is_file() and not p.name.startswith((".", "~$")):
                kind = ("google-doc" if p.suffix in (".gdoc", ".gsheet", ".gslides") else
                        "image" if p.suffix.lower() in IMAGE_EXT else "video" if p.suffix.lower() in VIDEO_EXT else
                        "pdf" if p.suffix.lower() == ".pdf" else "text" if p.suffix.lower() in TEXT_EXT else "other")
                item = {"file": str(p), "kind": kind, "modified": dt.datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds")}
                if kind == "text" and p.stat().st_size < 20000:
                    item["text"] = p.read_text(encoding="utf-8", errors="replace")
                items.append(item)
    rules_cache = lib / "HOUSE_RULES.md"
    brands = [brand_summary(p.parent, cfg) for p in sorted(team_path("brands_root", cfg).glob("*/brand.json"))]
    recipes_root = team_path("recipes_root", cfg)
    out({"ok": True, "library": str(lib), "inbox": items,
         "house_rules_cache": rules_cache.read_text(encoding="utf-8") if rules_cache.exists() else "",
         "house_rules_cache_updated": (dt.datetime.fromtimestamp(rules_cache.stat().st_mtime).isoformat(timespec="seconds")
                                       if rules_cache.exists() else None),
         "brands": [{"name": b["brand"]["name"], "products": [p["name"] for p in b["products"]],
                     "avatars": [x["name"] for x in b["avatars"]], "rules": b["brand"].get("rules", []),
                     "do_not": b["brand"].get("do_not", [])} for b in brands],
         "recipes": [p.stem for p in sorted(recipes_root.glob("*.json")) if p.name != "proven-prompts.json"],
         "references": [str(p) for p in sorted((lib / "References").glob("*")) if p.is_file()][:60]})


def cmd_library_done(a):
    """File a processed inbox item under Processed/YYYY-MM and log what was learned. Never deletes."""
    lib = team_path("library_root")
    src = Path(a.file)
    if not src.exists():
        fail(f"File not found: {src}")
    dest_dir = lib / "Processed" / dt.date.today().strftime("%Y-%m")
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / src.name
    if a.keep_in_references and src.suffix.lower() in IMAGE_EXT:
        dest = lib / "References" / src.name
    shutil.move(str(src), dest)
    log = lib / "LIBRARY_LOG.md"
    line = f"- {dt.date.today().isoformat()} · {load_config().get('user', '')} · {src.name} → {a.learned}\n"
    with open(log, "a", encoding="utf-8") as fh:
        if log.stat().st_size == 0 if log.exists() else True:
            fh.write("# Library log (newest at the bottom)\n\n")
        fh.write(line)
    out({"ok": True, "moved_to": str(dest), "logged": line.strip()})


def cmd_rules_cache(a):
    """Save the compiled house rules (from the Google Doc + chat) so every machine can load them offline."""
    lib = team_path("library_root")
    text = Path(a.file).read_text(encoding="utf-8") if a.file else sys.stdin.read()
    (lib / "HOUSE_RULES.md").write_text(text, encoding="utf-8")
    out({"ok": True, "saved": str(lib / "HOUSE_RULES.md"), "chars": len(text)})


# --------------------------------------------------------------------------- quality gate: prompt lint

BANNED = ("cinematic", "8k", "flawless", "perfect skin", "ultra-detailed", "ultra detailed", "hyperrealistic",
          "hyper-realistic", "masterpiece", "stunning", "beautiful lighting", "award-winning", "trending on")
PEOPLE_HINTS = ("woman", "man", "model", "person", "face", "skin", "girl", "boy", "she ", "he ", "her ", "his ")


def lint_prompt(prompt: str, ptype: str, model: str, refs: list[str], params: dict, adir: Path | None = None) -> dict:
    p = prompt.lower()
    errors, warnings, passes = [], [], []
    for w in BANNED:
        if re.search(r"\b" + re.escape(w) + r"\b", p):
            errors.append(f'banned word "{w}": name the lens, light and Kelvin instead')
    people = any(h in p for h in PEOPLE_HINTS)
    if people and ptype in ("T1", "T3", "T2", ""):
        if not re.search(r"pores|unretouched|no (plastic )?smoothing|realism", p):
            warnings.append("people prompt without a realism lock (add the short or full realism block)")
        else:
            passes.append("realism lock present")
    if refs and not re.search(r"@?image ?[0-9]|image0|reference|source of truth", p):
        warnings.append("references attached but the prompt never says what each one is for")
    if ptype in ("T3", "T5", "T6", "T7") and adir and (adir / "avatar.json").exists():
        name = read_json(adir / "avatar.json").get("name", "")
        if name and name.split()[0].lower() not in p:
            warnings.append(f"identity line missing: the prompt never names {name}")
        else:
            passes.append("identity named")
    neg = re.findall(r"\bno [a-z\- ]{2,30}", p)
    if len(neg) > 14:
        warnings.append(f"{len(neg)} negatives: keep only the drifts you have seen (positive description first)")
    if any(k in p for k in ("text", "logo")) is False and ptype in ("T1", "T3"):
        warnings.append('say "no text, no logos" unless text is the job')
    dur = params.get("duration")
    beats = re.findall(r"(\d+(?:\.\d+)?)\s*[–\-]\s*(\d+(?:\.\d+)?)\s*s", prompt)
    if dur and beats:
        end = max(float(b[1]) for b in beats)
        if abs(end - float(dur)) > 0.6:
            errors.append(f"time beats end at {end:g} s but duration is {dur} s")
        else:
            passes.append("beats match the duration")
    low_defaults = {"gpt_image_2_5": ("quality", "resolution"), "nano_banana_flash": ("resolution",),
                    "nano_banana_2_1": ("resolution",), "text2image_soul_v2": ("quality",)}
    for need in low_defaults.get(model, ()):
        if need not in params:
            warnings.append(f"{model} defaults to a low {need}: pass --param {need}=… explicitly")
    if len(prompt) > 3500:
        warnings.append(f"prompt is {len(prompt)} chars: long prompts dilute; keep the essentials")
    score = max(0, 100 - 25 * len(errors) - 8 * len(warnings))
    return {"score": score, "errors": errors, "warnings": warnings, "passes": passes}


def cmd_lint(a):
    prompt = Path(a.prompt_file).read_text(encoding="utf-8") if a.prompt_file else (a.prompt or "")
    params = dict(p.split("=", 1) for p in (a.param or []))
    adir = avatar_dir(a.avatar) if a.avatar else None
    out({"ok": True, **lint_prompt(prompt, a.type or "", a.model or "", a.ref or [], params, adir)})


# --------------------------------------------------------------------------- credits: budgets + quotes

def budgets_path(cfg: dict | None = None) -> Path:
    return output_root(cfg) / "BUDGETS.json"


def month_spend(cfg: dict | None = None) -> dict:
    cfg = cfg if cfg is not None else load_config()
    month = dt.date.today().strftime("%Y-%m")
    by_brand, by_user, total = {}, {}, 0.0
    for r in all_records(output_root(cfg)):
        if not str(r.get("date", "")).startswith(month):
            continue
        c = float(r.get("cost_credits") or 0)
        total += c
        b = (r.get("client") or "-").lower()
        u = (r.get("user") or "-").lower()
        by_brand[b] = by_brand.get(b, 0) + c
        by_user[u] = by_user.get(u, 0) + c
    return {"month": month, "total": round(total, 2), "by_brand": by_brand, "by_user": by_user}


def budget_check(adir: Path, cost: float, cfg: dict, project: dict | None = None) -> dict:
    path = budgets_path(cfg)
    budgets = read_json(path) if path.exists() else {}
    spend = month_spend(cfg)
    brand = (read_json(adir / "avatar.json").get("client") or "-").lower()
    user = (cfg.get("user") or "-").lower()
    checks, blocked = [], False
    scopes = [("brand", brand, spend["by_brand"].get(brand, 0), (budgets.get("brand") or {}).get(brand)),
              ("user", user, spend["by_user"].get(user, 0), (budgets.get("user") or {}).get(user))]
    if project and project.get("budget_credits"):  # project caps count all-time, not per month
        used = sum(float(r.get("cost_credits") or 0) for r in all_records(output_root(cfg))
                   if (r.get("project") or "").upper() == project["id"].upper())
        scopes.append(("project", project["id"], used, project["budget_credits"]))
    warn_pct = float(agency.settings(cfg).get("budget_warn_pct") or 80) if project else 80.0
    for scope, key, used, limit in scopes:
        if limit is not None:
            after = used + cost
            over = after > float(limit)
            blocked = blocked or over
            checks.append({"scope": scope, "name": key, "limit": limit, "used": round(used, 2), "after_run": round(after, 2),
                           "over": over, "warn": not over and float(limit) > 0 and 100 * after / float(limit) >= warn_pct})
    return {"blocked": blocked, "checks": checks, "month": spend["month"]}


def cmd_budget(a):
    cfg = load_config()
    path = budgets_path(cfg)
    budgets = read_json(path) if path.exists() else {}
    if a.brand and a.monthly is not None:
        budgets.setdefault("brand", {})[a.brand.lower()] = a.monthly
    if a.user and a.monthly is not None:
        budgets.setdefault("user", {})[a.user.lower()] = a.monthly
    if a.monthly is not None:
        write_json(path, budgets)
    spend = month_spend(cfg)
    rows = []
    for scope in ("brand", "user"):
        for name, limit in (budgets.get(scope) or {}).items():
            used = spend[f"by_{scope}"].get(name, 0)
            rows.append({"scope": scope, "name": name, "limit": limit, "used": round(used, 2),
                         "left": round(float(limit) - used, 2), "pct": round(100 * used / float(limit), 1) if float(limit) else None})
    out({"ok": True, "month": spend["month"], "spent_total": spend["total"], "budgets": rows,
         "spend_by_brand": spend["by_brand"], "spend_by_user": spend["by_user"]})


def cmd_quote(a):
    """Price a whole plan before anything runs: one live quote per unique model+params, times the count."""
    plan = read_json(Path(a.spec))
    cfg = load_config()
    cache, lines, total = {}, [], 0.0
    for item in plan.get("items", []):
        if item.get("role") and not item.get("model"):  # {"role": "hero", "mode": "final"} -> tier model + params
            mode = item.get("mode") or plan.get("mode") or cfg.get("quality_mode")
            tier = (QUALITY_TIERS.get(item["role"]) or {}).get(mode) if mode in QUALITY_MODES else None
            if not tier:
                fail(f"No tier for role '{item['role']}' in mode '{mode}'", roles=list(QUALITY_TIERS))
            item["model"] = tier["model"]
            item["params"] = {**tier["params"], **item.get("params", {})}
        model = item["model"]
        params = item.get("params", {})
        key = json.dumps([model, params], sort_keys=True)
        if key not in cache:
            args = ["generate", "cost", model, "--prompt", item.get("prompt", "quote"), "--json"]
            for k, v in params.items():
                args += [f"--{k}", str(v)]
            code, so, se = hf(args, timeout=120)
            cache[key] = extract_cost(parse_json_loose(so)) if code == 0 else None
            if code != 0:
                item["error"] = (so + se).strip()[:200]
        unit = cache[key]
        count = int(item.get("count", 1))
        sub = (unit or 0) * count
        total += sub
        lines.append({"label": item.get("label", model), "model": model, "params": params, "count": count,
                      "unit_credits": unit, "credits": round(sub, 2), "error": item.get("error")})
    out({"ok": True, "mode": plan.get("mode"), "lines": lines, "total_credits": round(total, 2),
         "note": "Quotes do not reveal plan gates; a gated model fails fast at run time and costs nothing."})


# --------------------------------------------------------------------------- learning: ratings + proven prompt library

def cmd_rate(a):
    adir = avatar_dir(a.avatar)
    path = adir / "_runs" / f"{a.run}.json"
    if not path.exists():
        fail(f"Run not found: {a.run}")
    rec = read_json(path)
    rec["user_rating"] = "up" if a.up else "down"
    rec["verdict"] = "keep" if a.up else "drop"
    if a.note:
        rec["notes"] = (rec.get("notes", "") + " USER: " + a.note).strip()
    rec["rated_by"] = load_config().get("user", "")
    rec["rated"] = now_iso()
    write_json(path, rec)
    views = rebuild_views(adir.parent)
    out({"ok": True, "run": a.run, "rating": rec["user_rating"], "recipe_status": views["recipes"].get(rec.get("recipe"))})


def cmd_learn(a):
    """Export the best prompt per recipe (keeps, preferring 👍) to Library/Recipes/proven-prompts.json + PROVEN_PROMPTS.md."""
    cfg = load_config()
    records = all_records(output_root(cfg))
    status = recipe_status(records)
    best = {}
    for r in records:
        rid = r.get("recipe")
        if not rid or r.get("verdict") != "keep" or not r.get("prompt"):
            continue
        score = (2 if r.get("user_rating") == "up" else 1, r.get("date", ""))
        if rid not in best or score > best[rid][0]:
            best[rid] = (score, r)
    entries = []
    for rid, (_, r) in sorted(best.items()):
        entries.append({"recipe": rid, "status": status.get(rid, "untested"), "model": r.get("model"), "params": r.get("params"),
                        "prompt": r.get("prompt"), "example": f'{r.get("avatar")}/{(r.get("files") or [""])[0]}',
                        "user_rating": r.get("user_rating", ""), "from_run": r.get("run_id")})
    root = team_path("recipes_root", cfg)
    write_json(root / "proven-prompts.json", {"updated": now_iso(), "recipes": entries})
    md = ["# Proven prompts (auto-generated by Avatar Studio)", "",
          "Best keeper per recipe. 👍 from a person beats an automatic QC keep. Status `proven` = 3+ keeps.", ""]
    for e in entries:
        md += [f"## {e['recipe']} · {e['status']} · {e['model']}", f"Example: `{e['example']}` {'👍' if e['user_rating'] == 'up' else ''}",
               "", "```", e["prompt"], "```", ""]
    (root / "PROVEN_PROMPTS.md").write_text("\n".join(md), encoding="utf-8")
    out({"ok": True, "recipes": len(entries), "files": [str(root / "proven-prompts.json"), str(root / "PROVEN_PROMPTS.md")]})


# --------------------------------------------------------------------------- commands: images (Pillow)

def need_pil():
    try:
        from PIL import Image, ImageDraw, ImageFont, ImageOps  # noqa: F401
    except ImportError:
        fail("Pillow is required: python -m pip install --user pillow")


def font(size: int, bold: bool = True):
    from PIL import ImageFont
    candidates = (["Montserrat-ExtraBold.ttf", "Inter-Black.ttf", "Inter-Bold.ttf", "segoeuib.ttf", "arialbd.ttf",
                   "DejaVuSans-Bold.ttf", "Arial Bold.ttf"] if bold else
                  ["Inter-Regular.ttf", "segoeui.ttf", "arial.ttf", "DejaVuSans.ttf", "Arial.ttf"])
    dirs = [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts", Path.home() / "AppData/Local/Microsoft/Windows/Fonts",
            Path("/Library/Fonts"), Path("/System/Library/Fonts/Supplemental"), Path("/usr/share/fonts/truetype/dejavu")]
    for name in candidates:
        for d in dirs:
            p = d / name
            if p.exists():
                return ImageFont.truetype(str(p), size)
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def cover(img, size):
    from PIL import ImageOps
    return ImageOps.fit(img.convert("RGB"), size, method=3, centering=(0.5, 0.4))


def wrap(draw, text, fnt, max_w):
    words, lines, line = text.split(), [], ""
    for w in words:
        test = (line + " " + w).strip()
        if draw.textlength(test, font=fnt) <= max_w:
            line = test
        else:
            if line:
                lines.append(line)
            line = w
    if line:
        lines.append(line)
    return lines


def cmd_sheet(a):
    need_pil()
    from PIL import Image, ImageDraw
    folder = Path(a.dir)
    imgs = [p for p in sorted(folder.iterdir()) if p.suffix.lower() in IMAGE_EXT and not p.name.startswith("_")]
    if not imgs:
        fail(f"No images in {folder}")
    cols = a.cols or min(4, len(imgs))
    tw = a.thumb
    thumbs = []
    for p in imgs:
        im = Image.open(p).convert("RGB")
        im.thumbnail((tw, int(tw * 1.6)))
        thumbs.append((p, im))
    th = max(im.height for _, im in thumbs)
    pad, label_h, title_h = 16, 34, 70
    rows = (len(thumbs) + cols - 1) // cols
    W = cols * (tw + pad) + pad
    H = title_h + rows * (th + label_h + pad) + pad
    sheet = Image.new("RGB", (W, H), (245, 244, 241))
    d = ImageDraw.Draw(sheet)
    d.text((pad, 20), a.title or folder.name, fill=(20, 20, 20), font=font(30))
    for i, (p, im) in enumerate(thumbs):
        r, c = divmod(i, cols)
        x = pad + c * (tw + pad)
        y = title_h + r * (th + label_h + pad)
        sheet.paste(im, (x + (tw - im.width) // 2, y))
        d.text((x, y + th + 6), p.stem[:40], fill=(70, 70, 70), font=font(16, bold=False))
    dest = Path(a.out) if a.out else folder / "_contact-sheet.jpg"
    sheet.save(dest, quality=88)
    out({"ok": True, "contact_sheet": str(dest), "images": len(imgs)})


def cmd_template5(a):
    """Our own blank 5-view reference template (Character Builder 3C)."""
    need_pil()
    from PIL import Image, ImageDraw
    W, H = 3200, 1800  # 16:9 so image models keep the layout at a native ratio
    bg = (205, 205, 205)
    im = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(im)
    labels = ["FACE CLOSE UP", "FRONT", "BACK", "LEFT PROFILE", "RIGHT PROFILE"]
    pw = W // 5
    lab = font(44)
    small = font(26, bold=False)
    height = a.height or 'X" (inches)'
    for i, label in enumerate(labels):
        x0 = i * pw
        if i:
            d.line([(x0, 40), (x0, H - 40)], fill=(170, 170, 170), width=3)
        tw = d.textlength(label, font=lab)
        d.text((x0 + (pw - tw) / 2, 40), label, fill=(30, 30, 30), font=lab)
        if i == 0:
            d.rounded_rectangle([x0 + 60, 160, x0 + pw - 60, 900], radius=24, outline=(150, 150, 150), width=3)
            info = [f"NAME: {a.name or ''}", f"AGE: {a.age or ''}", f"HEIGHT: {a.height or ''}",
                    f"WEIGHT: {a.weight or ''}", f"GENDER: {a.gender or ''}"]
            for j, line in enumerate(info):
                d.text((x0 + 60, 1000 + j * 70), line, fill=(30, 30, 30), font=font(34))
        else:
            rx = x0 + 50
            top, bottom = 160, H - 90
            d.line([(rx, top), (rx, bottom)], fill=(60, 60, 60), width=4)
            for t in range(11):
                y = top + (bottom - top) * t / 10
                d.line([(rx, y), (rx + (30 if t % 5 == 0 else 16), y)], fill=(60, 60, 60), width=3)
            d.text((rx + 8, top - 44), height, fill=(40, 40, 40), font=small)
    dest = Path(a.out)
    dest.parent.mkdir(parents=True, exist_ok=True)
    im.save(dest)
    out({"ok": True, "template": str(dest), "size": [W, H]})


def cmd_erase(a):
    """Grey out a region (e.g. the small face in panel 2 of a 3-panel sheet, Character Builder 3D)."""
    need_pil()
    from PIL import Image, ImageDraw, ImageFilter
    src = Path(a.image)
    im = Image.open(src).convert("RGB")
    x0, y0, x1, y1 = [float(v) for v in a.box.split(",")]
    box = (int(x0 * im.width), int(y0 * im.height), int(x1 * im.width), int(y1 * im.height))
    color = hex_rgb(a.color) if a.color else im.getpixel((min(im.width - 1, box[2] + 10), max(0, box[1] - 10)))
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).ellipse(box, fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(6))
    im = Image.composite(Image.new("RGB", im.size, color), im, mask)
    dest = Path(a.out) if a.out else src.with_name(src.stem + "-face-erased" + src.suffix)
    im.save(dest)
    out({"ok": True, "image": str(dest), "box_px": box, "fill": color})


def render_card(slide: dict, size, accent, keyword=None, cta_label="Comment"):
    from PIL import Image, ImageDraw
    W, H = size
    if slide.get("image"):
        base = cover(Image.open(slide["image"]), (W, H))
    else:
        base = Image.new("RGB", (W, H), hex_rgb(slide.get("bg", "#111111")))
    style = slide.get("style", "label")
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    pos = slide.get("position", "bottom")
    band = int(H * (0.42 if style in ("hook", "cta") else 0.30))
    for i in range(band):  # soft gradient for legibility
        alpha = int(190 * (i / band) ** 1.4)
        y = H - band + i if pos == "bottom" else band - i
        od.line([(0, y), (W, y)], fill=(0, 0, 0, alpha))
    img = Image.alpha_composite(base.convert("RGBA"), overlay)
    d = ImageDraw.Draw(img)
    margin = int(W * 0.07)
    title = slide.get("title", "")
    lines = slide.get("lines", [])
    if style == "cta":
        kw = slide.get("keyword") or keyword or ""
        title = title or f'{slide.get("cta_label") or cta_label} "{kw}"'
    t_size = int(W * (0.105 if style in ("hook", "cta") else 0.075))
    tf, bf = font(t_size), font(int(W * 0.037), bold=False)
    t_lines = wrap(d, title, tf, W - 2 * margin)
    b_lines = [l for line in lines for l in wrap(d, line, bf, W - 2 * margin)]
    block_h = len(t_lines) * int(t_size * 1.08) + len(b_lines) * int(W * 0.05) + (int(W * 0.02) if b_lines else 0)
    y = H - margin - block_h if pos == "bottom" else margin
    for l in t_lines:
        d.text((margin + 3, y + 3), l, font=tf, fill=(0, 0, 0, 90))
        d.text((margin, y), l, font=tf, fill=hex_rgb(accent) if style == "cta" else (255, 255, 255))
        y += int(t_size * 1.08)
    y += int(W * 0.02) if b_lines else 0
    for l in b_lines:
        d.text((margin, y), l, font=bf, fill=(235, 235, 235))
        y += int(W * 0.05)
    if slide.get("tag"):
        tag_f = font(int(W * 0.03))
        d.text((margin, margin), slide["tag"], font=tag_f, fill=(255, 255, 255))
    return img.convert("RGB")


def cmd_carousel(a):
    need_pil()
    spec = read_json(Path(a.spec))
    size = tuple(spec.get("size", [1080, 1350]))
    accent = spec.get("accent", "#C8FF2E")
    out_dir = Path(spec["out_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    n = len(spec["slides"])
    for i, slide in enumerate(spec["slides"], start=1):
        img = render_card(slide, size, accent, spec.get("keyword"), spec.get("cta_label", "Comment"))
        dest = out_dir / f"slide-{i:02d}-of-{n:02d}.jpg"
        img.save(dest, quality=92)
        files.append(str(dest))
    out({"ok": True, "slides": files})


def cmd_card(a):
    need_pil()
    w, h = [int(v) for v in a.size.lower().split("x")]
    slide = {"image": a.image, "title": a.title or "", "lines": a.line or [], "style": a.style,
             "keyword": a.keyword, "bg": a.bg or "#111111", "position": a.position}
    img = render_card(slide, (w, h), a.accent, a.keyword, a.cta_label)
    dest = Path(a.out)
    dest.parent.mkdir(parents=True, exist_ok=True)
    img.save(dest, quality=92)
    out({"ok": True, "card": str(dest)})


FORMATS = {"4:5": (1080, 1350), "9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080), "3:4": (1080, 1440)}


def cmd_reformat(a):
    """One image → every placement. crop = smart cover crop; blur = fit + blurred fill; pad = fit + flat brand colour."""
    need_pil()
    from PIL import Image, ImageFilter, ImageOps
    src = Path(a.image)
    im = Image.open(src).convert("RGB")
    out_dir = Path(a.out_dir) if a.out_dir else src.parent / f"{src.stem}_formats"
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for fmt in [f.strip() for f in a.formats.split(",") if f.strip()]:
        if fmt not in FORMATS:
            fail(f"Unknown format {fmt}. Use: {', '.join(FORMATS)}")
        size = FORMATS[fmt]
        if a.mode == "crop":
            res = ImageOps.fit(im, size, method=3, centering=(0.5, a.focus_y))
        else:
            fitted = ImageOps.contain(im, size, method=3)
            if a.mode == "blur":
                bg = ImageOps.fit(im, size, method=3).filter(ImageFilter.GaussianBlur(40))
            else:
                bg = Image.new("RGB", size, hex_rgb(a.bg or "#F3F2EE"))
            bg.paste(fitted, ((size[0] - fitted.width) // 2, (size[1] - fitted.height) // 2))
            res = bg
        dest = out_dir / f"{src.stem}_{fmt.replace(':', 'x')}.jpg"
        res.save(dest, quality=92)
        files.append(str(dest))
    out({"ok": True, "files": files, "tip": "For a composition that must really extend (not crop), use the Higgsfield `outpaint` model."})


def load_sidecar_for(path: Path) -> dict:
    """Find the run record that produced a file (to caption approval pages)."""
    for adir in [p for p in path.parents if (p / "avatar.json").exists()][:1]:
        relp = rel(path, adir)
        for f in (adir / "_runs").glob("*.json"):
            r = read_json(f)
            if relp in (r.get("files") or []):
                return r
    return {}


def cmd_approval_pdf(a):
    """Client approval PDF: cover + one image per page with recipe/model/QC and Approve / Changes boxes."""
    need_pil()
    from PIL import Image, ImageDraw, ImageOps
    imgs = []
    for x in (a.images or []):
        imgs += sorted(glob.glob(x)) or [x]
    if a.dir:
        imgs += [str(p) for p in sorted(Path(a.dir).iterdir()) if p.suffix.lower() in IMAGE_EXT and not p.name.startswith("_")]
    if not imgs:
        fail("No images given")
    W, H, M = 1240, 1754, 90  # A4 at 150 dpi
    accent = (30, 106, 78)
    brand = {}
    if a.brand:
        d = brand_dir(a.brand)
        if (d / "brand.json").exists():
            brand = read_json(d / "brand.json")
            if brand.get("palette"):
                accent = hex_rgb(brand["palette"][0])
    pages = []
    cover = Image.new("RGB", (W, H), "white")
    dc = ImageDraw.Draw(cover)
    dc.rectangle([0, 0, W, 18], fill=accent)
    dc.text((M, 260), (brand.get("name") or a.brand or "").upper(), font=font(36), fill=accent)
    y = 320
    for line in wrap(dc, a.title, font(64), W - 2 * M):
        dc.text((M, y), line, font=font(64), fill=(20, 20, 20))
        y += 78
    dc.text((M, y + 30), f"{dt.date.today().isoformat()} · {len(imgs)} images · for approval", font=font(30, bold=False), fill=(90, 90, 90))
    for i, c in enumerate(brand.get("palette", [])[:6]):
        dc.rounded_rectangle([M + i * 130, y + 120, M + i * 130 + 110, y + 230], radius=14, fill=hex_rgb(c))
        dc.text((M + i * 130, y + 240), c, font=font(20, bold=False), fill=(90, 90, 90))
    dc.text((M, H - 260), "How to approve: tick ☐ Approve or ☐ Changes on each page and write notes.", font=font(26, bold=False), fill=(60, 60, 60))
    dc.text((M, H - 215), "AI-generated visuals (labelled \"AI visualization\" when published).", font=font(24, bold=False), fill=(110, 110, 110))
    pages.append(cover)
    for n, f in enumerate(imgs, start=1):
        page = Image.new("RGB", (W, H), "white")
        d = ImageDraw.Draw(page)
        d.rectangle([0, 0, W, 10], fill=accent)
        im = ImageOps.contain(Image.open(f).convert("RGB"), (W - 2 * M, H - 560), method=3)
        page.paste(im, ((W - im.width) // 2, 110))
        rec = load_sidecar_for(Path(f))
        yy = 130 + im.height
        d.text((M, yy), f"{n:02d} · {Path(f).stem}", font=font(30), fill=(20, 20, 20))
        meta = " · ".join(x for x in [rec.get("recipe", ""), rec.get("model", ""),
                                       ("QC " + rec["verdict"]) if rec.get("verdict") else ""] if x)
        d.text((M, yy + 46), meta or "—", font=font(22, bold=False), fill=(100, 100, 100))
        by = yy + 110
        for j, label in enumerate(("Approve", "Changes")):
            x0 = M + j * 260
            d.rectangle([x0, by, x0 + 34, by + 34], outline=(40, 40, 40), width=3)
            d.text((x0 + 48, by - 2), label, font=font(30), fill=(30, 30, 30))
        d.text((M, by + 70), "Notes:", font=font(24, bold=False), fill=(90, 90, 90))
        for k in range(3):
            d.line([M, by + 130 + k * 56, W - M, by + 130 + k * 56], fill=(200, 200, 200), width=2)
        pages.append(page)
    dest = Path(a.out)
    dest.parent.mkdir(parents=True, exist_ok=True)
    Image.init()  # register the JPEG encoder the PDF writer needs
    pages[0].save(dest, save_all=True, append_images=pages[1:], resolution=150)
    out({"ok": True, "pdf": str(dest), "pages": len(pages)})


def cmd_benchmark(a):
    """Side-by-side: reference (swipe / look we like) vs our output, for QC and for the client."""
    need_pil()
    from PIL import Image, ImageDraw
    H = 900
    tiles = []
    for path, label in ((a.ref, a.ref_label), (a.ours, a.ours_label)):
        im = Image.open(path).convert("RGB")
        tiles.append((im.resize((im.width * H // im.height, H)), label))
    W = sum(t.width for t, _ in tiles) + 48
    sheet = Image.new("RGB", (W, H + 70), (245, 244, 241))
    d = ImageDraw.Draw(sheet)
    x = 16
    for im, label in tiles:
        d.text((x, 16), label, font=font(26), fill=(40, 40, 40))
        sheet.paste(im, (x, 56))
        x += im.width + 16
    dest = Path(a.out)
    sheet.save(dest, quality=90)
    out({"ok": True, "benchmark": str(dest)})


def palette_of(im, k: int = 6) -> list[str]:
    small = im.convert("RGB").resize((160, 160))
    q = small.quantize(colors=k, method=2)
    pal = q.getpalette()[: k * 3]
    counts = sorted(q.getcolors(), reverse=True)
    return ["#%02X%02X%02X" % tuple(pal[i * 3: i * 3 + 3]) for _, i in counts[:k]]


# --------------------------------------------------------------------------- commands: video (ffmpeg)

def need_ffmpeg() -> str:
    bin_ = ffmpeg_bin()
    if not bin_:
        fail("ffmpeg is required: python -m pip install --user imageio-ffmpeg  (or install ffmpeg on PATH)")
    return bin_


def has_audio(ff: str, path: str) -> bool:
    proc = subprocess.run([ff, "-hide_banner", "-i", path], capture_output=True, text=True, encoding="utf-8",
                          errors="replace")
    return "Audio:" in proc.stderr


def ff_run(ff: str, args: list[str]):
    proc = subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-y", *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        fail("ffmpeg failed", detail=proc.stderr[-1500:])


def segment(ff: str, item: dict, size, fps: int, dest: Path):
    W, H = size
    vf = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={fps},format=yuv420p,setsar=1"
    if item.get("image"):
        secs = str(item.get("seconds", 2.5))
        ff_run(ff, ["-loop", "1", "-t", secs, "-i", item["image"], "-f", "lavfi", "-t", secs,
                    "-i", "anullsrc=r=48000:cl=stereo", "-vf", vf, "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "18", "-c:a", "aac", "-shortest", str(dest)])
        return
    src = item["path"]
    trim = []
    if item.get("start") is not None:
        trim += ["-ss", str(item["start"])]
    if item.get("end") is not None:
        trim += ["-to", str(item["end"])]
    if has_audio(ff, src) and not item.get("mute"):
        ff_run(ff, [*trim, "-i", src, "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                    "-c:a", "aac", "-ar", "48000", "-ac", "2", str(dest)])
    else:
        ff_run(ff, [*trim, "-i", src, "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-vf", vf,
                    "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                    "-c:a", "aac", "-shortest", str(dest)])


def cmd_reel(a):
    ff = need_ffmpeg()
    spec = read_json(Path(a.spec))
    size = tuple(spec.get("size", [1080, 1920]))
    fps = int(spec.get("fps", 30))
    items = list(spec["items"])
    if spec.get("end_card"):
        items.append(spec["end_card"])
    work = Path(tempfile.mkdtemp(prefix="reel-"))
    parts = []
    for i, item in enumerate(items):
        part = work / f"part{i:03d}.mp4"
        segment(ff, item, size, fps, part)
        parts.append(part)
    listfile = work / "list.txt"
    listfile.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    dest = Path(spec["out"])
    dest.parent.mkdir(parents=True, exist_ok=True)
    joined = work / "joined.mp4"
    ff_run(ff, ["-f", "concat", "-safe", "0", "-i", str(listfile), "-c:v", "libx264", "-preset", "veryfast",
                "-crf", "18", "-r", str(fps), "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", str(joined)])
    if spec.get("music"):
        db = spec.get("music_db", -14)
        ff_run(ff, ["-i", str(joined), "-i", spec["music"], "-filter_complex",
                    f"[1:a]volume={db}dB[m];[0:a][m]amix=inputs=2:duration=first:dropout_transition=0[a]",
                    "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", str(dest)])
    else:
        shutil.move(str(joined), dest)
    shutil.rmtree(work, ignore_errors=True)
    out({"ok": True, "reel": str(dest), "segments": len(parts)})


def cmd_split(a):
    """R10 'AI vs ORIGINAL' split-screen: top + bottom videos, labelled bars."""
    ff = need_ffmpeg()
    need_pil()
    from PIL import Image, ImageDraw
    W, H = 1080, 1920
    half = H // 2
    work = Path(tempfile.mkdtemp(prefix="split-"))
    labels = []
    for i, text in enumerate((a.top_label, a.bottom_label)):
        bar = Image.new("RGBA", (W, 84), (0, 0, 0, 0))
        d = ImageDraw.Draw(bar)
        f = font(44)
        tw = d.textlength(text, font=f)
        d.rounded_rectangle([(W - tw) / 2 - 28, 10, (W + tw) / 2 + 28, 74], radius=18, fill=(0, 0, 0, 170))
        d.text(((W - tw) / 2, 16), text, font=f, fill=(255, 255, 255))
        p = work / f"label{i}.png"
        bar.save(p)
        labels.append(p)
    dest = Path(a.out)
    dest.parent.mkdir(parents=True, exist_ok=True)
    fc = (f"[0:v]scale={W}:{half}:force_original_aspect_ratio=increase,crop={W}:{half},setsar=1[t];"
          f"[1:v]scale={W}:{half}:force_original_aspect_ratio=increase,crop={W}:{half},setsar=1[b];"
          f"[t][b]vstack=inputs=2,fps=30,format=yuv420p[s];"
          f"[s][2:v]overlay=0:24[s1];[s1][3:v]overlay=0:{half + 24}[v]")
    audio_src = "1:a?" if a.audio_from == "bottom" else "0:a?"
    ff_run(ff, ["-i", a.top, "-i", a.bottom, "-i", str(labels[0]), "-i", str(labels[1]), "-filter_complex", fc,
                "-map", "[v]", "-map", audio_src, "-shortest", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                "-c:a", "aac", str(dest)])
    shutil.rmtree(work, ignore_errors=True)
    out({"ok": True, "split": str(dest)})


def cmd_frames(a):
    """Extract frames from a clip so Claude can QC video (it can't watch video)."""
    ff = need_ffmpeg()
    dest = Path(a.out) if a.out else Path(a.video).with_suffix("")
    dest = dest.parent / (dest.name + "_frames") if not a.out else dest
    dest.mkdir(parents=True, exist_ok=True)
    ff_run(ff, ["-i", a.video, "-vf", f"fps={a.fps},scale=540:-2", str(dest / "f%03d.jpg")])
    frames = sorted(str(p) for p in dest.glob("f*.jpg"))
    out({"ok": True, "frames_dir": str(dest), "frames": frames})


# --------------------------------------------------------------------------- analyze any resource (IG, TikTok, X, YouTube, Pinterest, files)

def probe_video(ff: str, path: str) -> dict:
    proc = subprocess.run([ff, "-hide_banner", "-i", path], capture_output=True, text=True, encoding="utf-8", errors="replace")
    info = {"has_audio": "Audio:" in proc.stderr}
    m = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr)
    if m:
        info["duration_s"] = round(int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)), 2)
    m = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", proc.stderr)
    if m:
        info["width"], info["height"] = int(m.group(1)), int(m.group(2))
    m = re.search(r"(\d+(?:\.\d+)?) fps", proc.stderr)
    if m:
        info["fps"] = float(m.group(1))
    return info


def fetch_resource(url: str, dest: Path) -> dict:
    """Images by direct URL; video/social posts with yt-dlp (no browser cookies are ever used)."""
    path = urllib.parse.urlparse(url).path.lower()
    if path.endswith(IMAGE_EXT + VIDEO_EXT):
        f = download(url, dest / ("source" + ext_from_url(url, ".jpg")))
        return {"files": [str(f)], "meta": {"url": url}}
    try:
        import yt_dlp  # type: ignore
    except ImportError:
        return {"error": "yt-dlp is not installed. Run: <python> -m pip install --user yt-dlp", "route": "install"}
    opts = {"outtmpl": str(dest / "source.%(ext)s"), "format": "bv*[height<=1080]+ba/b[height<=1080]/b",
            "merge_output_format": "mp4", "quiet": True, "no_warnings": True, "noprogress": True,
            "writesubtitles": True, "writeautomaticsub": True, "subtitleslangs": ["en", "es", "en-orig", "es-orig"],
            "subtitlesformat": "vtt", "ffmpeg_location": ffmpeg_bin() or None}
    info = None
    try:
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True)
        except Exception as exc:
            if "subtitle" not in str(exc).lower():
                raise
            opts.update({"writesubtitles": False, "writeautomaticsub": False})  # subtitles are a bonus, never a blocker
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True)
    except Exception as exc:  # login walls, removed posts, image-only posts
        return {"error": str(exc)[:400], "route": "chrome",
                "hint": "Open the link in the user's Chrome (Claude in Chrome), screenshot each slide/frame into the analysis folder, then run analyze-media on that folder."}
    keep = ("title", "uploader", "channel", "description", "duration", "view_count", "like_count", "comment_count",
            "repost_count", "upload_date", "webpage_url", "extractor_key", "tags")
    meta = {k: info.get(k) for k in keep if info.get(k) is not None}
    files = [str(p) for p in dest.glob("source.*") if p.suffix.lower() in VIDEO_EXT + IMAGE_EXT]
    subs = [str(p) for p in dest.glob("source*.vtt")]
    return {"files": files, "meta": meta, "subtitles": subs}


def vtt_to_text(path: str) -> list[dict]:
    lines, cur = [], None
    seen = set()
    for raw in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"(\d+:\d+:\d+\.\d+|\d+:\d+\.\d+) -->", raw)
        if m:
            cur = m.group(1)
            continue
        t = re.sub(r"<[^>]+>", "", raw).strip()
        if t and cur and not t.startswith(("WEBVTT", "Kind:", "Language:")) and t not in seen:
            seen.add(t)
            lines.append({"t": cur, "text": t})
    return lines


def transcribe(audio: Path) -> dict:
    try:
        from faster_whisper import WhisperModel  # type: ignore
    except ImportError:
        return {"status": "skipped", "hint": "No transcript: install faster-whisper (<python> -m pip install --user faster-whisper) "
                                            "or use the Higgsfield `speech2text` model, or read on-screen captions from the frames."}
    model = WhisperModel("base", compute_type="int8")
    segments, info = model.transcribe(str(audio), vad_filter=True)
    return {"status": "ok", "language": info.language,
            "segments": [{"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()} for s in segments]}


def cmd_analyze_media(a):
    """Deep-analysis kit for any resource: frames at every cut + timeline, contact sheet, palette, audio, transcript."""
    need_pil()
    from PIL import Image, ImageDraw
    src = a.source
    if "figma.com" in src:
        out({"ok": True, "route": "figma", "next": "Use the Figma connector (get_screenshot / get_design_context) on this URL, then save the screenshot into the analysis folder."})
    cfg = load_config()
    base = Path(a.out_dir) if a.out_dir else team_path("library_root", cfg) / "Analyses"
    slug = slugify(a.name or (urllib.parse.urlparse(src).path.strip("/").replace("/", "-") or Path(src).stem))[:60]
    dest = base / f"{dt.date.today().isoformat()}-{slug}"
    dest.mkdir(parents=True, exist_ok=True)
    report = {"source": src, "folder": str(dest), "created": now_iso()}
    if re.match(r"https?://", src):
        got = fetch_resource(src, dest)
        if got.get("error"):
            out({"ok": False, **report, **got})
        files, report["meta"] = got["files"], got.get("meta", {})
        subs = got.get("subtitles", [])
    else:
        p = Path(src)
        files = [str(x) for x in sorted(p.iterdir()) if x.suffix.lower() in IMAGE_EXT + VIDEO_EXT] if p.is_dir() else [str(p)]
        subs = []
    report["files"] = files
    videos = [f for f in files if Path(f).suffix.lower() in VIDEO_EXT]
    images = [f for f in files if Path(f).suffix.lower() in IMAGE_EXT]
    frames_dir = dest / "frames"
    frames_dir.mkdir(exist_ok=True)
    if videos:
        ff = need_ffmpeg()
        v = videos[0]
        info = probe_video(ff, v)
        report["video"] = info
        dur = info.get("duration_s", 0) or 0
        proc = subprocess.run([ff, "-hide_banner", "-i", v, "-vf", f"select='gt(scene,{a.scene})',showinfo", "-vsync", "vfr",
                               "-frame_pts", "1", str(frames_dir / "cut_%04d.jpg")], capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        cuts = [0.0] + [round(float(x), 2) for x in re.findall(r"pts_time:([\d.]+)", proc.stderr)]
        shots = [{"shot": i + 1, "start": cuts[i], "end": cuts[i + 1] if i + 1 < len(cuts) else dur,
                  "length": round((cuts[i + 1] if i + 1 < len(cuts) else dur) - cuts[i], 2)} for i in range(len(cuts))]
        report["timeline"] = {"cuts": len(cuts) - 1, "avg_shot_s": round(dur / max(1, len(cuts)), 2), "first_cut_s": cuts[1] if len(cuts) > 1 else None, "shots": shots}
        step = max(1.0, dur / a.max_frames) if dur else 1.0
        ff_run(ff, ["-i", v, "-vf", f"fps=1/{step:.3f},scale=540:-2", str(frames_dir / "t_%04d.jpg")])
        sample = sorted(frames_dir.glob("t_*.jpg"))
        sheet_items = [(p, f"{(i * step):05.1f}s") for i, p in enumerate(sample)]
        if info.get("has_audio"):
            audio = dest / "audio.wav"
            ff_run(ff, ["-i", v, "-vn", "-ac", "1", "-ar", "16000", str(audio)])
            report["transcript"] = ({"status": "ok", "source": "platform subtitles", "lines": vtt_to_text(subs[0])} if subs
                                    else transcribe(audio) if a.transcribe else {"status": "skipped", "hint": "pass --transcribe"})
        mid = sample[len(sample) // 2] if sample else None
        if mid:
            report["palette"] = palette_of(Image.open(mid))
    else:
        sheet_items = [(Path(p), Path(p).stem[:24]) for p in images]
        if images:
            im0 = Image.open(images[0])
            report["image"] = {"count": len(images), "width": im0.width, "height": im0.height,
                               "aspect": f"{im0.width}:{im0.height}"}
            report["palette"] = palette_of(im0)
    if sheet_items:
        cols, tw = 6, 300
        thumbs = []
        for p, lab in sheet_items[:60]:
            im = Image.open(p).convert("RGB")
            im.thumbnail((tw, int(tw * 1.8)))
            thumbs.append((im, lab))
        th = max(t.height for t, _ in thumbs)
        rows = (len(thumbs) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * (tw + 10) + 10, rows * (th + 34) + 10), (20, 22, 21))
        d = ImageDraw.Draw(sheet)
        for i, (im, lab) in enumerate(thumbs):
            r, c = divmod(i, cols)
            x, y = 10 + c * (tw + 10), 10 + r * (th + 34)
            sheet.paste(im, (x, y))
            d.text((x, y + th + 4), lab, font=font(18, bold=False), fill=(220, 220, 220))
        sheet.save(dest / "_contact-sheet.jpg", quality=88)
        report["contact_sheet"] = str(dest / "_contact-sheet.jpg")
    report["cut_frames"] = [str(p) for p in sorted(frames_dir.glob("cut_*.jpg"))][:40]
    write_json(dest / "analysis.json", report)
    report["next"] = ("Look at _contact-sheet.jpg and the cut frames, read the transcript, then write FORENSICS.md in this folder "
                      "(see references/analyze.md) and, if it teaches a method, save a recipe with recipe-add.")
    out({"ok": True, **{k: v for k, v in report.items() if k not in ("transcript",)},
         "transcript_status": (report.get("transcript") or {}).get("status")})


# --------------------------------------------------------------------------- taste: learn how the team likes results

def append_jsonl(path: Path, row: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def cmd_log_request(a):
    row = {"date": now_iso(), "user": load_config().get("user", ""), "request": a.request, "brand": a.brand or "",
           "avatar": a.avatar or "", "deliverables": a.deliverables or "", "outcome": a.outcome or "",
           "feedback": a.feedback or "", "credits": a.credits}
    append_jsonl(output_root() / "REQUESTS.jsonl", row)
    out({"ok": True, "logged": row})


def cmd_pick(a):
    """The user chose one option over others: the strongest taste signal there is."""
    adir = avatar_dir(a.avatar)
    bible = read_json(adir / "avatar.json")
    chosen = read_json(adir / "_runs" / f"{a.chosen}.json")
    chosen["user_rating"] = "up"
    chosen["verdict"] = "keep"
    chosen["notes"] = (chosen.get("notes", "") + f" PICKED: {a.reason}").strip()
    write_json(adir / "_runs" / f"{a.chosen}.json", chosen)
    rejected = []
    for rid in [r for r in (a.rejected or "").split(",") if r]:
        p = adir / "_runs" / f"{rid}.json"
        if p.exists():
            r = read_json(p)
            r["notes"] = (r.get("notes", "") + f" NOT PICKED (lost to {a.chosen})").strip()
            write_json(p, r)
            rejected.append({"run": rid, "files": r.get("files"), "model": r.get("model")})
    row = {"date": now_iso(), "user": load_config().get("user", ""), "brand": bible.get("client", ""), "avatar": bible.get("id"),
           "recipe": chosen.get("recipe"), "chosen": {"run": a.chosen, "files": chosen.get("files"), "model": chosen.get("model")},
           "rejected": rejected, "reason": a.reason}
    append_jsonl(output_root() / "PREFERENCES.jsonl", row)
    rebuild_views(adir.parent)
    out({"ok": True, "preference": row})


def cmd_taste(a):
    """Compile what the team keeps, rejects and says into TASTE_PROFILE.md (loaded before every request)."""
    cfg = load_config()
    root = output_root(cfg)
    records = all_records(root)
    prefs = read_jsonl(root / "PREFERENCES.jsonl")
    reqs = read_jsonl(root / "REQUESTS.jsonl")
    brand = (a.brand or "").lower()
    if brand:
        records = [r for r in records if (r.get("client") or "").lower() == brand]
        prefs = [p for p in prefs if (p.get("brand") or "").lower() == brand]
        reqs = [q for q in reqs if (q.get("brand") or "").lower() == brand]
    graded = [r for r in records if r.get("verdict") in ("keep", "drop", "fix")]

    def rate_by(key):
        agg = {}
        for r in graded:
            k = r.get(key) or "-"
            g = agg.setdefault(k, {"keep": 0, "total": 0, "up": 0})
            g["total"] += 1
            g["keep"] += r["verdict"] == "keep"
            g["up"] += r.get("user_rating") == "up"
        return sorted(({"name": k, **v, "keep_rate": round(v["keep"] / v["total"], 2)} for k, v in agg.items()),
                      key=lambda x: (-x["keep_rate"], -x["total"]))

    quotes = []
    for r in records:
        for tag in ("USER:", "PICKED:"):
            if tag in (r.get("notes") or ""):
                quotes.append(f'{r.get("recipe") or r.get("shot")}: {r["notes"].split(tag, 1)[1].strip()[:200]}')
    for q in reqs:
        if q.get("feedback"):
            quotes.append(f'request "{q["request"][:60]}": {q["feedback"][:200]}')
    quotes = list(dict.fromkeys(quotes))
    drops = [f'{r.get("recipe") or r.get("shot")} ({r.get("model")}): {(r.get("notes") or "").strip()[:160]}'
             for r in graded if r["verdict"] in ("drop", "fix")]
    data = {"brand": a.brand or "all", "updated": now_iso(), "models": rate_by("model"), "recipes": rate_by("recipe"),
            "quotes": quotes[-40:], "rejections": drops[-30:], "recent_requests": [q["request"] for q in reqs[-10:]],
            "picks": len(prefs), "graded_runs": len(graded)}
    lib = team_path("library_root", cfg)
    name = f"TASTE_PROFILE{'_' + slugify(a.brand).upper() if a.brand else ''}"
    write_json(lib / f"{name}.json", data)
    md = [f"# Taste profile · {data['brand']}", f"_Auto-compiled {data['updated'][:16]} from {data['graded_runs']} graded runs, "
          f"{data['picks']} picks and {len(reqs)} requests. Claude reads this before every request._", "",
          "## What we keep (by model)"] + [f"- {m['name']}: {m['keep']}/{m['total']} kept, {m['up']} 👍" for m in data["models"]] + \
         ["", "## What we keep (by recipe)"] + [f"- {m['name']}: {m['keep']}/{m['total']} kept, {m['up']} 👍" for m in data["recipes"]] + \
         ["", "## In our own words"] + [f"- {q}" for q in data["quotes"]] + \
         ["", "## What we rejected and why"] + [f"- {d}" for d in data["rejections"]] + \
         ["", "## Recent requests"] + [f"- {q}" for q in data["recent_requests"]]
    (lib / f"{name}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    out({"ok": True, "profile": str(lib / f"{name}.md"), **{k: data[k] for k in ("models", "recipes", "picks", "graded_runs")}})


# --------------------------------------------------------------------------- CLI

def add_gen_args(p):
    p.add_argument("--model", help="Higgsfield job type, e.g. nano_banana_pro, kling3_0, seedance_2_5 (or use --role)")
    p.add_argument("--role", choices=list(QUALITY_TIERS), help="pick model + params from the quality tier (see: tier)")
    p.add_argument("--quality", choices=QUALITY_MODES, help="test (cheap) or final (best); default from setup")
    p.add_argument("--prompt")
    p.add_argument("--prompt-file")
    p.add_argument("--param", action="append", help="key=value passed as --key value (see: models --get <model>)")
    p.add_argument("--image", action="append", help="reference image (→ --image-references)")
    p.add_argument("--start-image", action="append")
    p.add_argument("--end-image", action="append")
    p.add_argument("--video", action="append", help="reference video (→ --video-references)")
    p.add_argument("--audio", action="append", help="reference audio (→ --audio-references)")


def add_record_args(p, stage_required=True):
    p.add_argument("--avatar", required=True, help="avatar slug or folder")
    p.add_argument("--stage", required=stage_required, choices=list(STAGES))
    p.add_argument("--shoot", default="", help="shoot name (subfolder), e.g. ads-oct")
    p.add_argument("--shot", default="", help="shot name, e.g. low-angle")
    p.add_argument("--recipe", default="", help="recipe id, e.g. PH-ANGLE-13")
    p.add_argument("--type", default="", help="prompt type T1–T7")
    p.add_argument("--notes", default="")
    p.add_argument("--cost", type=float, help="credits quoted for this run (default: a free live quote)")
    p.add_argument("--project", help="project id, e.g. NOVA-001 (default: the active project)")
    p.add_argument("--parent", default="", help="run this one revises (versioning: v2, v3…)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("setup", help="save the output folder / engine / user")
    p.add_argument("--team-root", help="the shared team folder (sets Outputs + Library)")
    p.add_argument("--output-root")
    p.add_argument("--engine", choices=ENGINES)
    p.add_argument("--user")
    p.add_argument("--hf-bin")
    p.add_argument("--quality-mode", choices=["ask", *QUALITY_MODES], help="default quality: ask every job (default), test or final")
    p.set_defaults(func=cmd_setup)

    p = sub.add_parser("tier", help="quality tiers: which model + params per role in test vs final mode")
    p.add_argument("--role", help="hero, product, angle, edit, text, i2v, video, upscale, video_upscale")
    p.add_argument("--mode", choices=QUALITY_MODES)
    p.set_defaults(func=cmd_tier)

    sub.add_parser("doctor", help="check Python, Pillow, ffmpeg, Higgsfield CLI and the output folder").set_defaults(func=cmd_doctor)

    sub.add_parser("drive-roots", help="list Google Drive for desktop folders on this computer").set_defaults(func=cmd_drive_roots)

    p = sub.add_parser("find-folder", help="find a Drive folder by (part of) its name")
    p.add_argument("name")
    p.add_argument("--depth", type=int, default=4)
    p.add_argument("--seconds", type=int, default=25)
    p.set_defaults(func=cmd_find_folder)

    p = sub.add_parser("new", help="create an avatar folder + avatar.json")
    p.add_argument("--name", required=True)
    p.add_argument("--client")
    p.add_argument("--slug")
    p.add_argument("--bible", help="JSON file merged over the template")
    p.add_argument("--root", help="override output root")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_new)

    p = sub.add_parser("bible", help="show / update avatar.json")
    p.add_argument("--avatar", required=True)
    p.add_argument("--merge", help="JSON file to deep-merge")
    p.add_argument("--set", action="append", help="dotted.key=value (JSON values allowed)")
    p.set_defaults(func=cmd_bible)

    p = sub.add_parser("models", help="list Higgsfield models or show one model's params")
    p.add_argument("--video", action="store_true")
    p.add_argument("--image-only", action="store_true")
    p.add_argument("--get", help="model id to inspect")
    p.set_defaults(func=cmd_models)

    p = sub.add_parser("cost", help="quote credits for a generation (spends nothing)")
    add_gen_args(p)
    p.set_defaults(func=cmd_cost)

    p = sub.add_parser("run", help="generate with the Higgsfield CLI, download into Drive, log the run")
    add_gen_args(p)
    add_record_args(p)
    p.add_argument("--timeout", default="20m")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--n", type=int, default=1, help="best-of-N: generate N candidates (each logged), then QC picks")
    p.add_argument("--skip-lint", action="store_true")
    p.add_argument("--over-budget-ok", action="store_true")
    p.add_argument("--again", action="store_true", help="allow an identical generation that already exists")
    p.set_defaults(func=cmd_run)

    # --- team library
    p = sub.add_parser("brand-new", help="create a brand in the Library (palette, fonts, language, keyword, logo)")
    p.add_argument("--name", required=True)
    p.add_argument("--language")
    p.add_argument("--keyword")
    p.add_argument("--palette", help="comma-separated HEX")
    p.add_argument("--fonts", help="comma-separated")
    p.add_argument("--tone")
    p.add_argument("--website")
    p.add_argument("--logo", action="append")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_brand_new)
    sub.add_parser("brand-list", help="brands with their products and avatars").set_defaults(func=cmd_brand_list)
    p = sub.add_parser("brand-show")
    p.add_argument("--brand", required=True)
    p.set_defaults(func=cmd_brand_show)
    p = sub.add_parser("brand-set", help="update a brand: --set key=value, --add-rule, --add-do-not")
    p.add_argument("--brand", required=True)
    p.add_argument("--set", action="append")
    p.add_argument("--add-rule", action="append")
    p.add_argument("--add-do-not", action="append")
    p.set_defaults(func=cmd_brand_set)
    p = sub.add_parser("product-add", help="register a brand product with its reference images and exact label text")
    p.add_argument("--brand", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--image", action="append")
    p.add_argument("--label")
    p.add_argument("--description")
    p.add_argument("--status", default="real", choices=["real", "concept"])
    p.set_defaults(func=cmd_product_add)
    p = sub.add_parser("recipe-add", help="save a recipe (from a swipe, an analysis or a winning prompt) to the Library")
    p.add_argument("--id", required=True)
    p.add_argument("--title", required=True)
    p.add_argument("--job", required=True, choices=["identity", "photos", "video", "montage"])
    p.add_argument("--model")
    p.add_argument("--param", action="append")
    p.add_argument("--prompt")
    p.add_argument("--prompt-file")
    p.add_argument("--source")
    p.add_argument("--benchmark", help="image of the look this recipe must reach")
    p.add_argument("--notes")
    p.set_defaults(func=cmd_recipe_add)
    p = sub.add_parser("recipe-list")
    p.add_argument("--full", action="store_true")
    p.set_defaults(func=cmd_recipe_list)
    sub.add_parser("library", help="load the Library: inbox items, house-rules cache, brands, recipes, references").set_defaults(func=cmd_library)
    p = sub.add_parser("library-done", help="file a processed inbox item (never deletes) and log what was learned")
    p.add_argument("--file", required=True)
    p.add_argument("--learned", required=True)
    p.add_argument("--keep-in-references", action="store_true")
    p.set_defaults(func=cmd_library_done)
    p = sub.add_parser("rules-cache", help="save the compiled house rules (from the Google Doc) for offline use")
    p.add_argument("--file")
    p.set_defaults(func=cmd_rules_cache)

    # --- quality + credits
    p = sub.add_parser("lint", help="pre-flight check of a prompt (banned words, realism lock, identity, beats vs duration)")
    p.add_argument("--prompt")
    p.add_argument("--prompt-file")
    p.add_argument("--type", default="")
    p.add_argument("--model")
    p.add_argument("--avatar")
    p.add_argument("--ref", action="append")
    p.add_argument("--param", action="append")
    p.set_defaults(func=cmd_lint)
    p = sub.add_parser("budget", help="monthly credit budgets per brand/user and spend so far")
    p.add_argument("--brand")
    p.add_argument("--user")
    p.add_argument("--monthly", type=float)
    p.set_defaults(func=cmd_budget)
    p = sub.add_parser("quote", help="price a whole plan (JSON items: model, params, count, label) before running")
    p.add_argument("--spec", required=True)
    p.set_defaults(func=cmd_quote)

    # --- learning
    p = sub.add_parser("rate", help="👍/👎 a result (overrides QC)")
    p.add_argument("--avatar", required=True)
    p.add_argument("--run", required=True)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--up", action="store_true")
    g.add_argument("--down", action="store_true")
    p.add_argument("--note")
    p.set_defaults(func=cmd_rate)
    p = sub.add_parser("pick", help="record that the user chose one option over others, and why")
    p.add_argument("--avatar", required=True)
    p.add_argument("--chosen", required=True)
    p.add_argument("--rejected", default="")
    p.add_argument("--reason", default="")
    p.set_defaults(func=cmd_pick)
    p = sub.add_parser("log-request", help="remember a request and how it ended")
    p.add_argument("--request", required=True)
    p.add_argument("--brand")
    p.add_argument("--avatar")
    p.add_argument("--deliverables")
    p.add_argument("--outcome")
    p.add_argument("--feedback")
    p.add_argument("--credits", type=float)
    p.set_defaults(func=cmd_log_request)
    p = sub.add_parser("taste", help="compile TASTE_PROFILE.md (what we keep, reject and say)")
    p.add_argument("--brand")
    p.set_defaults(func=cmd_taste)
    sub.add_parser("learn", help="export the best prompt per recipe to Library/Recipes/PROVEN_PROMPTS.md").set_defaults(func=cmd_learn)

    # --- delivery extras
    p = sub.add_parser("reformat", help="one image → 4:5, 9:16, 16:9, 1:1 (crop / blur / pad)")
    p.add_argument("--image", required=True)
    p.add_argument("--formats", default="4:5,9:16,16:9,1:1")
    p.add_argument("--mode", default="crop", choices=["crop", "blur", "pad"])
    p.add_argument("--focus-y", type=float, default=0.38, help="vertical focus for crops (0 top … 1 bottom)")
    p.add_argument("--bg")
    p.add_argument("--out-dir")
    p.set_defaults(func=cmd_reformat)
    p = sub.add_parser("approval-pdf", help="client approval PDF with Approve / Changes boxes")
    p.add_argument("--images", nargs="*")
    p.add_argument("--dir")
    p.add_argument("--title", required=True)
    p.add_argument("--brand")
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_approval_pdf)
    p = sub.add_parser("benchmark", help="reference vs ours, side by side")
    p.add_argument("--ref", required=True)
    p.add_argument("--ours", required=True)
    p.add_argument("--ref-label", default="REFERENCE")
    p.add_argument("--ours-label", default="OURS")
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_benchmark)

    # --- analyze any resource
    p = sub.add_parser("analyze-media", help="URL (IG, TikTok, X, YouTube, Pinterest) or file/folder → frames, cuts, palette, transcript")
    p.add_argument("source")
    p.add_argument("--name")
    p.add_argument("--out-dir")
    p.add_argument("--scene", default="0.2", help="scene-change threshold (lower = more cuts; 0.12 for split-screens)")
    p.add_argument("--max-frames", type=int, default=36)
    p.add_argument("--transcribe", action="store_true")
    p.set_defaults(func=cmd_analyze_media)

    p = sub.add_parser("soul", help="train a Soul ID from 5–20 images and store it in avatar.json")
    p.add_argument("--avatar", required=True)
    p.add_argument("--images", nargs="+", required=True)
    p.add_argument("--name")
    p.add_argument("--cinematic", action="store_true")
    p.add_argument("--no-wait", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_soul)

    p = sub.add_parser("import", help="file outputs made elsewhere (website, MCP, manual) with naming + log")
    add_record_args(p)
    p.add_argument("--files", nargs="*")
    p.add_argument("--url", action="append", help="download these URLs (MCP results)")
    p.add_argument("--engine", choices=ENGINES, default="manual")
    p.add_argument("--model", default="")
    p.add_argument("--prompt")
    p.add_argument("--prompt-file")
    p.add_argument("--param", action="append")
    p.add_argument("--ref", action="append")
    p.add_argument("--move", action="store_true")
    p.set_defaults(func=cmd_import)

    p = sub.add_parser("qc", help="record a QC verdict for a run")
    p.add_argument("--avatar", required=True)
    p.add_argument("--run", required=True)
    p.add_argument("--verdict", required=True, choices=["keep", "fix", "drop"])
    p.add_argument("--check", action="append", help=f"name=pass|fail|na, names: {', '.join(QC_CHECKS)}")
    p.add_argument("--fix", help="quick-fix id applied next, e.g. QF-01")
    p.add_argument("--notes")
    p.set_defaults(func=cmd_qc)

    p = sub.add_parser("registry", help="rebuild RUN_LOG.csv and AVATAR_REGISTRY.csv")
    p.add_argument("--root")
    p.set_defaults(func=cmd_registry)

    p = sub.add_parser("stats", help="recipe pass counts and status (untested / tested / proven)")
    p.add_argument("--root")
    p.set_defaults(func=cmd_stats)

    p = sub.add_parser("find", help="search avatar.json files by words (all must match)")
    p.add_argument("terms", nargs="+")
    p.add_argument("--root")
    p.set_defaults(func=cmd_find)

    p = sub.add_parser("sheet", help="contact sheet of the images in a folder")
    p.add_argument("--dir", required=True)
    p.add_argument("--out")
    p.add_argument("--title")
    p.add_argument("--cols", type=int)
    p.add_argument("--thumb", type=int, default=360)
    p.set_defaults(func=cmd_sheet)

    p = sub.add_parser("template5", help="blank 5-view reference template (FACE CLOSE UP | FRONT | BACK | LEFT | RIGHT)")
    p.add_argument("--out", required=True)
    p.add_argument("--name")
    p.add_argument("--age")
    p.add_argument("--height", help='e.g. 5\'7" (67 inches)')
    p.add_argument("--weight")
    p.add_argument("--gender")
    p.set_defaults(func=cmd_template5)

    p = sub.add_parser("erase", help="grey out a region, e.g. the small face in a 3-panel sheet")
    p.add_argument("--image", required=True)
    p.add_argument("--box", required=True, help="x0,y0,x1,y1 as fractions of width/height")
    p.add_argument("--color", help="hex fill; default samples the background")
    p.add_argument("--out")
    p.set_defaults(func=cmd_erase)

    p = sub.add_parser("carousel", help="render carousel slides from a JSON spec")
    p.add_argument("--spec", required=True)
    p.set_defaults(func=cmd_carousel)

    p = sub.add_parser("card", help="render one card (hook / label / CTA end card)")
    p.add_argument("--out", required=True)
    p.add_argument("--size", default="1080x1920")
    p.add_argument("--image")
    p.add_argument("--bg")
    p.add_argument("--title")
    p.add_argument("--line", action="append")
    p.add_argument("--style", default="cta", choices=["hook", "label", "cta"])
    p.add_argument("--keyword")
    p.add_argument("--accent", default="#C8FF2E")
    p.add_argument("--cta-label", default="Comment", help='CTA verb in the market language, e.g. "Comenta"')
    p.add_argument("--position", default="bottom", choices=["bottom", "top"])
    p.set_defaults(func=cmd_card)

    p = sub.add_parser("reel", help="assemble clips/images (+ end card, music) into a vertical reel")
    p.add_argument("--spec", required=True)
    p.set_defaults(func=cmd_reel)

    p = sub.add_parser("split", help="R10 split-screen: top vs bottom with labels")
    p.add_argument("--top", required=True)
    p.add_argument("--bottom", required=True)
    p.add_argument("--top-label", default="AI VIDEO")
    p.add_argument("--bottom-label", default="ORIGINAL VIDEO")
    p.add_argument("--audio-from", default="bottom", choices=["top", "bottom"])
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_split)

    p = sub.add_parser("frames", help="extract frames from a video for QC")
    p.add_argument("--video", required=True)
    p.add_argument("--fps", default="2")
    p.add_argument("--out")
    p.set_defaults(func=cmd_frames)

    agency.register(sub, sys.modules[__name__])

    a = ap.parse_args()
    if a.cmd != "track":
        agency.heartbeat(a)  # active-time tracking: every action while a project timer runs
    a.func(a)


if __name__ == "__main__":
    main()
