"""Closed tours in metres and seconds. None denotes the depot, never a grid or a stop ID."""
from dataclasses import dataclass
from math import asin, cos, fsum, radians, sin, sqrt

EXACT_LIMIT = 12
SWEEPS = 3


def metres(a, b):
    h = (sin(radians(b[0]-a[0])/2)**2
         + cos(radians(a[0])) * cos(radians(b[0])) * sin(radians(b[1]-a[1])/2)**2)
    return 12742017.6 * asin(sqrt(min(1, h)))


@dataclass(frozen=True)
class Tour:
    visits: tuple
    seconds: float
    value: int


class Network:
    def __init__(self, start, stops, speed, settings):
        positions = {None: start, **stops}
        self.ids = tuple(stops)
        self.rate = 3.6 / speed
        self.dwell = {i: settings["dwell"][str(i)] for i in stops}
        self.weight = {i: settings["weights"][str(i)] for i in stops}
        self.distance = {i: {} for i in positions}
        for i, a in positions.items():
            for j, b in positions.items():
                if j not in self.distance[i]:
                    self.distance[i][j] = self.distance[j][i] = metres(a, b)

    def tour(self, visits):
        visits = tuple(visits)
        path = (None, *visits, None)
        travel = fsum(self.distance[a][b] * self.rate for a, b in zip(path, path[1:]))
        return Tour(visits, travel + sum(self.dwell[i] for i in visits), sum(self.weight[i] for i in visits))

    def details(self, tour, required):
        path = (None, *tour.visits, None)
        legs = []
        for a, b in zip(path, path[1:]):
            d = self.distance[a][b]
            legs.append(dict(to=b, metres=d, travel=d*self.rate, dwell=self.dwell.get(b, 0)))
        return dict(visits=list(tour.visits), seconds=tour.seconds, value=tour.value, legs=legs,
                    metres=fsum(leg["metres"] for leg in legs),
                    deferred=[i for i in self.ids if i not in tour.visits],
                    missing=[i for i in required if i not in tour.visits])

    def subsets(self, ids):
        """Held–Karp. Keep one shortest open path per subset and last stop, then close every subset."""
        yield self.tour(())
        paths = {}
        for mask in range(1, 1 << len(ids)):
            current = {}
            for k, last in enumerate(ids):
                if not mask & (1 << k):
                    continue
                prev = mask ^ (1 << k)
                if prev:
                    cost, order = min((d + self.distance[i][last], order)
                                      for i, (d, order) in paths[prev].items())
                else:
                    cost, order = self.distance[None][last], ()
                current[last] = cost, (*order, last)
            paths[mask] = current
            _, best = min((d + self.distance[i][None], order) for i, (d, order) in current.items())
            yield self.tour(best)

    def legacy(self, order, limit):
        remaining, path = list(self.ids), []
        while remaining:
            last = path[-1] if path else None
            i = remaining[0] if order == "entered" else min(remaining, key=self.distance[last].get)
            remaining.remove(i)
            if self.tour([*path, i]).seconds <= limit:
                path.append(i)
        return self.tour(path)

    def improve(self, order):
        """Bounded best-improvement 2-opt, including the edges to and from the start."""
        path = [None, *order, None]
        d = self.distance
        for _ in range(SWEEPS):
            best = (0, 0, 0)
            for i in range(1, len(path)-2):
                a, b = path[i-1], path[i]
                for j in range(i+1, len(path)-1):
                    c, e = path[j], path[j+1]
                    best = min(best, (d[a][c]+d[b][e]-d[a][b]-d[c][e], i, j))
            delta, i, j = best
            if delta >= -1e-8:
                break
            path[i:j+1] = reversed(path[i:j+1])
        return self.tour(path[1:-1])

    def mandatory(self, required):
        if len(required) <= EXACT_LIMIT:
            return min((r for r in self.subsets(required) if len(r.visits) == len(required)), key=lambda r: r.seconds)
        return self.insert(self.tour(()), required, float("inf"), False)

    def insert(self, base, candidates, limit, weighted):
        """Update cheapest insertion costs only where a new edge could change them."""
        d = self.distance
        def cost(i, a, b):
            return (d[a][i]+d[i][b]-d[a][b])*self.rate + self.dwell[i]
        def cheapest(i, edges):
            return min((cost(i, a, b), k, a, b) for k, (a, b) in enumerate(edges))

        if base.seconds > limit:
            return None
        path = [None, *base.visits, None]
        edges = list(zip(path, path[1:]))
        added = {i: cheapest(i, edges) for i in candidates}
        current = base
        while added:
            def rank(i):
                extra = added[i][0]
                return (extra / self.weight[i] if weighted else extra, extra, i)
            stop = min(added, key=rank)
            _, k, a, b = added.pop(stop)
            trial = self.tour((*current.visits[:k], stop, *current.visits[k:]))
            if trial.seconds > limit:
                if not weighted and trial.seconds > limit + 1e-7:
                    break
                continue
            current = trial
            edges[k:k+1] = [(a, stop), (stop, b)]
            for i, (delta, index, x, y) in added.items():
                if index == k:
                    added[i] = cheapest(i, edges)
                else:
                    added[i] = min((delta, index + (index > k), x, y),
                                   (cost(i, a, stop), k, a, stop), (cost(i, stop, b), k+1, stop, b))
        better = self.improve(current.visits)
        return better if better.seconds < current.seconds else current

    def exchange(self, route, protected, limit, weighted):
        """One bounded swap of optional stops can improve value or release time for another visit."""
        fixed = set(protected)
        left = [i for i in self.ids if i not in route.visits]
        path = (None, *route.visits, None)
        best = None
        for k, old in enumerate(route.visits, 1):
            if old in fixed:
                continue
            a, b = path[k-1], path[k+1]
            d = self.distance
            for new in left:
                gain = self.weight[new] - self.weight[old] if weighted else 0
                delta = ((d[a][new] + d[new][b] - d[a][old] - d[old][b]) * self.rate
                         + self.dwell[new] - self.dwell[old])
                if gain < 0 or (not gain and delta >= -1e-8) or route.seconds + delta > limit + 1e-8:
                    continue
                key = (-gain, delta, k, new)
                if best is None or key < best:
                    best = key
        if best is None:
            return route
        _, _, k, new = best
        candidate = self.improve((*path[1:k], new, *path[k+1:-1]))
        return candidate if candidate.seconds <= limit else route
