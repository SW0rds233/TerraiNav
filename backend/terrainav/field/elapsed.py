"""Split elapsed minutes by the situation immediately before each recorded transition."""
from .timing import _minutes


def measure_log(record, log):
    clock = [_minutes(e["at"]) for e in log]
    total = int((clock[-1] - clock[0]).total_seconds())
    waits = travel = dwell = leg = 0
    paused = False
    visits = []
    onsite = None
    for index in range(1, len(log)):
        seconds = int((clock[index] - clock[index - 1]).total_seconds())
        if paused:
            waits += seconds
        elif onsite is not None:
            dwell += seconds
            onsite["staySeconds"] += seconds
        else:
            travel += seconds
            leg += seconds
        event = log[index]
        action = event["action"]
        if action == "arrive":
            onsite = dict(point=event["point"], arrival=event["at"], travelSeconds=leg, staySeconds=0)
            leg = 0
        elif action == "finish":
            visits.append(dict(**onsite, finished=event["at"]))
            onsite = None
        elif action in ("pause", "resume"):
            paused = action == "pause"
    plan = record["plan"]["selected"]
    complete = [v["point"] for v in visits] == plan["visits"]
    return dict(revision=1, source="steps", departed=log[0]["at"], returned=log[-1]["at"],
                visits=visits, totalSeconds=total, pauseSeconds=waits, staySeconds=dwell,
                travelSeconds=travel, returnSeconds=leg, differenceSeconds=total-plan["seconds"] if complete else None,
                completeRoute=complete,
                overBudget=record["planning"]["mode"] != "all" and total > 60 * record["budget"])
