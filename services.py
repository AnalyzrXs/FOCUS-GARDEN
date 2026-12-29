"""Use cases: coordinate domain rules and the repository. No HTTP here."""
import csv, io, json, uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from pydantic import ValidationError
from . import cleaning, domain
from .schemas import NewHabit

class AppError(Exception):
    def __init__(self, msg, status=400): self.msg, self.status = msg, status

def need(repo, kind, id):
    row = repo.get(kind, id)
    if not row: raise AppError(f"{kind} not found", 404)
    return row

def save(repo, kind, row): return repo.upsert(kind, row["key"], row)

def onboard(repo, a):
    k = cleaning.key(a.name)
    old = repo.by_key("user", k) or dict(xp=0, tokens=0, dry=0)
    score, target = domain.audit(a.answers, a.screen_minutes)
    return {"id": repo.upsert("user", k, {**old, "name": a.name, "score": score, "target": target})["id"]}

def update_profile(repo, uid, p):
    save(repo, "user", {**need(repo, "user", uid), **p.model_dump()})
    return {"ok": True}

def log_key(hid): return f"{hid}:{date.today().isoformat()}"

def state(repo, uid):
    u = need(repo, "user", uid)
    habits = [{**h, "done": bool((repo.by_key("log", log_key(h["id"])) or {}).get("done"))}
              for h in repo.list("habit", user=uid)]
    return {**u, "habits": habits}

def add_habit(repo, uid, h: NewHabit):
    need(repo, "user", uid)
    k = f"{uid}:{cleaning.key(h.title)}"
    old = repo.by_key("habit", k)
    if not old and len(repo.list("habit", user=uid)) >= 3: raise AppError("Three habits is the limit")
    return repo.upsert("habit", k, {**h.model_dump(), "user": uid})

def delete_habit(repo, hid):
    need(repo, "habit", hid)
    repo.soft_delete("habit", hid)
    return {"ok": True}

def import_habits(repo, uid, records):
    need(repo, "user", uid)
    result = {"saved": [], "rejected": [], "warnings": []}
    for n, raw in enumerate(records):
        clean, notes = cleaning.habit(raw)
        bad = [x for x in notes if not x.startswith("unknown field")]
        try:
            if bad: raise AppError("; ".join(bad))
            result["saved"].append(add_habit(repo, uid, NewHabit(**clean))["id"])
            result["warnings"] += [f"record {n}: {x}" for x in notes]
        except (ValidationError, AppError) as e:
            why = getattr(e, "msg", None) or "; ".join(f"{x['loc'][0]}: {x['msg']}" for x in e.errors())
            repo.upsert("quarantine", uuid.uuid4().hex, {"user": uid, "raw": raw, "reason": why})
            result["rejected"].append({"index": n, "reason": why})
    return result

def start(repo, hid):
    h = need(repo, "habit", hid)
    log = repo.by_key("log", log_key(hid)) or repo.upsert("log", log_key(hid), dict(
        habit=hid, user=h["user"], day=date.today().isoformat(), done=False, verified=0,
        running=False, beat=None, image="", note="", mood=None, energy=None))
    return {"log_id": log["id"], "verified": log["verified"], "done": log["done"]}

def beat(repo, lid, visible):
    log, t = need(repo, "log", lid), datetime.now()
    if log["running"]:
        gap = (t - datetime.fromisoformat(log["beat"])).total_seconds()
        if gap <= 10: log["verified"] += gap
    save(repo, "log", {**log, "running": visible, "beat": t.isoformat()})
    return {"verified": log["verified"]}

def attach_image(repo, lid, data: bytes, folder=Path("uploads")):
    log = need(repo, "log", lid)
    ext = "jpg" if data.startswith(b"\xff\xd8\xff") else "png" if data.startswith(b"\x89PNG") else None
    if not ext: raise AppError("Use a JPG or PNG", 415)
    folder.mkdir(exist_ok=True)
    name = f"{uuid.uuid4().hex}.{ext}"
    (folder / name).write_bytes(data)
    save(repo, "log", {**log, "image": name})
    return {"ok": True}

def grant(repo, uid, xp=10, tokens=5):
    u = need(repo, "user", uid)
    r = domain.reward(u["dry"], xp, tokens)
    save(repo, "user", {**u, "xp": u["xp"] + r["xp"], "tokens": u["tokens"] + r["tokens"],
                        "dry": 0 if r["surge"] else u["dry"] + 1})
    return r

def complete(repo, lid, c):
    log = need(repo, "log", lid)
    if log["done"]: raise AppError("Already completed today", 409)
    error = domain.proof_error(need(repo, "habit", log["habit"]), log, c.note)
    if error: raise AppError(error)
    save(repo, "log", {**log, **c.model_dump(), "done": True, "running": False})
    return grant(repo, log["user"])

def urge(repo, uid):
    need(repo, "user", uid)
    return {"id": repo.upsert("urge", uuid.uuid4().hex, {"user": uid, "won": False})["id"]}

def win(repo, gid, f):
    g, t = need(repo, "urge", gid), datetime.now()
    if g["won"]: raise AppError("Already counted", 409)
    if t - datetime.fromisoformat(g["createdAt"]) < timedelta(seconds=60): raise AppError("Stay with it for 60 seconds")
    recent = any(t - datetime.fromisoformat(x["updatedAt"]) < timedelta(minutes=15)
                 for x in repo.list("urge", user=g["user"], won=True))
    save(repo, "urge", {**g, **f.model_dump(), "won": True})
    return dict(xp=0, tokens=0, surge=False, card="") if recent else grant(repo, g["user"], 5, 2)

def spend(repo, uid, n):
    u = need(repo, "user", uid)
    if not 0 < n <= u["tokens"]: raise AppError("Not enough tokens")
    save(repo, "user", {**u, "tokens": u["tokens"] - n})
    return {"minutes": n}

def analytics(repo, uid):
    logs = repo.list("log", user=uid, done=True)
    wins = repo.list("urge", user=uid, won=True)
    out = []
    for i in range(13, -1, -1):
        d = date.today() - timedelta(days=i)
        h = [x for x in logs if x["day"] == d.isoformat()]
        w = [x for x in wins if x["createdAt"][:10] == d.isoformat()]
        avg = lambda k: round(sum(x[k] for x in h + w) / len(h + w), 1) if h + w else None
        out.append(dict(day=d.strftime("%d/%m"), habits=len(h), wins=len(w), mood=avg("mood"), energy=avg("energy")))
    return out

def export(repo, uid, fmt):
    data = {"profile": need(repo, "user", uid), **{k: repo.list(k, user=uid) for k in ("habit", "log", "urge", "quarantine")}}
    if fmt == "json": return json.dumps(data, indent=2), "application/json"
    buf = io.StringIO()
    cols = ["day", "habit", "done", "mood", "energy", "note"]
    w = csv.writer(buf); w.writerow(cols)
    w.writerows([domain.csv_safe(x.get(c)) for c in cols] for x in data["log"])
    return buf.getvalue(), "text/csv"
