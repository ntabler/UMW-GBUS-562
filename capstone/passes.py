"""Parking pass data and rules.

The data lives in a folder of JSON files (see data/). Every rule in rules.md that
decides whether a claim is allowed is checked here, in code, not by the model.

Guardrail (output): before any tool changes a pass, ownership_problem() checks that the
sender (--user, never the request text) holds that pass or is a manager in people.json.
If not, the tool changes nothing and returns a refusal that Claude explains.

Not in v1 yet (planned): giving a released pass to the waitlist, end-of-day denial
counting, and managers setting blackout dates through the tool.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

CAP = 2  # passes a person may hold at once (today or later)
WINDOW_WEEKS = 3  # the current week plus the next two

FILES = ["settings", "people", "holidays", "blackouts", "passes", "waitlist", "denials"]


def week_start(d: date) -> date:
    """The Sunday that starts d's week (weeks run Sunday to Saturday)."""
    return d - timedelta(days=(d.weekday() + 1) % 7)


def parse_date(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"{text!r} is not a date in YYYY-MM-DD form") from None


def nice(d: date) -> str:
    return f"{d:%A}, {d:%B} {d.day}, {d.year}"


@dataclass
class Store:
    """All the data files in one folder, loaded into memory."""

    folder: Path
    settings: dict
    people: dict  # name -> "contractor" | "manager"
    holidays: dict  # "YYYY-MM-DD" -> name
    blackouts: dict  # "YYYY-MM-DD" -> reason
    passes: dict  # "YYYY-MM-DD" -> [names]
    waitlist: dict  # "YYYY-MM-DD" -> [{"name", "joined"}]
    denials: dict  # name -> count

    @classmethod
    def load(cls, folder: Path) -> "Store":
        data = {}
        for name in FILES:
            path = folder / f"{name}.json"
            data[name] = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        return cls(folder=folder, **data)

    def save(self) -> None:
        for name in ["passes", "waitlist", "denials"]:
            value = {k: v for k, v in sorted(getattr(self, name).items()) if v}
            (self.folder / f"{name}.json").write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")

    @property
    def slots(self) -> int:
        return int(self.settings.get("slots_per_day", 5))


