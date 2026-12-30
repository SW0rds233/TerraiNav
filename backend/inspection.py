"""Map snapshot used by routine inspections and scheduled follow-ups."""

import base64
import io
import logging
import math
from concurrent.futures import ThreadPoolExecutor

from PIL import Image


def world_pixel(lat, lon, zoom):
    size = 256 * 2**zoom
    return ((lon + 180) / 360 * size,
            (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * size)


def tile_range(lo, hi):
    # Reprojecting an exact tile edge can put it a few ulps across the seam.
    return range(math.floor(round(lo / 256, 9)), math.ceil(round(hi / 256, 9)))


def location(x, y, zoom):
    size = 256 * 2**zoom
    return [math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / size)))),
            x / size * 360 - 180]


def grid_shape(rows, cols):
    """All map clients use rows first. Reject invalid sizes before requesting imagery."""
    def size(value):
        if isinstance(value, bool) or not str(value).strip().isdecimal():
            raise ValueError("行列数必须为正整数")
        return int(value)

    rows, cols = size(rows), size(cols)
    if not (1 <= rows <= 24 and 1 <= cols <= 24):
        raise ValueError("网格行列数须为 1 至 24")
    return rows, cols


def pixel_box(width, height, rows, cols, row, col):
    """Shared cut edges include the last pixel even for indivisible uploaded images."""
    return (col*width//cols, row*height//rows,
            (col+1)*width//cols, (row+1)*height//rows)


def projected_bounds(bounds, zoom):
    if not 0 <= zoom <= 19:
        raise ValueError("缩放须为 0 至 19")
    north, south, east, west = (float(bounds[k]) for k in ("north", "south", "east", "west"))
    if not (-85.051129 <= south < north <= 85.051129 and -180 <= west < east <= 180):
        raise ValueError("请在同一世界范围内选择有效区域")
    return (*world_pixel(north, west, zoom), *world_pixel(south, east, zoom))


def grid_centers(bounds, rows, cols):
    # Normalized Web Mercator coordinates are independent of the display zoom.
    left, top, right, bottom = projected_bounds(bounds, 0)
    return [location(left+(c+.5)*(right-left)/cols, top+(r+.5)*(bottom-top)/rows, 0)
            for r in range(rows) for c in range(cols)]


def capture_region(bounds, zoom, rows, cols, fetch_tile, *, surface=None):
    """Capture the exact submitted extent, including the mask of unavailable tiles."""
    rows, cols = grid_shape(rows, cols)
    left, top, right, bottom = projected_bounds(bounds, zoom)
    xs, ys = tile_range(left, right), tile_range(top, bottom)
    x0, x1, y0, y1 = xs.start, xs.stop, ys.start, ys.stop
    if x1 - x0 > 10 or y1 - y0 > 10 or right - left < cols or bottom - top < rows:
        raise ValueError("选区超出影像尺寸限制，请调整范围或网格")

    if surface:
        canvas = surface(x0, y0, zoom, x1-x0, y1-y0).convert("RGBA")
        tiles = []
    else:
        canvas = Image.new("RGBA", ((x1-x0)*256, (y1-y0)*256))
        tiles = [(x, y) for y in ys for x in xs]

    def load_tile(tile):
        try:
            with Image.open(io.BytesIO(fetch_tile(zoom, *tile))) as im:
                if im.size == (256, 256):
                    return im.convert("RGBA")
        except (OSError, ValueError) as exc:
            logging.warning("巡查底图瓦片 %s 加载失败: %s", tile, exc)
        return None

    failed = set()
    with ThreadPoolExecutor(max_workers=6) as pool:
        for (x, y), image in zip(tiles, pool.map(load_tile, tiles)):
            if image is None:
                failed.add((x, y))
            else:
                canvas.paste(image, ((x-x0)*256, (y-y0)*256))

    # Resample the fractional pixel extent once. Every cell boundary falls on
    # an integer output pixel, including the last row and column.
    cell_w = max(1, round((right-left)/cols))
    cell_h = max(1, round((bottom-top)/rows))
    cropped = canvas.transform(
        (cell_w*cols, cell_h*rows), Image.Transform.EXTENT,
        (left-x0*256, top-y0*256, right-x0*256, bottom-y0*256),
        Image.Resampling.NEAREST,
    )
    cells = []
    for r in range(rows):
        for c in range(cols):
            x, y = left + (right-left)*c/cols, top + (bottom-top)*r/rows
            xx, yy = left + (right-left)*(c+1)/cols, top + (bottom-top)*(r+1)/rows
            missing = any((tx, ty) in failed
                          for tx in tile_range(x, xx) for ty in tile_range(y, yy))
            cells.append(dict(id=r*cols+c+1, row=r, col=c, nw=location(x, y, zoom),
                              se=location(xx, yy, zoom), center=location((x+xx)/2, (y+yy)/2, zoom),
                              missing="影像缺失" if missing else None, cover=None, elevation_m=None))

    return cropped, cells


def snapshot(bounds, zoom, rows, cols, fetch_tile, elevations, classify=None):
    rows, cols = grid_shape(rows, cols)
    cropped, cells = capture_region(bounds, zoom, rows, cols, fetch_tile)
    cell_w, cell_h = cropped.width//cols, cropped.height//rows
    heights = elevations([cell["center"] for cell in cells])
    if heights and len(heights) == len(cells):
        for cell, h in zip(cells, heights):
            if isinstance(h, (float, int)) and math.isfinite(h):
                cell["elevation_m"] = h

    # The optional classifier adds context. Only missing imagery disables a stop.
    for cell in cells:
        cell["classification_status"] = "not_requested"
    if classify:
        def classify_cell(cell):
            if cell["missing"]:
                return
            x, y = cell["col"]*cell_w, cell["row"]*cell_h
            try:
                cell["cover"] = classify(cropped.crop((x, y, x+cell_w, y+cell_h)).convert("RGB"))
                cell["classification_status"] = "success"
            except Exception as exc:
                logging.warning("格 %s 地表识别失败: %s", cell["id"], type(exc).__name__)
                cell["classification_status"] = "failed"
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(classify_cell, cells))

    encoded = io.BytesIO()
    cropped.save(encoded, format="PNG")
    return dict(bounds={k: float(bounds[k]) for k in ("north", "south", "east", "west")},
                rows=rows, cols=cols, cells=cells,
                image="data:image/png;base64," + base64.b64encode(encoded.getvalue()).decode("ascii"))
