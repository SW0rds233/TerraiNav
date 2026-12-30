"""
TerraiNav Web API - 地形威胁评估与路径规划服务
提供核心API：
1. /api/get_heatmap - 返回热力图图片URL
2. /api/get_pathmap - 返回路径规划图URL
3. /api/get_threat_data - 返回威胁度矩阵和巡逻点信息
4. /api/auth/login - 用户登录
5. /api/auth/register - 用户注册
6. /api/history - 历史记录管理
"""

from flask import Flask, request, jsonify, send_from_directory, url_for
import os
import re
import logging
from copy import deepcopy
from threading import Lock
import uuid
import json
import base64
import io
import threading
import numpy as np
import matplotlib
matplotlib.use('Agg')
matplotlib.interactive(False)
from PIL import Image
from datetime import datetime, timezone
import time
import secrets
import math
import urllib.request
import ssl

# 外网 API 调用统一使用的 SSL 上下文 (Open-Meteo 子域名证书兼容)
_SSL_CTX = ssl.create_default_context()
_SSL_CTX.check_hostname = False
_SSL_CTX.verify_mode = ssl.CERT_NONE

# 导入业务模块
import terrain_evidence as evidence
from agent import TerrainAnalyzer
from assess import TerrainAssessor
from path import PathPlanner
from terrainav.planning.candidates import select_candidates
from inspection import (capture_region, grid_centers, grid_shape, pixel_box,
                        projected_bounds, snapshot)
from inspection_history import account, history as inspection_history, issue_session

# 导入数据库模块
from database import get_db, init_db, UserManager, HistoryManager
from models import EvidenceBranch
from terrainav.storage.assets import ReportFiles, references
from terrainav.storage.reports import archive_report, read_report

# ========================== 配置 ==========================
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)
app = Flask(__name__, static_folder=None)
app.register_blueprint(inspection_history)

app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", secrets.token_hex(32))

# 初始化数据库
try:
    init_db()
    logging.info("数据库初始化成功")
except Exception as e:
    logging.error(f"数据库初始化失败: {e}")