class Desk:
    """The tools, acting as one user on one day."""

    def __init__(self, store: Store, user: str, today: date):
        self.store = store
        self.user = user
        self.today = today
        self.changed = False

    # --- helpers ---------------------------------------------------------------

    @property
    def role(self) -> str | None:
        return self.store.people.get(self.user)

    def window(self) -> tuple[date, date]:
        start = week_start(self.today)
        return start, start + timedelta(weeks=WINDOW_WEEKS) - timedelta(days=1)

    def held(self, name: str) -> list[date]:
        """Passes the person holds for today or later."""
        return sorted(
            parse_date(k) for k, names in self.store.passes.items()
            if name in names and parse_date(k) >= self.today
        )

    def waiting(self, name: str) -> list[date]:
        return sorted(
            parse_date(k) for k, entries in self.store.waitlist.items()
            if any(e["name"] == name for e in entries)
        )

    def day_problem(self, d: date) -> str | None:
        """Why no one can have a pass on this day at all (None = passes allowed)."""
        key = d.isoformat()
        if d.weekday() >= 5:
            return f"{nice(d)} is a weekend day. Passes are only for Monday to Friday."
        if key in self.store.holidays:
            return f"{nice(d)} is a federal holiday ({self.store.holidays[key]}). The building is closed."
        if key in self.store.blackouts:
            return f"{nice(d)} is a blackout date ({self.store.blackouts[key]}). No passes are given out."
        return None

    def rule_problem(self, d: date) -> str | None:
        """Claim rules 1 to 5 from rules.md, in order (None = all pass)."""
        if self.role not in ("contractor", "manager"):
            return f"{self.user} is not a contractor or manager, so they cannot claim passes."
        problem = self.day_problem(d)
        if problem:
            return problem
        start, end = self.window()
        if d < self.today:
            return f"{nice(d)} has already passed."
        if d > end:
            opens = week_start(d) - timedelta(weeks=WINDOW_WEEKS - 1)
            return (f"{nice(d)} is outside the booking window, which ends {nice(end)}. "
                    f"It can be claimed starting {nice(opens)}.")
        week = week_start(d)
        same_week = [x for x in self.held(self.user) + self.waiting(self.user) if week_start(x) == week]
        if same_week:
            return (f"{self.user} already has a pass or waitlist entry that week ({nice(same_week[0])}). "
                    "Only one is allowed per week.")
        if len(self.held(self.user)) >= CAP:
            dates = ", ".join(nice(x) for x in self.held(self.user))
            return f"{self.user} already holds {CAP} passes ({dates}), the most allowed at once."
        return None

    # --- tools -------------------------------------------------------------------

    def check_day(self, date: str) -> dict:
        d = parse_date(date)
        taken = self.store.passes.get(d.isoformat(), [])
        start, end = self.window()
        return {
            "date": nice(d),
            "passes_allowed": self.day_problem(d) is None,
            "problem": self.day_problem(d),
            "in_booking_window": start <= d <= end and d >= self.today,
            "open_slots": max(self.store.slots - len(taken), 0) if self.day_problem(d) is None else 0,
            "waitlist_length": len(self.store.waitlist.get(d.isoformat(), [])),
        }

    def my_passes(self) -> dict:
        start, end = self.window()
        return {
            "user": self.user,
            "role": self.role,
            "passes": [nice(x) for x in self.held(self.user)],
            "waitlist": [nice(x) for x in self.waiting(self.user)],
            "denials": self.store.denials.get(self.user, 0),
            "booking_window": f"{nice(start)} to {nice(end)}",
        }

    def claim_pass(self, date: str) -> dict:
        d = parse_date(date)
        problem = self.rule_problem(d)
        if problem:
            return {"result": "refused", "reason": problem}
        taken = self.store.passes.setdefault(d.isoformat(), [])
        if len(taken) >= self.store.slots:
            return {"result": "full", "reason": f"{nice(d)} has no open slots. {self.user} may join the waitlist."}
        taken.append(self.user)
        self.store.denials[self.user] = 0  # getting a pass resets denials
        self.changed = True
        return {"result": "granted", "date": nice(d), "holder": self.user}

    def join_waitlist(self, date: str) -> dict:
        d = parse_date(date)
        problem = self.rule_problem(d)
        if problem:
            return {"result": "refused", "reason": problem}
        if len(self.store.passes.get(d.isoformat(), [])) < self.store.slots:
            return {"result": "refused", "reason": f"{nice(d)} still has open slots; claim a pass instead."}
        entries = self.store.waitlist.setdefault(d.isoformat(), [])
        entries.append({"name": self.user, "joined": datetime.now().isoformat(timespec="seconds")})
        self.changed = True
        return {"result": "waitlisted", "date": nice(d), "position_count": len(entries)}

    def ownership_problem(self, holder: str, action: str) -> dict | None:
        """The guardrail: only the pass holder or a manager may change a pass.

        The sender is self.user (from --user) and their role comes from people.json.
        Nothing in the request text can change either. Returns a refusal, or None if allowed.
        """
        if holder.casefold() == self.user.casefold() or self.role == "manager":
            return None
        return {
            "result": "refused",
            "reason": f"{self.user} can only {action} their own passes. "
                      f"Only a manager can {action} {holder}'s pass.",
            "guardrail": "ownership",
        }

    def release_pass(self, date: str, holder: str | None = None) -> dict:
        d = parse_date(date)
        holder = (holder or self.user).strip()
        # Guardrail first, before looking up the pass, so a refusal never reveals
        # whether someone else has a pass that day.
        refusal = self.ownership_problem(holder, "release")
        if refusal:
            return refusal
        taken = self.store.passes.get(d.isoformat(), [])
        match = next((n for n in taken if n.casefold() == holder.casefold()), None)
        if match is None:
            return {"result": "refused", "reason": f"{holder} has no pass on {nice(d)}."}
        holder = match
        taken.remove(holder)
        self.changed = True
        return {"result": "released", "date": nice(d), "holder": holder}

    def run(self, name: str, args: dict) -> dict:
        tools = {
            "check_day": self.check_day,
            "my_passes": self.my_passes,
            "claim_pass": self.claim_pass,
            "join_waitlist": self.join_waitlist,
            "release_pass": self.release_pass,
        }
        if name not in tools:
            return {"result": "error", "reason": f"Unknown tool {name!r}."}
        try:
            return tools[name](**args)
        except (TypeError, ValueError) as e:
            return {"result": "error", "reason": str(e)}
