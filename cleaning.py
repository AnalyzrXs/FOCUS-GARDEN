"""Pure input cleaning. No database or web code, so it is easy to test."""
import re
from datetime import datetime

def text(v) -> str:
    return " ".join(str(v if v is not None else "").split())

def key(v) -> str:
    return text(v).casefold()

def minutes(v) -> int:
    """25, '25 min', '1.5 hours' -> whole minutes."""
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(m|mins?|minutes?|h|hrs?|hours?)?", key(v))
    if not m: raise ValueError(f"minutes: cannot read {v!r}")
    return round(float(m[1]) * (60 if (m[2] or "m").startswith("h") else 1))

def date(v) -> str:
    """YYYY-MM-DD or DD/MM/YYYY -> ISO."""
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try: return datetime.strptime(text(v), fmt).date().isoformat()
        except ValueError: pass
    raise ValueError(f"start_date: cannot read {v!r}")

def habit(raw) -> tuple[dict, list[str]]:
    """Keep known non-empty fields. Return (clean, errors); never drop silently."""
    if not isinstance(raw, dict): return {}, ["record must be an object"]
    rules = {"title": text, "proof": key, "minutes": minutes, "start_date": date}
    out, errors = {}, [f"unknown field ignored: {k}" for k in raw if k not in rules]
    for name, fn in rules.items():
        if text(raw.get(name)):
            try: out[name] = fn(raw[name])
            except ValueError as e: errors.append(str(e))
    return out, errors
