"""Contour backgrounds and transparent overlays share the registered pixel grid."""
import io

from matplotlib.figure import Figure
import numpy as np
from PIL import Image
from scipy.ndimage import zoom as resize_grid

from inspection import grid_centers, location, projected_bounds


TILE_SIZE = 256


def _grid(points, samples, fetch):
    heights = fetch(points)
    if heights is None or len(heights) != len(points):
        raise OSError("无法获取完整高程数据")
    grid = np.asarray(heights, dtype=float).reshape((samples, samples))
    if not np.isfinite(grid).all() or (grid == -9999).any():
        raise OSError("高程数据缺失")
    return grid


def _render(grid, width, height, *, overlay=False, tile=False):
    big = resize_grid(grid, TILE_SIZE / len(grid), order=1, grid_mode=True, mode="nearest")
    low = np.floor(grid.min() / 10) * 10
    high = max(low + 10, np.ceil(grid.max() / 10) * 10)
    span = np.ptp(grid) if overlay else high - low
    thresholds = (20, 80, 200) if tile else (30, 100, 300)
    step = (5, 10, 25, 50)[sum(span > limit for limit in thresholds)]
    levels = np.arange(low, (grid.max() if overlay else high) + step / 2, step)

    dpi = 100
    size = np.nextafter(np.array([width, height]) / dpi, np.inf)
    fig = Figure(figsize=size, dpi=dpi)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.imshow(big, cmap="terrain", alpha=0.35 if overlay else 1, origin="upper", aspect="auto",
              vmin=low, vmax=high, extent=[0, width, height, 0], interpolation="bicubic")
    if np.ptp(grid) > 0:
        centers = (np.arange(TILE_SIZE) + .5) / TILE_SIZE
        lines = ax.contour(centers * width, centers * height, big, levels=levels,
                           colors="#1a1a2e" if overlay else "k",
                           linewidths=1.2 if overlay else (0.4 if tile else 0.6),
                           alpha=0.85 if overlay else (0.7 if tile else 0.8))
        ax.clabel(lines, inline=True, fontsize=7 if overlay else (5 if tile else 6), fmt="%d")
    ax.axis("off")
    ax.set_xlim(0, width)
    ax.set_ylim(height, 0)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, transparent=overlay, pad_inches=0)
    return buf.getvalue()


def _background(x, y, zoom, cols, rows, fetch, *, tile=False):
    samples = 10 if tile else 20
    points = [location((x + (i + .5) * cols / samples) * TILE_SIZE,
                       (y + (j + .5) * rows / samples) * TILE_SIZE, zoom)
              for j in range(samples) for i in range(samples)]
    return _render(_grid(points, samples, fetch), cols * TILE_SIZE, rows * TILE_SIZE, tile=tile)


def contour_image(x, y, zoom, cols, rows, fetch):
    data = _background(x, y, zoom, cols, rows, fetch)
    with Image.open(io.BytesIO(data)) as image:
        return image.convert("RGB")


def contour_tile(x, y, zoom, fetch):
    return _background(x, y, zoom, 1, 1, fetch, tile=True)


def contour_overlay(bounds, zoom, fetch):
    left, top, right, bottom = projected_bounds(bounds, zoom)
    width, height = round(right - left), round(bottom - top)
    if not (1 <= width <= 2560 and 1 <= height <= 2560):
        raise ValueError("等高线选区尺寸无效，请调整地图范围")
    points = grid_centers(bounds, 20, 20)
    return _render(_grid(points, 20, fetch), width, height, overlay=True)
