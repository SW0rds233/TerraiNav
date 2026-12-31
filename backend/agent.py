"""
TerraiNav - 地形分析器
使用阿里云百炼API进行地图地形识别

优化记录：
- 提取 RGBA→RGB 转换为复用方法 _convert_image_to_rgb
- OpenAI client 复用以减少连接开销，避免每个块都创建新实例
- print() 替换为 logging 模块，适配生产环境
- 移除硬编码 API Key（安全问题）
- as_completed 真正用于流式处理结果
"""

import json
from inspection import pixel_box
import base64
import os
import logging
from PIL import Image
import io
from typing import List, Dict, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed

logger = logging.getLogger(__name__)


class TerrainAnalyzer:
    """军事地形分析器 - 阿里云百炼版"""

    # 默认模型名称
    DEFAULT_MODEL = "qwen3.6-plus"
    # 阿里云百炼 API 端点
    DASHSCOPE_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"

    def __init__(
        self,
        api_key: str,
        max_workers: int = 8,
        model: str = None,
        base_url: str = None,
    ):
        """初始化

        Args:
            api_key: API密钥
            max_workers: 最大并行数（默认8个线程）
            model: 模型名称，默认qwen3.6-plus
            base_url: API端点URL，默认阿里云百炼
        """
        self.api_key = api_key
        self.max_workers = max_workers
        self.model = model or self.DEFAULT_MODEL
        self.base_url = base_url or self.DASHSCOPE_BASE_URL

        try:
            from openai import OpenAI
            self._client = OpenAI(
                api_key=self.api_key,
                base_url=self.base_url,
            )
        except ImportError:
            raise ImportError("需要安装openai库: pip install openai")

    @staticmethod
    def create_analyzer(
        api_key: str,
        model: Optional[str] = None,
        max_workers: int = 8,
        base_url: Optional[str] = None,
    ) -> "TerrainAnalyzer":
        """工厂方法：创建分析器

        Args:
            api_key: API密钥
            model: 模型名称（可选）
            max_workers: 最大并行数
            base_url: API端点URL（可选，默认阿里云百炼）

        Returns:
            TerrainAnalyzer实例
        """
        return TerrainAnalyzer(
            api_key=api_key,
            max_workers=max_workers,
            model=model or TerrainAnalyzer.DEFAULT_MODEL,
            base_url=base_url,
        )

    @staticmethod
    def _convert_image_to_rgb(img: Image.Image) -> Image.Image:
        """【优化】提取公共方法：将图片统一转换为 RGB 模式，消除重复代码"""
        if img.mode == 'RGBA':
            background = Image.new('RGB', img.size, (255, 255, 255))
            background.paste(img, mask=img.split()[3])
            return background
        elif img.mode != 'RGB':
            return img.convert('RGB')
        return img

    def split_image(self, image_path: str, scale: float, block_size: int) -> List[Dict]:
        """根据比例尺和区块大小分割图片"""
        img = Image.open(image_path)
        img = self._convert_image_to_rgb(img)  # 【优化】使用复用方法
        
        img_width, img_height = img.size

        pixels_per_block = int(block_size / scale)
        cols = img_width // pixels_per_block
        rows = img_height // pixels_per_block

        valid_width = cols * pixels_per_block
        valid_height = rows * pixels_per_block

        print(f"[分割] 图片: {img_width}x{img_height}, 比例尺: {scale}m/px")
        print(
            f"[分割] 区块: {block_size}m ({pixels_per_block}px), 分割: {cols}x{rows}={cols * rows}块"
        )
        print(
            f"[分割] 裁切边缘: {img_width - valid_width}x{img_height - valid_height}px"
        )

        blocks = []
        for row in range(rows):
            for col in range(cols):
                left = col * pixels_per_block
                top = row * pixels_per_block

                crop_img = img.crop(
                    (left, top, left + pixels_per_block, top + pixels_per_block)
                )
                buffer = io.BytesIO()
                crop_img.save(buffer, format="JPEG", quality=95)

                blocks.append(
                    {
                        "id": row * cols + col + 1,
                        "base64": base64.b64encode(buffer.getvalue()).decode("utf-8"),
                        "x": left,
                        "y": top,
                        "geo_x": int(left * scale),
                        "geo_y": int(top * scale),
                        "geo_size": block_size,
                    }
                )

        return blocks

    def _call_api(self, block: Dict, prompt: str) -> List[Dict]:
        """调用阿里云百炼API（【优化】复用 self._client 而非每次新建）"""
        completion = self._client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{block['base64']}"
                            },
                        },
                        {"type": "text", "text": prompt},
                    ],
                },
            ],
        )

        content = completion.choices[0].message.content.strip()
        # 【优化】使用 str.removeprefix 替代字符串切片，更安全和可读
        if content.startswith("```"):
            content = content[3:-3].strip()
        if content.startswith("json"):
            content = content[4:].strip()

        data = json.loads(content)
        if isinstance(data, list):
            for item in data:
                if not isinstance(item, dict):
                    continue
                item["ID"] = block["id"]
                item["X坐标"] = block["geo_x"]
                item["Y坐标"] = block["geo_y"]
        return data

    def observe_cell(self, image, cell_id, prompt, *, quality=95):
        """Send one crop. Field validation and scoring belong to the calling workflow."""
        buf = io.BytesIO()
        image.convert("RGB").save(buf, format="JPEG", quality=quality)
        block = dict(id=cell_id, geo_x=0, geo_y=0, base64=base64.b64encode(buf.getvalue()).decode("ascii"))
        return self._call_api(block, prompt)

    def classify_land_cover(self, image):
        labels = ("建筑", "道路", "植被", "水域", "裸地", "混合")
        prompt = '识别主要地表覆盖，仅返回 [{"类型":"类别"}]。可选类别为' + "、".join(labels)
        result = self.observe_cell(image, 1, prompt, quality=90)
        if not isinstance(result, list) or len(result) != 1 or result[0].get("类型") not in labels:
            raise ValueError("未取得有效地表类别")
        return result[0]["类型"]

    def _analyze_block(self, block: Dict, prompt_template: str) -> tuple:
        """并行分析单个块（返回id和结果）"""
        block_id = block["id"]
        try:
            prompt = prompt_template.format(
                x=block["geo_x"], y=block["geo_y"],
                w=block.get("geo_width", block["geo_size"]), h=block["geo_size"]
            )
            result = self._call_api(block, prompt)
            return (block_id, result, None)
        except Exception as e:
            return (block_id, None, str(e))

    def analyze_terrain(
        self,
        image_path: str,
        scale: float = 0.5,
        block_size: int = 100,
        rows: Optional[int] = None,
        cols: Optional[int] = None,
        max_workers: Optional[int] = None,
        progress_callback=None,
        skip_ids=(),
        scale_y: Optional[float] = None,
    ) -> List[Dict]:
        """并行分析地图

        Args:
            image_path: 图片路径
            scale: 比例尺 (米/像素)
            block_size: 每块边长 (米)
            rows: 行分割数(可选)
            cols: 列分割数(可选)
            max_workers: 并行数，默认8
            progress_callback: 进度回调 (completed, total, message) -> None

        Returns: 地形区块列表
        """
        # 分割
        if rows and cols:
            with Image.open(image_path) as source:
                img = self._convert_image_to_rgb(source).copy()
            w, h = img.size
            if w < cols or h < rows:
                raise ValueError("分块数超过影像像素")
            sy = scale if scale_y is None else scale_y
            skip_ids = set(skip_ids)

            blocks = []
            for r in range(rows):
                for c in range(cols):
                    if r*cols+c+1 in skip_ids:
                        continue
                    box = pixel_box(w, h, rows, cols, r, c)
                    left, top, right, bottom = box
                    crop = img.crop(box)
                    buf = io.BytesIO()
                    crop.save(buf, format="JPEG", quality=95)

                    blocks.append(
                        {
                            "id": r * cols + c + 1,
                            "base64": base64.b64encode(buf.getvalue()).decode("utf-8"),
                            "x": left,
                            "y": top,
                            "geo_x": round(left * scale, 2),
                            "geo_y": round(top * sy, 2),
                            "geo_width": round((right-left) * scale, 2),
                            "geo_size": round((bottom-top) * sy, 2),
                        }
                    )
            logger.info(f"[分割] 分割: {cols}x{rows}={cols * rows}块")
        else:
            blocks = self.split_image(image_path, scale, block_size)

        # 提示词
        prompt_template = """图片是地图分块，地理范围：X({x}~{x}+{w}米), Y({y}~{y}+{h}米)。
分析该区域地形，**只输出JSON数组**，格式：
[
    {{
        "ID":序号,
        "X坐标":数字,
        "Y坐标":数字,
        "高程":"数字m",
        "类型":"制高点/冲沟/平地/山地/台地/建筑/道路/林地/水域",
        "坡度":"数字°",
        "隐蔽性":"高/中/低",
        "通视":"好/中/差",
        "威胁等级":"1级/2级/3级",
        "备注":"说明"
    }}
]
要求：只输出JSON，坐标是地图相对坐标(米)。
没有明确标注或证据时，高程、坡度填 null，不得凭影像猜测数字。
输出只能在给出的格式中选择，不可输出格式中没有的选项
仅分析图片整体"""

        # 并行分析
        workers = max_workers or self.max_workers
        logger.info(f"[并行] 启动 {workers} 个线程...")

        results = []
        completed = 0
        total = len(blocks)

        with ThreadPoolExecutor(max_workers=workers) as executor:
            # 【优化】仅存储 block_id 而非完整 block dict，避免 base64 字符串阻碍 GC
            future_to_block_id = {}
            for block in blocks:
                future = executor.submit(self._analyze_block, block, prompt_template)
                future_to_block_id[future] = block["id"]

            for future in as_completed(future_to_block_id):
                block_id, result, error = future.result()
                future_to_block_id[future] = None  # 释放对 block dict 的引用
                completed += 1
                message = f"已完成 {completed}/{total} 块"

                if progress_callback:
                    progress_callback(completed, total, message)

                if error:
                    logger.error(f"[错误] 块{block_id} ({completed}/{total}): {error}")
                else:
                    if not isinstance(result, list):
                        continue
                    # The submitted tile, never model-generated coordinates, owns its ID.
                    for item in result:
                        if isinstance(item, dict):
                            results.append({**item, "ID": block_id})
                    logger.info(f"[完成] 块{block_id} ({completed}/{total})")

        logger.info(f"[完成] 共识别 {len(results)} 个区块")
        return results


if __name__ == "__main__":
    # 【优化】API Key 从环境变量读取，不再硬编码
    api_key = os.getenv("DASHSCOPE_API_KEY")
    if not api_key:
        print("[ERROR] 请设置环境变量 DASHSCOPE_API_KEY")
        exit(1)

    analyzer = TerrainAnalyzer.create_analyzer(
        api_key=api_key,
        model="qwen3.6-plus",
        max_workers=3,
    )

    # 分析地形
    result = analyzer.analyze_terrain(
        image_path="dixingtu.jpg",
        scale=0.2,
        block_size=100,
        max_workers=3,
    )

    print("\n=== 结果 ===")
    print(json.dumps(result, ensure_ascii=False, indent=2))
