"""HTTP layer: parse, call one service inside one transaction, return."""
from pathlib import Path
from typing import Any, Literal
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from . import services as sv
from .repository import SQLiteRepo
from .schemas import *

app = FastAPI(title="Proof of Work")
ROOT = Path(__file__).resolve().parent.parent

def run(fn, *args):
    repo = SQLiteRepo()
    try:
        with repo.tx(): return fn(repo, *args)
    finally: repo.db.close()

@app.exception_handler(sv.AppError)
def failed(_, e): return JSONResponse({"detail": e.msg}, e.status)

@app.get("/")
def index(): return FileResponse(ROOT / "static" / "index.html")
@app.post("/api/users")
def onboard(a: Audit): return run(sv.onboard, a)
@app.get("/api/users/{uid}")
def state(uid: int): return run(sv.state, uid)
@app.put("/api/users/{uid}")
def profile(uid: int, p: Profile): return run(sv.update_profile, uid, p)
@app.post("/api/users/{uid}/habits")
def add_habit(uid: int, h: NewHabit): return run(sv.add_habit, uid, h)
@app.delete("/api/habits/{hid}")
def delete_habit(hid: int): return run(sv.delete_habit, hid)
@app.post("/api/users/{uid}/import")
def import_habits(uid: int, records: list[Any]): return run(sv.import_habits, uid, records)
@app.post("/api/habits/{hid}/start")
def start(hid: int): return run(sv.start, hid)
@app.post("/api/logs/{lid}/beat")
def beat(lid: int, b: Beat): return run(sv.beat, lid, b.visible)
@app.post("/api/logs/{lid}/image")
async def image(lid: int, request: Request):
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > 3_000_000: raise sv.AppError("Image must be under 3 MB", 413)
    return run(sv.attach_image, lid, bytes(data))
@app.post("/api/logs/{lid}/complete")
def complete(lid: int, c: CheckIn): return run(sv.complete, lid, c)
@app.post("/api/users/{uid}/urges")
def urge(uid: int): return run(sv.urge, uid)
@app.post("/api/urges/{gid}/win")
def win(gid: int, f: Feel): return run(sv.win, gid, f)
@app.post("/api/users/{uid}/spend/{n}")
def spend(uid: int, n: int): return run(sv.spend, uid, n)
@app.get("/api/users/{uid}/analytics")
def analytics(uid: int): return run(sv.analytics, uid)
@app.get("/api/users/{uid}/export")
def export(uid: int, format: Literal["json", "csv"] = "json"):
    body, kind = run(sv.export, uid, format)
    return Response(body, media_type=kind, headers={"Content-Disposition": f"attachment; filename=export.{format}"})
