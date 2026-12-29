"""Business rules as pure functions."""
import random

CARDS = ["Testing yourself usually beats rereading.", "Spacing study over days helps memory.",
         "Keeping your phone in another room removes a cue."]

def audit(answers, screen):
    score = 100 - sum(answers) * 4
    cut = 0.10 if score >= 70 else 0.20 if score >= 45 else 0.30
    return score, round(screen * (1 - cut))

def reward(dry, xp=10, tokens=5, rng=random.random):
    surge = dry >= 6 or rng() < 0.25
    return dict(surge=surge, xp=xp * (2 if surge else 1), tokens=tokens + (10 if rng() < 0.15 else 0),
                card=random.choice(CARDS) if rng() < 0.2 else "")

def proof_error(habit, log, note):
    if habit["proof"] == "timer" and log["verified"] < habit["minutes"] * 60 - 3: return "Finish the focus timer first"
    if habit["proof"] == "note" and len(note.split()) < 8: return "Write at least 8 words"
    if habit["proof"] == "photo" and not log["image"]: return "Add a photo first"

def csv_safe(v):
    """Stop spreadsheet apps running exported text as a formula."""
    s = str(v if v is not None else "")
    return "'" + s if s.startswith(("=", "+", "-", "@")) else s
