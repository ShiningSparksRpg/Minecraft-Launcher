"""Account-bound desktop client for Sparky Project's existing quest slots."""
from dataclasses import dataclass
from datetime import date

from native_services import check, number

PATH = "/api/project/growth/v1/me/tasks"
SLOTS = {"daily": 3, "weekly": 5, "monthly": 10}


@dataclass(frozen=True)
class Quest:
    task_no: int
    title: str
    instruction: str
    difficulty: str
    current: int
    target: int
    xp: int
    claimed: bool

    @property
    def ready(self):
        return not self.claimed and self.current == self.target


@dataclass(frozen=True)
class Plan:
    actor: str
    period: str
    start: str
    can_swap: bool
    quests: tuple[Quest, ...]

    def _apply(self, client, slot, action):
        client._require_account()
        check(client.account.id == self.actor and number(slot) and slot < len(self.quests))
        task = self.quests[slot]
        check(not task.claimed)
        if action == "claim":
            check(task.ready)
        else:
            check(action == "swap" and self.period == "daily" and self.can_swap)
        # No client-side reward amount or user ID. Never replay a failed write.
        data = client._request("PUT", PATH, json=dict(action=action, period=self.period,
                               startDate=self.start, taskNo=task.task_no, slot=slot)).get("data")
        check(isinstance(data, dict))
        return data

    def claim(self, client, slot):
        data = self._apply(client, slot, "claim")
        check(number(data.get("xp")) and data["xp"] == self.quests[slot].xp)
        return data["xp"]

    def swap(self, client, slot):
        plan = _parse(self.actor, self.period, self._apply(client, slot, "swap"))
        check(plan.start == self.start and not plan.can_swap)
        check(plan.quests[slot].task_no not in {q.task_no for q in self.quests})
        check(all(q.task_no == self.quests[i].task_no for i, q in enumerate(plan.quests) if i != slot))
        return plan


def _parse(actor, period, data):
    check(isinstance(data, dict) and data.get("period") == period)
    start, swap, rows = data.get("startDate"), data.get("canSwap"), data.get("items")
    check(isinstance(start, str) and len(start) == 10)
    try:
        day = date.fromisoformat(start)
    except ValueError:
        check(False)
    check(start == day.isoformat() and (period != "weekly" or day.weekday() == 0)
          and (period != "monthly" or day.day == 1))
    check(type(swap) is bool and (not swap or period == "daily"))
    check(isinstance(rows, list) and len(rows) == SLOTS[period])
    tasks = []
    for index, row in enumerate(rows):
        check(isinstance(row, dict))
        check(all(number(row.get(k)) for k in ("slot", "taskNo", "current", "target", "xp")))
        check(row["slot"] == index and row["target"] > 0 and row["current"] <= row["target"])
        check(row["xp"] > 0 and type(row.get("claimed")) is bool)
        check(row.get("difficulty") in ("easy", "normal", "hard"))
        for key in ("title", "instruction"):
            check(isinstance(row.get(key), str) and 0 < len(row[key].strip()) <= 1024)
        tasks.append(Quest(row["taskNo"], row["title"], row["instruction"], row["difficulty"],
                           row["current"], row["target"], row["xp"], row["claimed"]))
    check(len({q.task_no for q in tasks}) == len(tasks))
    check(not swap or any(not q.claimed for q in tasks))
    return Plan(actor, period, start, swap, tuple(tasks))


def load(client, period="daily"):
    client._require_account()
    check(isinstance(period, str) and period in SLOTS)
    actor = client.account.id
    data = client._request("PUT", PATH, json={"period": period, "action": "list"})
    check(client.account and client.account.id == actor)
    return _parse(actor, period, data.get("data"))
