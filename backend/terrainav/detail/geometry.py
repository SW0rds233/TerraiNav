"""Clip straight Web Mercator edges, but measure coverage on the sphere."""
import math

from inspection import location, pixel_box, world_pixel

RADIUS = 6371008.8
EPS = 1e-11


def _xy(position):
    return world_pixel(*position, 0)


def _ll(point):
    return location(*point, 0)


def _turn(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])


def _intersects(a, b, c, d):
    for i in (0, 1):
        if max(min(a[i], b[i]), min(c[i], d[i])) > min(max(a[i], b[i]), max(c[i], d[i])) + EPS:
            return False
    return _turn(a, b, c)*_turn(a, b, d) <= 0 and _turn(c, d, a)*_turn(c, d, b) <= 0


def polygon(geometry, bounds):
    if (not isinstance(geometry, dict) or set(geometry) != {"vertices", "shape", "crs"}
            or geometry.get("crs") != "EPSG:4326" or geometry["shape"] not in ("rectangle", "polygon", "freehand")):
        raise ValueError("请选择经纬度矩形、多边形或手绘区域")
    vertices = geometry["vertices"]
    if not isinstance(vertices, list) or not 3 <= len(vertices) <= 128:
        raise ValueError("边界需要 3 至 128 个顶点")
    ring = []
    for point in vertices:
        if (not isinstance(point, list) or len(point) != 2
                or not all(type(v) in (int, float) and -180 <= v <= 180 for v in point)
                or not bounds["south"]-EPS <= point[0] <= bounds["north"]+EPS
                or not bounds["west"]-EPS <= point[1] <= bounds["east"]+EPS):
            raise ValueError("请将边界画在当前固定选区内")
        ring.append(_xy(point))
    if geometry["shape"] == "rectangle" and (len(ring) != 4 or len({p[0] for p in ring}) != 2
                                             or len({p[1] for p in ring}) != 2):
        raise ValueError("矩形需四个角点")
    if len(set(ring)) != len(ring) or area(ring) < 0.01:
        raise ValueError("边界重复或区域过小")
    for i, a in enumerate(ring):
        for j in range(i+1, len(ring)):
            if j == i+1 or (i == 0 and j == len(ring)-1):
                continue
            if _intersects(ring[i-1], a, ring[j-1], ring[j]):
                raise ValueError("边界不能自交，请调整顶点")
    return ring


def area(ring):
    if len(ring) < 3:
        return 0.
    # Integrate sin(latitude) d(longitude). Subtracting a local origin avoids
    # cancellation on small footprints. Horizontal/vertical grid edges are exact.
    def sine(y):
        return math.tanh(math.pi * (1 - y / 128))
    origin = sine(ring[0][1])
    def segment(a, b):
        avg = (sine(a[1]) + 4 * sine((a[1] + b[1]) / 2) + sine(b[1])) / 6
        return (b[0] - a[0]) * (avg - origin)
    return abs(math.fsum(segment(ring[i-1], p) for i, p in enumerate(ring))) * math.pi / 128 * RADIUS**2


def rectangle(cell):
    x, y = _xy(cell["nw"])
    xx, yy = _xy(cell["se"])
    return [(x, y), (xx, y), (xx, yy), (x, yy)]


def clip(ring, box):
    # Sutherland-Hodgman clipping against a convex, axis-aligned grid cell.
    for axis, edge, sign in ((0, box[0][0], 1), (0, box[2][0], -1),
                             (1, box[0][1], 1), (1, box[2][1], -1)):
        if not ring:
            break
        result = []
        prev = ring[-1]
        inside = sign * (prev[axis] - edge) >= 0
        for point in ring:
            now = sign * (point[axis] - edge) >= 0
            if now != inside:
                t = (edge - prev[axis]) / (point[axis] - prev[axis])
                result.append(tuple(edge if j == axis else prev[j] + t*(point[j]-prev[j]) for j in (0, 1)))
            if now:
                result.append(point)
            prev, inside = point, now
        ring = result
    return ring


def overlaps(cells, polygons):
    pieces = [(p, min(x for x, _ in p), max(x for x, _ in p),
               min(y for _, y in p), max(y for _, y in p)) for p in polygons]
    matches = []
    for cell in cells:
        box = rectangle(cell)
        (left, top), (right, bottom) = box[0], box[2]
        total, parts = 0., []
        for ring, x, xx, y, yy in pieces:
            if x >= right-EPS or xx <= left+EPS or y >= bottom-EPS or yy <= top+EPS:
                continue
            clipped = clip(ring, box)
            part = area(clipped)
            if part > 1e-5:
                parts.append([_ll(p) for p in clipped])
                total += part
        if parts:
            matches.append(dict(cell_id=cell["id"], area_m2=total, fraction=min(1., total/area(box)), parts=parts))
    return matches


def contains_point(part, point):
    """Match the straight projected edges used to clip and display an accepted region."""
    x, y = _xy(point)
    ring = [_xy(p) for p in part]
    inside = False
    for i, (u, v) in enumerate(ring):
        a, b = ring[i-1]
        if (min(a, u)-EPS <= x <= max(a, u)+EPS and min(b, v)-EPS <= y <= max(b, v)+EPS
                and abs(_turn((a, b), (u, v), (x, y))) <= EPS * math.hypot(u-a, v-b)):
            return True
        if (b > y) != (v > y) and x < a + (u-a)*(y-b)/(v-b):
            inside = not inside
    return inside


def fragments(matches):
    return [[_xy(point) for point in part] for m in matches for part in m["parts"]]


def children(parent, size, width, height):
    left, top = _xy(parent["nw"])
    right, bottom = _xy(parent["se"])
    def at(x, y):
        return _ll((left+(right-left)*x/width, top+(bottom-top)*y/height))

    result = []
    for i in range(size**2):
        r, c = divmod(i, size)
        x, y, xx, yy = pixel_box(width, height, size, size, r, c)
        cell = dict(id=i+1, parent_id=parent["id"], path=f'{parent["id"]:02d}/{size}/{r+1}/{c+1}',
                    row=r, col=c, nw=at(x, y), se=at(xx, yy), center=at((x+xx)/2, (y+yy)/2),
                    pixel_window=[x, y, xx, yy])
        result.append(dict(cell, area_m2=area(rectangle(cell))))
    return result
