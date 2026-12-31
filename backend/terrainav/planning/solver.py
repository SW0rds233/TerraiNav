"""Deterministic patrol selection. Never treat a heuristic miss as a proof of infeasibility."""
from math import ceil, inf

from .tours import EXACT_LIMIT, SWEEPS, Network

VERSION = "inspection-v3.1"


def summary(tour, required=()):
    if tour is not None:
        return dict(visits=list(tour.visits), seconds=tour.seconds, value=tour.value,
                    missing=[i for i in required if i not in tour.visits])


def solve(start, stops, speed, budget, settings):
    """The caller has already resolved the account, due scope and required point identities."""
    net = Network(start, stops, speed, settings)
    must = tuple(settings["required"])
    all_stops = settings["mode"] == "all"
    weighted = not all_stops and settings["objective"] == "value"
    limit = inf if all_stops else budget * 60
    exact = len(stops) <= EXACT_LIMIT
    steps = []
    pools = list(net.subsets(net.ids)) if exact else []
    required = set(must)
    pool = [r for r in pools if required.issubset(r.visits)]
    base = next(r for r in pool if len(r.visits) == len(must)) if exact else net.mandatory(must)
    minimum = base.seconds if len(must) <= EXACT_LIMIT else None

    def rank(tour):
        return (-tour.value if weighted else -len(tour.visits), tour.seconds, tour.visits)

    def smart(seconds, constrained=True):
        if exact:
            choices = pool if constrained else pools
            return min((r for r in choices if r.seconds <= seconds), key=rank, default=None)
        seed = base if constrained else net.tour(())
        extra = [i for i in net.ids if i not in seed.visits]
        route = net.insert(seed, extra, seconds, weighted)
        if not route:
            return None
        if len(route.visits) < len(net.ids):
            route = net.exchange(route, seed.visits, seconds, weighted)
            # Fill time released by swapping or shortening an earlier segment.
            left = [i for i in extra if i not in route.visits]
            route = net.insert(route, left, seconds, weighted)
        return route

    alternatives = {name: net.legacy(name, limit) for name in ("entered", "nearest")}
    optimized = smart(limit)
    if not exact:
        # Keep a feasible baseline if the bounded insertion search did worse.
        optimized = min((r for r in [optimized, *alternatives.values()]
                         if r and required.issubset(r.visits)), key=rank, default=None)
    alternatives["smart"] = optimized
    route = alternatives[settings["strategy"]]
    if minimum is not None and minimum > limit:
        status = "infeasible"
    elif optimized is None:
        status = "unknown"
    elif route is None or not required.issubset(route.visits):
        status = "conflict"
    elif not route.visits:
        status = "empty"
    else:
        status = "ok"
    selected = net.details(route, must) if status == "ok" else None
    if selected:
        reason = "sequence" if settings["strategy"] != "smart" else (
            "search" if not exact else "value" if weighted else "budget")
        selected["reason"] = reason if selected["deferred"] else None

    trials = []
    if not all_stops:
        if exact:
            fastest = {}
            for r in pool:
                n = len(r.visits)
                if n and (n not in fastest or r.seconds < fastest[n].seconds):
                    fastest[n] = r
            for count, r in sorted(fastest.items()):
                if r.seconds > limit:
                    steps.append(dict(count=count, budget=ceil(r.seconds/60), **summary(r)))
        for increase in (5, 10):
            candidate = smart(limit + increase*60)
            if optimized and (not candidate or rank(optimized) < rank(candidate)):
                candidate = optimized
            if candidate and candidate.visits:
                trials.append(dict(budget=budget+increase, **summary(candidate)))

    return dict(version=VERSION, costModel="great-circle-6371008.8-v1", exact=exact, minimum=minimum,
                engine="held-karp" if exact else "insertion-2opt", sweeps=0 if exact else SWEEPS,
                seed=None, timeLimitMs=None, status=status, eligible=list(stops), required=list(must),
                selected=selected, choices={k: summary(v, must) for k, v in alternatives.items()},
                unlocked=summary(smart(limit, False)) if must and not all_stops else None,
                steps=steps, trials=trials)