# CORS兜底: 确保每个响应(含Flask-CORS未覆盖的)都带CORS头
@app.after_request
def ensure_cors(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, X-API-Key, X-Session-Token, Authorization"
    return response

@app.route("/api/<path:path>", methods=["OPTIONS"])
def api_options(path):
    return "", 204

# 路径配置
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
OUTPUT_FOLDER = os.path.join(BASE_DIR, "static", "output")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(OUTPUT_FOLDER, exist_ok=True)
os.makedirs(os.path.join(BASE_DIR, "static"), exist_ok=True)

# 上传文件最大大小 50MB
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024

# ========================== 业务组件 ==========================
# 【优化】per-session 分析器存储，支持多用户并发使用不同 API Key
_analyzers = {}
_analyzers_lock = threading.Lock()
assessor = TerrainAssessor()
planner = PathPlanner()

# 后端任务管理
TASKS = {}
TASK_LOCK = threading.Lock()

def _cleanup_expired_tasks():
    while True:
        time.sleep(300)
        now = datetime.now(timezone.utc)
        with TASK_LOCK:
            expired = []
            for tid, task in TASKS.items():
                try:
                    created = datetime.fromisoformat(task["created_at"].replace("Z", "+00:00"))
                    if (now - created).total_seconds() > 3600 and task["status"] in ("completed", "failed"):
                        expired.append(tid)
                except (ValueError, KeyError):
                    expired.append(tid)
            for tid in expired:
                del TASKS[tid]

_cleanup_thread = threading.Thread(target=_cleanup_expired_tasks, daemon=True)
_cleanup_thread.start()


# ========================== 工具函数 ==========================
def logged_in_user():
    if not request.headers.get("Authorization"):
        return None
    with get_db() as db:
        return account(db)


def session_analyzer(owner):
    with _analyzers_lock:
        analyzer = _analyzers.get(request.headers.get("X-Session-Token"))
    bound_owner = getattr(analyzer, "account_id", None)
    return analyzer if bound_owner is None or bound_owner == owner else None


def owns_map_task(task):
    payload = task["payload"]
    owner = payload.get("owner")
    if owner is not None:
        return logged_in_user() == owner
    return payload["analyzer"] is not None and session_analyzer(None) is payload["analyzer"]


def _get_analyzer():
    return session_analyzer(logged_in_user())


def parse_divide(divide_str):
    """Legacy input is rows * columns, in the same order as the map controls."""
    parts = str(divide_str).replace("×", "*").split("*")
    if len(parts) != 2:
        raise ValueError("分块格式应为 行*列，如 3*5")
    return grid_shape(*parts)


def request_grid(data):
    if "rows" in data or "cols" in data:
        shape = grid_shape(data.get("rows"), data.get("cols"))
        if data.get("divide") and parse_divide(data["divide"]) != shape:
            raise ValueError("行列数与分块字符串不一致")
        return shape
    return parse_divide(data.get("divide", ""))


def parse_start_point(start_point_str, rows, cols, default=(0, 0)):
    """统一的起始区块解析，格式: row,col (0-based, 如 0,0 = 左上角)"""
    if not start_point_str:
        return default

    try:
        parts = [p.strip() for p in start_point_str.split(",") if p.strip()]
        if len(parts) != 2:
            raise ValueError("起始区块格式错误，应为 'row,col'，如 '0,0'")
        start_row = int(parts[0])
        start_col = int(parts[1])
        if start_row < 0 or start_col < 0 or start_row >= rows or start_col >= cols:
            raise ValueError(
                f"起始区块超出范围，应在 0~{rows-1}, 0~{cols-1} 之间"
            )
        return (start_row, start_col)
    except Exception as e:
        raise ValueError(f"起始区块解析失败: {e}")


def build_threat_df_lookup(df):
    """【优化】构建 (矩阵Y, 矩阵X) → 行数据 的快速查找字典"""
    lookup = {}
    for _, row in df.iterrows():
        key = (row.get("矩阵Y"), row.get("矩阵X"))
        if key not in lookup:
            lookup[key] = row
    return lookup


def json_safe_point(point):
    """Convert a coordinate tuple to JSON-safe [int, int] list."""
    if point is None:
        return None
    return [int(point[0]), int(point[1])]


def save_upload_file(file):
    """保存上传的图片文件"""
    if file is None:
        raise ValueError("未上传文件")

    # 生成唯一文件名
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in [".jpg", ".jpeg", ".png", ".bmp"]:
        raise ValueError(f"不支持的图片格式: {ext}")

    filename = f"{uuid.uuid4().hex}{ext}"
    filepath = os.path.join(UPLOAD_FOLDER, filename)
    file.save(filepath)
    return filepath


def save_output_image(fig, prefix="img"):
    """保存matplotlib生成的图片，返回URL路径"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    unique_id = uuid.uuid4().hex[:8]
    filename = f"{prefix}_{timestamp}_{unique_id}.png"
    filepath = os.path.join(OUTPUT_FOLDER, filename)

    # The extent was fixed by the caller. Tight bounding boxes change pixel registration.
    import matplotlib.pyplot as plt
    try:
        fig.savefig(filepath, dpi=fig.dpi, transparent=True, pad_inches=0)
    finally:
        plt.close(fig)

    # 返回相对URL路径
    return f"/static/output/{filename}"


def get_image_size(filepath):
    """获取图片尺寸 (width, height)"""
    with Image.open(filepath) as img:
        return img.size  # (width, height)


def create_task_record(task_type, payload):
    task_id = uuid.uuid4().hex
    now = datetime.now(timezone.utc)
    record = {
        "task_id": task_id,
        "task_type": task_type,
        "status": "pending",
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
        "progress": "pending",
        "progress_percent": 0,
        "result": None,
        "error": None,
        "payload": payload,
    }
    with TASK_LOCK:
        TASKS[task_id] = record
    return task_id, record


def update_task_record(task_id, **fields):
    with TASK_LOCK:
        task = TASKS.get(task_id)
        if not task:
            return
        task.update(fields)
        task["updated_at"] = datetime.now(timezone.utc).isoformat()
    return task


def get_task_record(task_id):
    with TASK_LOCK:
        return TASKS.get(task_id)


def _inject_real_elevation(terrain_data, bounds, rows, cols, cells=None):
    points = [cell["center"] for cell in cells] if cells else grid_centers(bounds, rows, cols)
    elevs = _fetch_elevations(points)
    if elevs is None or len(elevs) != len(points):
        return
    heights = {}
    for i, value in enumerate(elevs):
        if isinstance(value, (int, float)) and math.isfinite(value):
            heights[i+1] = value
            if cells:
                cells[i]["elevation_m"] = value
    for item in terrain_data:
        if item["ID"] in heights:
            item["高程"] = f'{heights[item["ID"]]:.0f}m'


def _run_terrain_analysis(analyzer_local, assessor_local, planner_local, image_path, rows, cols,
                          progress_callback=None, bounds=None, cells=None):
    options = {}
    skipped = {cell["id"] for cell in cells or [] if cell["missing"]}
    if bounds:
        left, top, right, bottom = projected_bounds(bounds, 0)
        with Image.open(image_path) as source:
            # Correct the two ground resolutions independently after pixel rounding.
            resolution = _compute_scale((bounds["north"]+bounds["south"])/2, 0)
            options.update(scale=resolution*(right-left)/source.width,
                           scale_y=resolution*(bottom-top)/source.height,
                           skip_ids=skipped)
    records = analyzer_local.analyze_terrain(
        image_path=image_path, rows=rows, cols=cols, max_workers=analyzer_local.max_workers,
        progress_callback=progress_callback, **options)
    terrain_data = []
    for item in records:
        bid = item.get("ID")
        if not isinstance(bid, int) or not 1 <= bid <= rows*cols or bid in skipped:
            continue
        # A malformed result only invalidates its own observation.
        if not all(isinstance(item.get(k), str) for k in ("类型", "坡度", "威胁等级")):
            continue
        terrain_data.append({**item, "备注": str(item.get("备注") or "")})
    if bounds and terrain_data:
        _inject_real_elevation(terrain_data, bounds, rows, cols, cells)
    valid = []
    for item in terrain_data:
        try:
            height = float(str(item.get("高程", "")).removesuffix("m"))
            slope = float(str(item.get("坡度", "")).removesuffix("°"))
        except ValueError:
            continue
        if math.isfinite(height) and 0 <= slope <= 90:
            valid.append({**item, "高程": f"{height}m"})
    df, unique_x, unique_y = assessor_local.assess_terrain(valid, grid_shape=(rows, cols))
    threat_matrix = assessor_local.build_threat_matrix(df, unique_x, unique_y)
    keypoints = planner_local.detect_keypoints(threat_matrix)
    return valid, df, unique_x, unique_y, threat_matrix, keypoints


def _route(planner_local, matrix, start, keypoints):
    if not np.isfinite(matrix[start]) or not keypoints:
        return None, 0
    points = [start] + [p for p in keypoints if p != start]
    if len(points) == 1:
        return [start], 0
    best_path, length = planner_local.ACO_TSP(points, ant_num=50, max_iter=200).run()
    return [points[idx] for idx in best_path], float(length)


def build_threat_result(task_id, filename, img_width, img_height, rows, cols, start_point, bounds=None):
    """重用现有威胁数据处理逻辑，返回结果字典。"""
    task = get_task_record(task_id)
    if not task:
        raise ValueError("任务不存在")

    payload = task["payload"]
    analyzer_local = payload["analyzer"]
    assessor_local = payload["assessor"]
    planner_local = payload["planner"]

    update_task_record(task_id, progress="AI地形分析中", progress_percent=5)
    logging.info("开始AI地形分析...")

    AI_PHASE_WEIGHT = 60

    def inline_progress_callback(completed, total, message):
        percent = int(round(completed / total * AI_PHASE_WEIGHT)) if total else 50
        update_task_record(
            task_id,
            status="running",
            progress=message,
            progress_percent=min(percent, AI_PHASE_WEIGHT),
        )

    if payload.get("profile"):
        cells = evidence.analyze_snapshot(payload, _fetch_elevations, inline_progress_callback)
        return map_result(task_id, payload, cells, revision=1)

    # Keep the legacy uploaded-image protocol separate from registered map evidence.
    _, df, _, _, threat_matrix, keypoints = _run_terrain_analysis(
        analyzer_local, assessor_local, planner_local, filename, rows, cols,
        progress_callback=inline_progress_callback, bounds=bounds,
    )
    return render_analysis(task_id, payload, [], threat_matrix, keypoints, build_threat_df_lookup(df))


def map_result(task_id, payload, cells, revision, previous=None):
    matrix = np.array([c["score"] for c in cells], dtype=float).reshape(payload["rows"], payload["cols"])
    if previous and np.array_equal(matrix, np.asarray(previous["threat_matrix"], dtype=float), equal_nan=True):
        # Keep the original route and exports when only ancillary evidence changed.
        result = dict(previous, cells=cells, upload_url="/uploads/" + os.path.basename(payload["image_path"]))
    else:
        reasons = select_candidates(matrix, minimum=evidence.THRESHOLD)
        result = render_analysis(task_id, payload, cells, matrix, list(reasons), {})
        for point in result["patrol_points"]:
            reason = reasons[point["row"], point["col"]]
            point["selection_reason"] = reason
            label = "≥70 分补入" if reason == "high_score" else "高值聚类代表"
            point["threat_reason"] = label + " · " + point["threat_reason"]
    result.update(revision=revision, evidence=evidence.metadata(payload, cells))
    return result


def render_analysis(task_id, payload, cells, threat_matrix, keypoints, df_lookup):
    rows, cols = payload["rows"], payload["cols"]
    img_width, img_height = payload["img_width"], payload["img_height"]
    filename, bounds = payload["image_path"], payload.get("bounds")
    planner_local, start_point = payload["planner"], payload["start_point"]

    def progress(message, percent):
        if get_task_record(task_id)["status"] == "running":
            update_task_record(task_id, progress=message, progress_percent=percent)

    patrol_points = []
    for idx, (row, col) in enumerate(keypoints):
        block_row = row
        block_col = col
        threat_score = float(threat_matrix[row, col])
        left, top, right, bottom = pixel_box(img_width, img_height, rows, cols, row, col)
        pixel_x, pixel_y = int((left+right)//2), int((top+bottom)//2)
        pixel_coords = [pixel_x, pixel_y]
        block_position = f"区块({int(block_row)}, {int(block_col)})"

        # 【优化】O(1) 字典查找替代 O(n) 遍历
        threat_reason = ""
        matched = df_lookup.get((row, col))
        if cells:
            cell = cells[row*cols+col]
            threat_reason = "，".join(f'{f["label"]} {f["points"]} 分' for f in cell["facts"] if "points" in f)
        elif matched is not None:
            threat_reason = f"{matched.get('类型', '未知')}, {matched.get('坡度', '未知')}, {matched.get('威胁等级', '未知')}, {matched.get('备注', '')}"

        patrol_points.append(
            {
                "rank": idx + 1,
                "row": int(row), "col": int(col), "cell_id": int(row*cols+col+1),
                "block": f"({block_row}, {block_col})",
                "threat_score": threat_score,
                "pixel_coords": pixel_coords,
                "block_position": block_position,
                "threat_reason": threat_reason,
            }
        )

    patrol_points.sort(key=lambda x: x["threat_score"], reverse=True)
    for idx, pt in enumerate(patrol_points):
        pt["rank"] = idx + 1

    logging.info(f"巡逻点信息构建完成: {len(patrol_points)} 个点")
    progress("关键点检测完成，开始生成热力图", 75)

    output_size = (img_width, img_height)
    fig_heatmap = planner_local.get_pure_heatmap(threat_matrix, output_size)
    heatmap_url = save_output_image(fig_heatmap, "heatmap" if cells else "legacy_heatmap")
    logging.info(f"热力图生成完成: {heatmap_url}")
    progress("热力图生成完成", 90)

    path_coords, best_path_length = _route(planner_local, threat_matrix, start_point, keypoints)
    pathmap_url = ""
    if path_coords:
        logging.info(f"路径规划完成: {len(path_coords)} 个点, 长度: {best_path_length:.2f}")
        progress("路径规划完成，正在生成路径图", 94)
        fig_path = planner_local.get_pure_pathmap(threat_matrix, path_coords, output_size)
        pathmap_url = save_output_image(fig_path, "pathmap" if cells else "legacy_pathmap")
        logging.info(f"路径图生成完成: {pathmap_url}")
        progress("路径图生成完成", 96)

    return {
        "success": True,
        "bounds": bounds, "rows": rows, "cols": cols, "cells": cells,
        "start_point": json_safe_point(start_point), "snapshot_id": task_id,
        "threat_matrix": [[float(v) if np.isfinite(v) else None for v in row]
                          for row in threat_matrix],
        "patrol_points": patrol_points,
        "matrix_shape": [int(threat_matrix.shape[0]), int(threat_matrix.shape[1])],
        "image_size": [int(img_width), int(img_height)],
        "path_coords": [json_safe_point(pt) for pt in path_coords] if path_coords else None,
        "path_description": " -> ".join(
            f"[{int(p[0])},{int(p[1])}]" for p in path_coords
        ) if path_coords else "",
        "best_path_length": float(best_path_length),
        "heatmap_url": heatmap_url,
        "pathmap_url": pathmap_url,
        "upload_url": "/uploads/" + os.path.basename(filename),
    }


def process_threat_task(task_id):
    task = get_task_record(task_id)
    if not task:
        return

    payload = task["payload"]
    image_path = payload["image_path"]
    img_width = payload["img_width"]
    img_height = payload["img_height"]
    rows = payload["rows"]
    cols = payload["cols"]
    start_point = payload["start_point"]
    bounds = payload.get("bounds")

    update_task_record(task_id, status="running", progress="任务执行中", progress_percent=1)
    try:
        result = build_threat_result(
            task_id, image_path, img_width, img_height, rows, cols, start_point,
            bounds=bounds,
        )
        update_task_record(task_id, status="completed", progress="完成", progress_percent=100, result=result)
    except Exception as e:
        logging.error(f"后台任务失败: {e}")
        import traceback
        traceback.print_exc()
        update_task_record(task_id, status="failed", progress="失败", error=str(e))


# ========================== API 1: 热力图 ==========================
@app.route("/api/init", methods=["POST"])
def init_api():
    """初始化AI分析器 - 支持多模型/多API/自定义并发 + 真实连通性测试"""
    try:
        data = request.get_json()
        api_key = data.get("api_key", "").strip()
        model = data.get("model", "").strip() or "qwen3.6-plus"
        base_url = data.get("base_url", "").strip() or None
        max_workers = int(data.get("max_workers", 4))
        if not 1 <= max_workers <= 16:
            return jsonify(success=False, error="并发数须为 1 至 16"), 400

        if not api_key:
            return jsonify({"success": False, "error": "API Key不能为空"}), 400

        new_analyzer = TerrainAnalyzer.create_analyzer(
            api_key=api_key,
            model=model,
            max_workers=max_workers,
            base_url=base_url,
        )

        new_analyzer.account_id = logged_in_user()
        if request.headers.get("Authorization") and not new_analyzer.account_id:
            return jsonify(success=False, error="请重新登录后连接模型"), 401

        # ====== 真实连通性测试 ======
        logging.info(f"[连接测试] 测试 {model} @ {new_analyzer.base_url} ...")
        try:
            # 直接复用 analyzer 的 client 以使用真实 key
            t0 = time.time()
            resp = new_analyzer._client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": "ping"}],
                max_tokens=1,
                stream=False,
            )
            elapsed = time.time() - t0
            reply = resp.choices[0].message.content.strip() if resp.choices else ""
            logging.info(f"[连接测试] 成功 ({elapsed:.1f}s) → {reply[:30]}")
        except Exception as e:
            err_msg = str(e)
            logging.warning("[连接测试] 失败: %s", type(e).__name__)
            if "401" in err_msg or "Unauthorized" in err_msg or "Invalid" in err_msg:
                return jsonify({"success": False, "error": "API Key 无效 (401 未授权)"}), 401
            elif "429" in err_msg or "quota" in err_msg.lower() or "rate" in err_msg.lower():
                return jsonify({"success": False, "error": "API 配额不足或频率限制 (429)"}), 429
            elif "timed out" in err_msg.lower() or "connect" in err_msg.lower():
                return jsonify({"success": False, "error": f"无法连接到 API 端点: {new_analyzer.base_url}"}), 503
            else:
                return jsonify(success=False, error="模型连接失败，请核对服务地址和模型名称"), 502
        # ====== 测试通过 ======

        session_token = secrets.token_hex(16)
        with _analyzers_lock:
            _analyzers[session_token] = new_analyzer

        return jsonify({
            "success": True,
            "message": "文本连接成功。图像能力将在实际判读时验证。",
            "session_token": session_token,
            "text_connected": True, "image_verified": False,
        })

    except Exception as e:
        logging.error("API 初始化失败: %s", type(e).__name__)
        return jsonify(success=False, error="无法初始化模型连接"), 500


@app.route("/api/get_heatmap", methods=["POST"])
def get_heatmap():
    """
    API 1: 获取热力图
    输入: divide (分块字符串如 "4*6"), map_picture (地图图片文件)
    输出: heatmap_url (热力图图片URL)
    """
    try:
        divide = request.form.get("divide", "").strip()
        map_file = request.files.get("map_picture")

        if not divide:
            return jsonify({"success": False, "error": "分块参数不能为空"}), 400
        if not map_file:
            return jsonify({"success": False, "error": "地图图片不能为空"}), 400

        analyzer_local = _get_analyzer()
        if analyzer_local is None:
            return jsonify(
                {"success": False, "error": "请先调用 /api/init 初始化API"}
            ), 400

        rows, cols = parse_divide(divide)

        image_path = save_upload_file(map_file)
        img_width, img_height = get_image_size(image_path)

        logging.info(f"收到图片: {map_file.filename}, 尺寸: {img_width}x{img_height}")
        logging.info(f"分块: {rows} x {cols}")

        # 【优化】使用共享管道函数
        logging.info("开始AI地形分析...")
        _, _, _, _, threat_matrix, keypoints = _run_terrain_analysis(
            analyzer_local, assessor, planner, image_path, rows, cols
        )

        logging.info(f"威胁矩阵构建完成: {threat_matrix.shape}")

        path_coords = None
        best_path_length = 0

        if keypoints:
            start_point_str = (
                request.form.get("start_point")
                or (request.get_json(silent=True) or {}).get("start_point")
                or "0,0"
            )
            start_point = parse_start_point(start_point_str, rows, cols)
            path_coords, best_path_length = _route(planner, threat_matrix, start_point, keypoints)
            logging.info(f"路径规划: {len(path_coords or [])} 点, 长度: {best_path_length:.2f}")

        output_size = (img_width, img_height)
        fig = planner.get_pure_heatmap(threat_matrix, output_size)
        heatmap_url = save_output_image(fig, "legacy_heatmap")
        logging.info(f"纯热力图生成完成: {heatmap_url}")

        pathmap_url = ""
        if path_coords:
            fig_path = planner.get_pure_pathmap(threat_matrix, path_coords, output_size)
            pathmap_url = save_output_image(fig_path, "legacy_pathmap")
            logging.info(f"路径图生成完成: {pathmap_url}")

        return jsonify(
            {
                "success": True,
                "heatmap_url": heatmap_url,
                "pathmap_url": pathmap_url,
                "matrix_shape": [int(threat_matrix.shape[0]), int(threat_matrix.shape[1])],
                "original_size": [int(img_width), int(img_height)],
                "path_coords": [json_safe_point(pt) for pt in path_coords]
                if path_coords
                else None,
                "best_path_length": float(best_path_length),
            }
        )

    except Exception as e:
        logging.error(f"生成热力图失败: {e}")
        import traceback

        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500


# ========================== API 2: 路径规划图 ==========================
@app.route("/api/get_pathmap", methods=["POST"])
def get_pathmap():
    """
    API 2: 获取路径规划图
    输入: threat_matrix (威胁度矩阵，JSON格式二维数组)
    输出: pathmap_url (路径规划图URL)
    """
    try:
        # 1. 获取威胁矩阵
        data = request.get_json()
        threat_matrix_list = data.get("threat_matrix", [])

        if not threat_matrix_list:
            return jsonify({"success": False, "error": "威胁矩阵不能为空"}), 400

        # 转换为numpy数组
        threat_matrix = np.array(threat_matrix_list, dtype=np.float32)

        logging.info(f"收到威胁矩阵: {threat_matrix.shape}")

        # 2. 检测关键点
        keypoints = planner.detect_keypoints(threat_matrix)
        logging.info(f"检测到 {len(keypoints)} 个关键点")

        # 3. 路径规划
        path_coords, best_len = _route(planner, threat_matrix, (0, 0), keypoints)

        # 4. 生成路径规划图（不扩展到原图尺寸，只需要与矩阵尺寸匹配）
        fig = planner.get_heatmap_figure(threat_matrix, path_coords)

        # 5. 保存并返回URL
        pathmap_url = save_output_image(fig, "legacy_pathmap")

        logging.info(f"路径规划图生成完成: {pathmap_url}")

        return jsonify(
            {
                "success": True,
                "pathmap_url": pathmap_url,
                "keypoints_count": len(keypoints),
                "best_path_length": float(best_len),
                "path_coords": [json_safe_point(pt) for pt in path_coords]
                if path_coords
                else None,
            }
        )

    except Exception as e:
        logging.error(f"生成路径规划图失败: {e}")
        import traceback

        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500


# ========================== API 3: 威胁数据 ==========================
@app.route("/api/get_threat_data", methods=["POST"])
def get_threat_data():
    """
    API 3: 启动威胁分析后台任务
    输入: divide, map_picture, start_point
    返回: task_id
    """
    try:
        divide = request.form.get("divide", "").strip()
        map_file = request.files.get("map_picture")
        start_point_str = request.form.get("start_point", "0,0").strip()

        analyzer_local = _get_analyzer()

        if not divide:
            return jsonify({"success": False, "error": "分块参数不能为空"}), 400
        if not map_file:
            return jsonify({"success": False, "error": "地图图片不能为空"}), 400
        if analyzer_local is None:
            return jsonify({"success": False, "error": "请先调用 /api/init 初始化API"}), 400

        rows, cols = parse_divide(divide)

        start_point = parse_start_point(start_point_str, rows, cols)

        image_path = save_upload_file(map_file)
        img_width, img_height = get_image_size(image_path)

        logging.info(f"收到图片: {map_file.filename}, 尺寸: {img_width}x{img_height}")
        logging.info(f"分块: {rows} x {cols}")
        logging.info(f"起始区块: {start_point}")

        payload = {
            "analyzer": analyzer_local,
            "assessor": assessor,
            "planner": planner,
            "image_path": image_path,
            "img_width": img_width,
            "img_height": img_height,
            "rows": rows,
            "cols": cols,
            "start_point": start_point,
        }
        payload["owner"] = logged_in_user()
        task_id, _ = create_task_record("get_threat_data", payload)
        worker = threading.Thread(target=process_threat_task, args=(task_id,), daemon=True)
        worker.start()

        return jsonify({"success": True, "task_id": task_id, "status": "pending"})

    except Exception as e:
        logging.error(f"获取威胁数据失败: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/task_status/<task_id>", methods=["GET"])
def task_status(task_id):
    task = get_task_record(task_id)
    if not task or not owns_map_task(task):
        return jsonify({"success": False, "error": "任务不存在或会话已过期"}), 404

    response = {
        "success": True,
        "task_id": task_id,
        "status": task["status"],
        "progress": task["progress"],
        "progress_percent": task.get("progress_percent", 0),
        "error": task["error"],
        "result": task["result"] if task["status"] == "completed" else None,
    }
    return jsonify(response)


# ========================== 健康检查 ==========================
@app.route("/api/health", methods=["GET"])
def health_check():
    """Railway 健康检查端点"""
    return jsonify({"status": "ok", "service": "TerraiNav API"})

def _terrain_image(path):
    """Resolve a server-owned file through its live job or its archived manifest."""
    files = ReportFiles(UPLOAD_FOLDER, OUTPUT_FOLDER)
    with TASK_LOCK:
        tasks = [task for task in TASKS.values() if task["payload"].get("profile")
                 and references(task["result"], path)]
    try:
        if any(owns_map_task(task) for task in tasks):
            content = files.local_file(path).read_bytes()
        else:
            with get_db() as db:
                content = files.archived(db, account(db), path)
    except OSError:
        return jsonify(success=False, error="没有可读取的判读文件"), 404
    return app.response_class(content, mimetype="image/png", headers={"Cache-Control": "private, no-store"})


@app.get("/uploads/<filename>")
def serve_upload(filename):
    if re.fullmatch(r"[a-f0-9]{32}\.(jpg|jpeg|png|bmp)", filename):
        return send_from_directory(UPLOAD_FOLDER, filename)
    return _terrain_image("/uploads/" + filename)


@app.get("/static/output/<filename>")
def serve_output(filename):
    if re.fullmatch(r"(?:overlay|legacy_heatmap|legacy_pathmap)_[0-9a-f_]+\.png", filename):
        return send_from_directory(OUTPUT_FOLDER, filename)
    return _terrain_image("/static/output/" + filename)

@app.route("/")
def index():
    """API说明页"""
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <title>TerraiNav API</title>
        <style>
            body { font-family: Microsoft YaHei, Arial; max-width: 800px; margin: 50px auto; padding: 20px; }
            h1 { color: #2980b9; }
            .api-card { background: #f5f5f5; padding: 15px; margin: 10px 0; border-radius: 5px; }
            code { background: #e0e0e0; padding: 2px 5px; border-radius: 3px; }
            pre { background: #282c34; color: #abb2bf; padding: 15px; border-radius: 5px; overflow-x: auto; }
        </style>
    </head>
    <body>
        <h1>🗺️ TerraiNav API</h1>
        <p>地形威胁评估与路径规划服务</p>
        
        <div class="api-card">
            <h2>1. 初始化API</h2>
            <code>POST /api/init</code>
            <p>需要先调用此接口初始化AI分析器</p>
            <pre>{
    "api_key": "your-api-key"
}</pre>
        </div>
        
        <div class="api-card">
            <h2>2. 获取热力图</h2>
            <code>POST /api/get_heatmap</code>
            <p>输入分块字符串和地图图片，返回热力图URL</p>
            <pre>form-data:
    divide: "4*6"
    map_picture: [图片文件]</pre>
        </div>
        
        <div class="api-card">
            <h2>3. 获取路径规划图</h2>
            <code>POST /api/get_pathmap</code>
            <p>输入威胁度矩阵，返回路径规划图URL</p>
            <pre>{
    "threat_matrix": [[...], [...], ...]
}</pre>
        </div>
        
        <div class="api-card">
            <h2>3.5 地图区域分析 (新增)</h2>
            <code>POST /api/analyze_map_region</code>
            <p>输入经纬度边界，后端自动下载拼接卫星瓦片并分析</p>
            <pre>JSON:
{
    "north": 30.29, "south": 30.27,
    "east": 120.14, "west": 120.12,
    "zoom": 16,
    "divide": "4*4",
    "start_point": "1,1",
    "tile_source": "esri"
}
返回: {"task_id": "xxx", "status": "pending"}
</pre>
        </div>

        <div class="api-card">
            <h2>4. 获取威胁数据</h2>
            <code>POST /api/get_threat_data</code>
            <p>输入分块字符串和地图图片，返回威胁矩阵和巡逻点信息</p>
            <pre>form-data:
    divide: "4*6"
    map_picture: [图片文件]

返回:
{
    "threat_matrix": [[...], [...], ...],
    "patrol_points": [
        {"rank": 1, "block": "(0,1)", "threat_score": 87.5, "pixel_coords": [200, 100], "block_position": "区块(0,1)", "threat_reason": "制高点,35°,3级,..."},
        ...
    ]
}</pre>
        </div>
    </body>
    </html>
    """


# ========================== 用户认证API ==========================
@app.route("/api/auth/login", methods=["POST"])
def login():
    """用户登录"""
    try:
        data = request.get_json()
        username = data.get("username", "").strip()
        password = data.get("password", "")

        if not username or not password:
            return jsonify({"success": False, "error": "用户名和密码不能为空"}), 400

        # 验证用户
        user = UserManager.authenticate_user(username, password)

        if user:
            token = issue_session(user.id)
            
            return jsonify({
                "success": True,
                "message": "登录成功",
                "token": token,
                "user": {
                    "id": user.id,
                    "username": user.username,
                    "email": user.email,
                    "usertype": user.usertype
                }
            })
        else:
            return jsonify({"success": False, "error": "用户名或密码错误"}), 401

    except Exception as e:
        logging.error(f"登录失败: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/auth/register", methods=["POST"])
def register():
    """用户注册"""
    try:
        data = request.get_json()
        username = data.get("username", "").strip()
        email = data.get("email", "").strip()
        password = data.get("password", "")

        # 验证输入
        if not username or not email or not password:
            return jsonify({"success": False, "error": "用户名、邮箱和密码不能为空"}), 400

        if len(username) < 3:
            return jsonify({"success": False, "error": "用户名至少3个字符"}), 400

        if len(password) < 6:
            return jsonify({"success": False, "error": "密码至少6个字符"}), 400

        # 创建用户
        user = UserManager.create_user(username, email, password)

        if user:
            return jsonify({
                "success": True,
                "message": "注册成功",
                "user": {
                    "id": user.id,
                    "username": user.username,
                    "email": user.email,
                    "usertype": user.usertype
                }
            })
        else:
            return jsonify({"success": False, "error": "用户名或邮箱已存在"}), 409

    except Exception as e:
        logging.error(f"注册失败: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


# ========================== 历史记录API ==========================
@app.post("/api/analyze_map_region/<task_id>/archive")
def archive_terrain(task_id):
    owner = logged_in_user()
    task = get_task_record(task_id)
    if not owner or not task or not task["payload"].get("profile") or task["payload"].get("owner") != owner:
        return jsonify(success=False, error="请登录创建此任务的账户"), 403
    body = request.get_json(silent=True)
    if (not isinstance(body, dict) or not isinstance(body.get("name"), str)
            or not 1 <= len(body["name"].strip()) <= 200 or type(body.get("revision")) is not int):
        return jsonify(success=False, error="需要任务名称和结果版本"), 400

    # Only archive the server-produced snapshot. A browser cannot substitute
    # its own scores, account, image paths, or evidence.
    try:
        with task["payload"]["revision_lock"], get_db() as db, db.begin():
            history_id = archive_report(db, owner, task_id, body["revision"], body["name"].strip(),
                                        task["result"], ReportFiles(UPLOAD_FOLDER, OUTPUT_FOLDER))
        return jsonify(success=True, history_id=history_id)
    except ValueError:
        return jsonify(success=False, error="待保存的分析版本已改变"), 409
    except OSError:
        return jsonify(success=False, error="报告文件不可用，未写入历史"), 503


@app.get("/api/history/<int:history_id>/terrain")
def read_terrain_report(history_id):
    try:
        with get_db() as db:
            result, name = read_report(db, account(db), history_id)
        return jsonify(success=True, result=result, name=name)
    except LookupError:
        return jsonify(success=False, error="没有可读取的判读记录"), 404


@app.before_request
def authorize_history():
    if request.method == "OPTIONS" or request.endpoint not in (
            "get_histories", "get_recent_histories", "get_history_detail", "delete_history", "create_history", "get_user_stats"):
        return None
    owner = logged_in_user()
    if not owner:
        return jsonify(success=False, error="请重新登录以查看历史"), 401
    if request.endpoint in ("get_history_detail", "delete_history"):
        history = HistoryManager.get_history_by_id(request.view_args["history_id"])
        if not history or history.user_id != owner:
            return jsonify(success=False, error="历史记录不存在"), 404
    else:
        params = request.get_json(silent=True) if request.method == "POST" else request.args
        if not hasattr(params, "get") or str(params.get("user_id")) != str(owner):
            return jsonify(success=False, error="请使用当前账户的历史记录"), 403



@app.route("/api/history", methods=["GET"])
def get_histories():
    """获取用户历史记录"""
    try:
        user_id = request.args.get("user_id", type=int)
        limit = request.args.get("limit", 20, type=int)

        if not user_id:
            return jsonify({"success": False, "error": "用户ID不能为空"}), 400

        # 获取历史记录
        histories = HistoryManager.get_user_histories(user_id, limit)

        return jsonify({
            "success": True,
            "histories": [h.to_dict() for h in histories],
            "count": len(histories)
        })

    except Exception as e:
        logging.error(f"获取历史记录失败: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/history/recent", methods=["GET"])
def get_recent_histories():
    """获取最近的历史记录（用于首页展示）"""
    try:
        user_id = request.args.get("user_id", type=int)
        limit = request.args.get("limit", 5, type=int)

        if not user_id:
            return jsonify({"success": False, "error": "用户ID不能为空"}), 400

        # 获取最近的历史记录
        histories = HistoryManager.get_recent_histories(user_id, limit)

        return jsonify({
            "success": True,
            "histories": histories,
            "count": len(histories)
        })

    except Exception as e:
        logging.error(f"获取最近历史记录失败: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/history/<int:history_id>", methods=["GET"])
def get_history_detail(history_id):
    """获取历史记录详情"""
    try:
        history = HistoryManager.get_history_by_id(history_id)

        if history:
            return jsonify({
                "success": True,
                "history": history.to_dict()
            })
        else:
            return jsonify({"success": False, "error": "历史记录不存在"}), 404

    except Exception as e:
        logging.error(f"获取历史记录详情失败: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/history", methods=["POST"])
def create_history():
    """创建历史记录"""
    try:
        data = request.get_json()
        user_id = data.get("user_id")
        task_name = data.get("task_name", "").strip()
        description = data.get("description", "")
        input_image_url = data.get("input_image_url", "")
        heatmap_url = data.get("heatmap_url", "")
        route_url = data.get("route_url", "")
        report_url = data.get("report_url", "")
        task_status = data.get("task_status", "completed")
        task_time = data.get("task_time")

        # 验证输入
        if not user_id or not task_name:
            return jsonify({"success": False, "error": "用户ID和任务名称不能为空"}), 400

        # 解析任务时间
        from datetime import datetime
        task_time_obj = None
        if task_time:
            try:
                task_time_obj = datetime.fromisoformat(task_time.replace('Z', '+00:00'))
            except:
                task_time_obj = None

        # 创建历史记录
        history = HistoryManager.create_history(
            user_id=user_id,
            task_name=task_name,
            description=description,
            input_image_url=input_image_url,
            heatmap_url=heatmap_url,
            route_url=route_url,
            report_url=report_url,
            task_status=task_status,
            task_time=task_time_obj
        )

        if history:
            return jsonify({
                "success": True,
                "message": "历史记录创建成功",
                "history": history.to_dict()
            })
        else:
            return jsonify({"success": False, "error": "创建历史记录失败"}), 500

    except Exception as e:
        logging.error(f"创建历史记录失败: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/history/<int:history_id>", methods=["DELETE"])
def delete_history(history_id):
    """删除历史记录"""
    try:
        with get_db() as db:
            if db.query(EvidenceBranch.id).filter_by(history_id=history_id).first():
                return jsonify(success=False, error="已有证据副本引用此报告，不能删除原始记录"), 409
        success = HistoryManager.delete_history(history_id)

        if success:
            return jsonify({
                "success": True,
                "message": "历史记录删除成功"
            })
        else:
            return jsonify({"success": False, "error": "历史记录不存在"}), 404

    except Exception as e:
        logging.error(f"删除历史记录失败: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


# ========================== 用户统计 API ==========================
@app.route("/api/user/stats", methods=["GET"])
def get_user_stats():
    """获取用户存储统计信息"""
    try:
        user_id = request.args.get("user_id", type=int)
        if not user_id:
            return jsonify({"success": False, "error": "用户ID不能为空"}), 400

        from database import get_db
        from models import History
        db = get_db()

        try:
            # 历史记录数量
            history_count = db.query(History).filter(
                History.user_id == user_id
            ).count()

            # 最近任务时间
            latest = db.query(History).filter(
                History.user_id == user_id
            ).order_by(History.created_at.desc()).first()

            latest_time = latest.created_at.strftime("%Y-%m-%d") if latest and latest.created_at else "暂无"

            # 估算存储占用 (历史记录数 × 平均每条 base64 图片约 500KB)
            estimated_mb = round(history_count * 0.5, 2)

            return jsonify({
                "success": True,
                "stats": {
                    "history_count": history_count,
                    "latest_time": latest_time,
                    "estimated_mb": estimated_mb,
                    "estimated_kb": int(estimated_mb * 1024)
                }
            })
        finally:
            db.close()

    except Exception as e:
        logging.error(f"获取用户统计失败: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


# ========================== 地图瓦片拼接与分析 ==========================

TILE_SIZE = 256
GROUND_RESOLUTION_CONST = 156543.03392


def _lat_lon_to_tile(lat, lon, zoom):
    n = 2 ** zoom
    x = (lon + 180.0) / 360.0 * n
    y = (1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n
    return int(x), int(y)


def _tile_to_lat_lon(x, y, zoom):
    n = 2 ** zoom
    lon = (x + 0.5) / n * 360.0 - 180.0
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + 0.5) / n))))
    return lat, lon


