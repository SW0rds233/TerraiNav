"""Parent-only inputs. Never infer child evidence from the heatmap or a locked parent."""
from hashlib import sha256
from io import BytesIO

from PIL import Image, ImageChops, ImageStat

import terrain_evidence as evidence
from inspection import capture_region, projected_bounds, tile_range
from terrainav.terrain.scoring import assess_cell
from .geometry import children

# Trial sampling floor, not an accuracy claim. Reject undersized source crops.
MIN_SIDE = 40


def _bounds(parent):
    return dict(north=parent["nw"][0], west=parent["nw"][1], south=parent["se"][0], east=parent["se"][1])


def original(db, files, owner, source, parent):
    if not parent["image_digest"]:
        return None
    try:
        data = files.archived(db, owner, source["upload_url"])
        with Image.open(BytesIO(data)) as raster:
            if list(raster.size) != source["image_size"]:
                return None
            crop = raster.crop(parent["pixel_window"])
        if sha256(crop.tobytes()).hexdigest() == parent["image_digest"]:
            return crop
    except (OSError, ValueError):
        pass
    return None


def inspect(source, parent, size, mode, crop):
    meta = source["evidence"]
    dem = meta["profile"] == "relief"
    higher = mode == "higher"
    left, top, right, bottom = parent["pixel_window"]
    width, height = right-left, bottom-top
    zoom = meta["zoom"] + int(higher)
    reason = ""
    tiles = 0
    if higher:
        if dem:
            reason = "当前高程源没有更细采样尺度"
        elif zoom > 19:
            reason = "已到当前影像源的最高采集级别"
        else:
            x, y, xx, yy = projected_bounds(_bounds(parent), zoom)
            xs, ys = tile_range(x, xx), tile_range(y, yy)
            tiles = len(xs) * len(ys)
            if max(len(xs), len(ys)) > 10:
                reason = "局部影像超出单次采集范围"
            width, height = max(size, round((xx-x)/size)*size), max(size, round((yy-y)/size)*size)
    elif not dem:
        if not crop:
            reason = "原图缺失或无法核验，请先补图"
        elif min(width, height) // size < MIN_SIDE:
            reason = "原生分辨率不足，请减少细分或获取更清晰的影像"

    if not dem:
        reasons = {f.get("reason") for f in parent["facts"] if f.get("required")}
        if reasons.intersection({"阴影", "遮挡"}):
            reason = "阴影或遮挡无法靠同源裁切解决，请核对其他时相"
        elif "分辨率不足" in reasons and not higher:
            reason = "初判分辨率不足，需先获取可配准的更清晰影像"
        elif higher and min(width, height) // size < MIN_SIDE:
            reason = "提高一级后子格仍小于最低采样尺寸"
        elif not higher and crop and max(ImageStat.Stat(crop.convert("RGB")).stddev) < 1:
            reason = "影像没有足够可区分的细节"
    if min(width, height) < size:
        reason = "原图像素不足以覆盖子格"
    grid = children(parent, size, width, height) if min(width, height) >= size else []
    samples = [1 + len(evidence.dem_neighbors(c)) for c in grid]
    if dem and (not grid or min(samples) < 5):
        reason = "子格邻域采样间距不足 90 m，当前 DEM 无法支持该尺度"
    return dict(blocked=reason, zoom=zoom, tiles=tiles, image_size=[width, height],
                min_pixels=MIN_SIDE, samples=samples, parent_window=parent["pixel_window"],
                parent_size=[right-left, bottom-top], parent_digest=parent["image_digest"],
                source=meta["source"], captured_at=None if higher else meta["captured_at"],
                imagery_date=None if higher else meta["imagery_date"], profile=meta["profile"])


def collect(plan, parent, crop, fetch):
    """Higher zoom is only a request. Check actual coverage and reject simple upsampling."""
    if plan["profile"] == "relief":
        return None
    size = plan["size"]
    if plan["mode"] == "higher":
        photo, cells = capture_region(_bounds(parent), plan["zoom"], size, size, fetch)
        if any(c["missing"] for c in cells) or list(photo.size) != plan["image_size"]:
            raise ValueError("新影像缺片或像素范围不符，已保留父格")
        if any(abs(a-b) > 1e-8 for p, q in ((parent["nw"], cells[0]["nw"]), (parent["se"], cells[-1]["se"]))
               for a, b in zip(p, q)):
            raise ValueError("新影像配准不符")
        if min(w/h for w, h in zip(photo.size, plan["parent_size"])) < 1.5:
            raise ValueError("没有获得更高的原生采样密度")
        rgb = photo.convert("RGB")
        if max(ImageStat.Stat(rgb).stddev) < 1:
            raise ValueError("影像缺少可分辨细节，未发送模型请求")
        if crop:
            for method in (Image.Resampling.NEAREST, Image.Resampling.BILINEAR, Image.Resampling.BICUBIC):
                enlarged = crop.convert("RGB").resize(photo.size, method)
                difference = ImageStat.Stat(ImageChops.difference(rgb, enlarged))
                if max(difference.mean) < 1:
                    raise ValueError("新影像与父格简单放大结果近似，停止细分")
        crop = photo
        plan["captured_at"] = evidence.now()
    if not crop or list(crop.size) != plan["image_size"]:
        raise ValueError("本格原图不可用，请重新核对")
    out = BytesIO()
    crop.save(out, format="PNG")
    return out.getvalue()


def analyze(child, study, raster, model, fetch):
    profile = study["profile"]
    digest = None
    previous = child.get("facts")
    if previous and all(f["status"] != "failed" for f in previous[:3]):
        visual = previous[:3]
        digest = child["image_digest"]
    elif profile == "relief":
        visual = evidence.visual_facts(profile, skipped="仅分析高程数据")
    else:
        if not raster or sha256(raster).hexdigest() != study["raster_digest"]:
            raise ValueError("本格裁图无法核验")
        with Image.open(BytesIO(raster)) as image:
            crop = image.crop(child["pixel_window"])
        digest = sha256(crop.tobytes()).hexdigest()
        visual = evidence.observe(model, crop, child["id"], profile, retry=bool(previous))
        if previous:
            visual = evidence.validate_shore(profile, [new if old["status"] == "failed" else old
                                                       for new, old in zip(visual, previous)], previous)
    dem = previous[3:] if previous and all(f["status"] != "failed" for f in previous[3:]) else next(
        evidence.dem_facts([child], fetch))
    record = dict(child, image_digest=digest, captured_at=study["captured_at"],
                  observation_revision=child.get("observation_revision", 0)+1, observed_at=evidence.now())
    result = assess_cell(record, visual, dem, profile)
    result.update(retry=None, retry_actions=[])
    return result