def _pixel_to_lat_lon(px, py, x_start, y_start, zoom):
    n = 2 ** zoom
    total_px = n * TILE_SIZE
    lon = (x_start * TILE_SIZE + px) / total_px * 360.0 - 180.0
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y_start * TILE_SIZE + py) / total_px))))
    return lat, lon


def _compute_scale(lat, zoom):
    return GROUND_RESOLUTION_CONST * math.cos(math.radians(lat)) / (2 ** zoom)


def _fetch_elevations(points):
    """Open-Meteo 免费高程 API, 分批请求 (每批最多100点)"""
    results = []
    for i in range(0, len(points), 100):
        batch = points[i:i + 100]
        lats = ",".join(f"{p[0]:.6f}" for p in batch)
        lons = ",".join(f"{p[1]:.6f}" for p in batch)
        url = f"https://api.open-meteo.com/v1/elevation?latitude={lats}&longitude={lons}"
        req = urllib.request.Request(url, headers={"User-Agent": "TerraiNav/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=30, context=_SSL_CTX) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            results.extend(data.get("elevation", []))
        except Exception as e:
            logging.error(f"高程API失败: {e}")
            return None
    return results


def _build_contour_image(x_start, y_start, zoom, cols, rows):
    """用DEM数据本地绘制彩色等高线地形图"""
    import matplotlib.pyplot as plt
    import numpy as np
    from scipy.ndimage import zoom as ndi_zoom

    total_w, total_h = cols * TILE_SIZE, rows * TILE_SIZE

    nx, ny = 20, 20
    pts = []
    for j in range(ny):
        for i in range(nx):
            px = (i + 0.5) * total_w / nx
            py = (j + 0.5) * total_h / ny
            pts.append(_pixel_to_lat_lon(px, py, x_start, y_start, zoom))

    elevs = _fetch_elevations(pts)
    if elevs is None or len(elevs) != len(pts):
        raise RuntimeError("无法获取采样高程")

    grid = np.array(elevs, dtype=float).reshape((ny, nx))
    big = ndi_zoom(grid, (256 / ny, 256 / nx), order=1, grid_mode=True, mode="nearest")
    vmin = np.floor(grid.min() / 10) * 10
    vmax = np.ceil(grid.max() / 10) * 10

    rng = vmax - vmin
    if rng <= 30:
        interval = 5
    elif rng <= 100:
        interval = 10
    elif rng <= 300:
        interval = 25
    else:
        interval = 50
    levels = np.arange(vmin, vmax + interval / 2, interval)

    fig = plt.figure(figsize=(total_w / 100, total_h / 100), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.imshow(big, cmap="terrain", origin="upper", aspect="auto", vmin=vmin, vmax=vmax, interpolation="bicubic")
    cs = ax.contour(big, levels=levels, colors="k", linewidths=0.6, alpha=0.8)
    ax.clabel(cs, inline=True, fontsize=6, fmt="%d")
    ax.axis("off")

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=100)
    plt.close(fig)
    buf.seek(0)
    img = Image.open(buf).convert("RGB")
    return img


def _inspection_tile(zoom, x, y):
    url = f"https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{zoom}/{y}/{x}"
    req = urllib.request.Request(url, headers={"User-Agent": "TerraiNav/1.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        if resp.headers.get("blank-tile", "").lower() == "true":
            raise OSError("服务报告该瓦片无影像")
        return resp.read()


@app.post("/api/inspection_snapshot")
def inspection_snapshot():
    data = request.get_json()
    if not isinstance(data, dict):
        return jsonify(error="需要地图边界及网格尺寸"), 400
    classify = None
    if data.get("classify"):
        analyzer = session_analyzer(logged_in_user())
        if not analyzer:
            return jsonify(error="请先在模型配置中测试连接，再启用地表识别"), 400
        classify = analyzer.classify_land_cover
    try:
        rows, cols = request_grid(data)
        result = snapshot(data, int(data["zoom"]), rows, cols, _inspection_tile, _fetch_elevations, classify)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        return jsonify(error=str(exc)), 400
    return jsonify(result)


@app.route("/api/analyze_map_region", methods=["POST"])
def analyze_map_region():
    """
    新增接口: 通过地图经纬度边界启动分析 (无需上传文件)
    输入 JSON: { north, south, east, west, zoom, rows, cols, start_point, tile_source, profile }
    返回: { task_id }
    """
    try:
        data = request.get_json(force=True)
        if not isinstance(data, dict):
            return jsonify({"success": False, "error": "请提供JSON请求体"}), 400

        north = float(data.get("north", 0))
        south = float(data.get("south", 0))
        east = float(data.get("east", 0))
        west = float(data.get("west", 0))
        zoom = int(data.get("zoom", 16))
        rows, cols = request_grid(data)
        start_point_str = str(data.get("start_point", "0,0")).strip()
        tile_source = str(data.get("tile_source", "esri")).strip()

        start_point = parse_start_point(start_point_str, rows, cols)
        profile = data.get("profile", "relief" if tile_source == "demcontour" else "surface")
        if (not isinstance(profile, str) or profile not in evidence.PROFILES
                or tile_source not in ("esri", "demcontour")
                or (profile == "relief") != (tile_source == "demcontour")):
            return jsonify(success=False, error="底图和初查类型不匹配"), 400
        owner = logged_in_user()
        if request.headers.get("Authorization") and not owner:
            return jsonify(success=False, error="请重新登录后分析"), 401
        analyzer_local = session_analyzer(owner)
        if analyzer_local is None and (profile != "relief" or owner is None):
            return jsonify(success=False, error="请先在本次会话连接模型"), 400

        logging.info(f"地图区域分析: {north:.4f},{west:.4f} - {south:.4f},{east:.4f}, zoom={zoom}")
        logging.info(f"瓦片源: {tile_source}, 分块: {rows}x{cols}, 起点: {start_point}")

        bounds = dict(north=north, south=south, east=east, west=west)
        stitched_img, cells = capture_region(
            bounds, zoom, rows, cols, _inspection_tile,
            surface=_build_contour_image if tile_source == "demcontour" else None)
        img_width, img_height = stitched_img.size
        image_path = os.path.join(UPLOAD_FOLDER, f"map_{uuid.uuid4().hex}.png")
        stitched_img.save(image_path)
        logging.info(f"拼接图保存: {image_path}, 尺寸: {img_width}x{img_height}")

        payload = {
            "analyzer": analyzer_local,
            "assessor": assessor,
            "planner": planner,
            "image_path": image_path,
            "img_width": img_width,
            "img_height": img_height,
            "rows": rows,
            "cols": cols,
            "start_point": start_point,
            "bounds": bounds, "cells": cells, "zoom": zoom,
            "profile": profile, "owner": owner, "revision_lock": Lock(),
            "captured_at": evidence.now(),
        }
        task_id, _ = create_task_record("analyze_map_region", payload)
        worker = threading.Thread(target=process_threat_task, args=(task_id,), daemon=True)
        worker.start()

        return jsonify({"success": True, "task_id": task_id, "status": "pending"})

    except (ValueError, TypeError, OverflowError) as e:
        return jsonify(success=False, error=str(e)), 400
    except Exception as e:
        logging.error(f"地图区域分析失败: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500


# ========================== 瓦片服务 ==========================

_tile_cache = {}
_tile_cache_max = 300


def _generate_contour_tile_bytes(x, y, z):
    """为单个瓦片生成等高线图 PNG (DEM采样 -> matplotlib等高线)"""
    import matplotlib.pyplot as plt
    import numpy as np
    from scipy.ndimage import zoom as ndi_zoom

    # 瓦片四角经纬度 (NW和SE)
    n = 2 ** z
    lat_n = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
    lon_w = x / n * 360.0 - 180.0
    lat_s = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + 1) / n))))
    lon_e = (x + 1) / n * 360.0 - 180.0

    # 10x10 DEM采样点
    nx, ny = 10, 10
    pts = []
    for j in range(ny):
        for i in range(nx):
            lat = lat_n - (j + 0.5) * (lat_n - lat_s) / ny
            lon = lon_w + (i + 0.5) * (lon_e - lon_w) / nx
            pts.append((lat, lon))

    elevs = _fetch_elevations(pts)
    if elevs is None or len(elevs) < nx * ny:
        img = Image.new("RGB", (TILE_SIZE, TILE_SIZE), (200, 220, 200))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    grid = np.array(elevs, dtype=float).reshape((ny, nx))
    big = ndi_zoom(grid, (256 / ny, 256 / nx), order=1, grid_mode=True, mode="nearest")
    vmin = np.floor(grid.min() / 10) * 10
    vmax = np.ceil(grid.max() / 10) * 10
    if vmax <= vmin:
        vmax = vmin + 10

    rng = vmax - vmin
    if rng <= 20:
        interval = 5
    elif rng <= 80:
        interval = 10
    elif rng <= 200:
        interval = 25
    else:
        interval = 50
    levels = np.arange(vmin, vmax + interval / 2, interval)

    fig = plt.figure(figsize=(2.56, 2.56), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.imshow(big, cmap="terrain", origin="upper", vmin=vmin, vmax=vmax, interpolation="bicubic")
    cs = ax.contour(big, levels=levels, colors="k", linewidths=0.4, alpha=0.7)
    ax.clabel(cs, inline=True, fontsize=5, fmt="%d")
    ax.axis("off")

    buf = io.BytesIO()
    fig.savefig(buf, format="PNG", dpi=100)
    plt.close(fig)
    buf.seek(0)
    return buf.getvalue()


def replace_missing_image(payload, cell):
    bounds = dict(north=cell["nw"][0], west=cell["nw"][1], south=cell["se"][0], east=cell["se"][1])
    crop, replacement = capture_region(bounds, payload["zoom"], 1, 1, _inspection_tile)
    if replacement[0]["missing"]:
        return False
    left, top, right, bottom = cell["pixel_window"]
    with Image.open(payload["image_path"]) as original:
        updated = original.convert("RGBA")
    updated.paste(crop.resize((right-left, bottom-top), Image.Resampling.NEAREST), (left, top))
    payload["image_path"] = os.path.join(UPLOAD_FOLDER, f"map_{uuid.uuid4().hex}.png")
    updated.save(payload["image_path"])
    cell["captured_at"] = evidence.now()
    return True


@app.post("/api/analyze_map_region/<task_id>/retry")
def retry_observation(task_id):
    task = get_task_record(task_id)
    if not task or not task["payload"].get("profile") or not owns_map_task(task):
        return jsonify(success=False, error="任务不存在、会话不符或已过期"), 404
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(success=False, error="需要格号和结果版本"), 400
    cell_id, revision, action = data.get("cell_id"), data.get("revision"), data.get("action")
    if type(cell_id) is not int or type(revision) is not int or action not in ("image", "model", "dem"):
        return jsonify(success=False, error="无效的格号、版本或补查操作"), 400

    # One writer per snapshot. An identical request for the previous revision
    # returns its committed result, including after a lost HTTP response.
    with task["payload"]["revision_lock"]:
        result = task.get("result")
        if not result:
            return jsonify(success=False, error="初次分析尚未完成"), 409
        key = (cell_id, revision, action)
        if task.get("last_retry") == key:
            return jsonify(success=True, result=result)
        if result["revision"] != revision:
            return jsonify(success=False, error="结果版本已更新，请查看新版本"), 409
        if not 1 <= cell_id <= len(result["cells"]) or action not in result["cells"][cell_id-1]["retry_actions"]:
            return jsonify(success=False, error="本格不支持该补查操作"), 400
        payload = dict(task["payload"])
        if action != "dem" and session_analyzer(payload["owner"]) is not payload["analyzer"]:
            return jsonify(success=False, error="模型会话不符，未发起新请求"), 403
        cells = list(result["cells"])
        cell = deepcopy(cells[cell_id-1])
        try:
            if action == "image" and not replace_missing_image(payload, cell):
                return jsonify(success=False, error="本格影像仍不完整，已保留原版本"), 502
            cell = cells[cell_id-1] = evidence.retry_cell(cell, payload, _fetch_elevations, action)
            cell["observation_revision"] = revision + 1
            payload["cells"] = cells
            updated = map_result(task_id, payload, cells, revision + 1, result)
        except Exception:
            logging.exception("单格补查失败")
            return jsonify(success=False, error="补查未完成，已保留原版本"), 500
        if not update_task_record(task_id, result=updated, payload=payload, last_retry=key):
            return jsonify(success=False, error="分析会话已过期"), 410
        return jsonify(success=True, result=updated)


@app.route("/api/map_overlay", methods=["POST"])
def map_overlay():
    """生成等高线叠加图 (透明背景 + 等高线 + 注记), 用于地图覆盖层"""
    try:
        import matplotlib.pyplot as plt
        data = request.get_json(force=True)
        if not data:
            return jsonify({"success": False, "error": "缺少请求体"}), 400

        north = float(data["north"])
        south = float(data["south"])
        east = float(data["east"])
        west = float(data["west"])
        zoom = int(data.get("zoom", 16))

        import numpy as np
        from scipy.ndimage import zoom as ndi_zoom

        nx, ny = 20, 20
        bounds = dict(north=north, south=south, east=east, west=west)
        left, top, right, bottom = projected_bounds(bounds, zoom)
        canvas_w, canvas_h = round(right-left), round(bottom-top)
        if not (1 <= canvas_w <= 2560 and 1 <= canvas_h <= 2560):
            return jsonify(success=False, error="等高线选区尺寸无效，请调整地图范围"), 400
        pts = grid_centers(bounds, ny, nx)

        elevs = _fetch_elevations(pts)
        if elevs is None or len(elevs) < nx * ny:
            return jsonify({"success": False, "error": "无法获取高程数据"}), 500

        grid = np.array(elevs, dtype=float).reshape((ny, nx))
        big = ndi_zoom(grid, (256 / ny, 256 / nx), order=1, grid_mode=True, mode="nearest")
        rng = grid.max() - grid.min()
        if rng <= 30: interval = 5
        elif rng <= 100: interval = 10
        elif rng <= 300: interval = 25
        else: interval = 50
        levels = np.arange(np.floor(grid.min() / 10) * 10, grid.max() + interval / 2, interval)

        dpi = 100
        size = np.nextafter(np.asarray((canvas_w, canvas_h), dtype=float) / dpi, np.inf)
        fig = plt.figure(figsize=size, dpi=dpi)
        fig.patch.set_alpha(0)
        ax = fig.add_axes([0, 0, 1, 1])
        ax.set_facecolor((0, 0, 0, 0))

        ax.imshow(big, cmap="terrain", alpha=0.35, origin="upper", aspect="auto",
                  vmin=np.floor(grid.min() / 10) * 10, vmax=np.ceil(grid.max() / 10) * 10,
                  extent=[0, canvas_w, canvas_h, 0], interpolation="bicubic")
        cs = ax.contour((np.arange(big.shape[1])+.5)*canvas_w/big.shape[1],
                        (np.arange(big.shape[0])+.5)*canvas_h/big.shape[0],
                        big, levels=levels, colors="#1a1a2e", linewidths=1.2, alpha=0.85)
        ax.clabel(cs, inline=True, fontsize=7, fmt="%d", colors="#1a1a2e")
        ax.axis("off")
        ax.set_xlim(0, canvas_w)
        ax.set_ylim(canvas_h, 0)

        buf = io.BytesIO()
        fig.savefig(buf, format="PNG", dpi=dpi, transparent=True, pad_inches=0)
        plt.close(fig)
        buf.seek(0)

        fname = f"overlay_{uuid.uuid4().hex[:8]}.png"
        fpath = os.path.join(OUTPUT_FOLDER, fname)
        os.makedirs(OUTPUT_FOLDER, exist_ok=True)
        with open(fpath, "wb") as f:
            f.write(buf.getvalue())

        url = url_for("serve_output", filename=fname, _external=False)
        return jsonify({
            "success": True,
            "image_url": url,
            "bounds": {"north": north, "south": south, "east": east, "west": west},
        })
    except (ValueError, KeyError, TypeError, OverflowError) as e:
        return jsonify(success=False, error=str(e)), 400
    except Exception as e:
        logging.error(f"等高线叠加图生成失败: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/geocode", methods=["GET"])
def geocode():
    """地名地理编码 - 多源回退 (Open-Meteo → Photon), 均失败时返回明确错误"""
    q = request.args.get("q", "").strip()
    if not q:
        return jsonify({"success": False, "error": "缺少查询参数 q"}), 400

    backends = [
        ("Open-Meteo", f"https://geocoding-api.open-meteo.com/v1/search?name={urllib.parse.quote(q)}&count=3&language=en"),
        ("Photon", f"https://photon.komoot.io/api/?q={urllib.parse.quote(q)}&limit=3"),
    ]

    last_error = ""
    for name, url in backends:
        req = urllib.request.Request(url, headers={"User-Agent": "TerraiNav/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=8, context=_SSL_CTX) as resp:
                raw = resp.read()
            if not raw or raw[:1] == b"<":
                last_error = f"{name} 返回无效响应"
                continue
            data = json.loads(raw.decode("utf-8"))

            results = []
            if isinstance(data, list):  # Nominatim-style
                for r in data[:3]:
                    results.append({"lat": float(r["lat"]), "lon": float(r["lon"]),
                                    "display_name": r.get("display_name", q)})
            elif isinstance(data, dict) and "results" in data:  # Open-Meteo
                for r in data["results"][:3]:
                    results.append({"lat": float(r["latitude"]), "lon": float(r["longitude"]),
                                    "display_name": f"{r.get('name', q)}, {r.get('country', '')}"})
            elif isinstance(data, dict) and "features" in data:  # Photon/GeoJSON
                for f in data["features"][:3]:
                    c = f["geometry"]["coordinates"]
                    p = f.get("properties", {})
                    results.append({"lat": c[1], "lon": c[0],
                                    "display_name": f"{p.get('name', q)}, {p.get('country', '')}"})
            if results:
                return jsonify({"success": True, "results": results})
            last_error = f"{name} 未找到结果"
        except Exception as e:
            last_error = f"{name}: {e}"
            continue

    return jsonify({"success": False, "error": f"地理编码失败 ({last_error})。请直接输入经纬度，如 39.9,116.4"}), 200


@app.route("/api/tile/<source>/<int:z>/<int:x>/<int:y>.png", methods=["GET"])
def serve_tile(source, z, x, y):
    """统一瓦片服务: esri=代理卫星图, demcontour=本地生成等高线"""
    cache_key = f"{source}/{z}/{x}/{y}"

    if cache_key in _tile_cache:
        return _tile_cache[cache_key], 200, {"Content-Type": "image/png"}

    if source == "demcontour":
        try:
            png_data = _generate_contour_tile_bytes(x, y, z)
        except Exception as e:
            logging.error(f"等高线瓦片生成失败: {e}")
            png_data = b""
    else:
        # esri 或任何其他源 -> 代理 Esri 卫星
        url = f"https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
        req = urllib.request.Request(url, headers={"User-Agent": "TerraiNav/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=20, context=_SSL_CTX) as resp:
                png_data = resp.read()
        except Exception as e:
            logging.warning(f"瓦片代理失败 ({z}/{x}/{y}): {e}")
            png_data = b""

    if len(_tile_cache) >= _tile_cache_max:
        # 清理一半缓存
        for k in list(_tile_cache.keys())[:_tile_cache_max // 2]:
            del _tile_cache[k]

    _tile_cache[cache_key] = png_data
    return png_data, 200, {"Content-Type": "image/png"}


if __name__ == "__main__":
    # 确保static/output目录存在
    os.makedirs(OUTPUT_FOLDER, exist_ok=True)
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
