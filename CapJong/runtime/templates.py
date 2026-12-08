"""牌面模板库 + 匹配器（视觉层核心）。

**为什么用模板匹配而不是分类器（D-100）**
    之前的端到端分类器失败（D-046~D-050）：
    * 4K 手牌分类中位置信度 0.34，61% < 0.4
    * 51% 塌缩到 `5z`
    原因：把「渲染后的牌」当成自然图像做端到端训练，样本极少。

    现在有**权威的牌面源**（D-099）：客户端 atlas 里 37 张 sprite，
    名字直接是协议牌名（`1m`..`9s`/`1z`..`7z` + 赤 `0m`/`0p`/`0s`）。
    → 模板匹配天然输出**确定的牌名**，不需要置信度阈值
    → 不需要训练、不需要标注、不随风格漂移

**鲁棒性设计（D-100）**
    1. **合成到白底**再做灰度（牌面多为半透明 PNG）
    2. **双通道描述子**：
       * 通道 A：归一化互相关（整体形状）
       * 通道 B：Sobel 边缘图（笔画/图案结构，对光照/描边不敏感）
    3. **低方差保护**：白牌等近乎纯色的牌，用边缘通道主导
    4. **多尺度**：模板在 64x96 / 48x72 / 32x48 三个尺度各算一次，取最优

**只读。**
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

import cv2
import numpy as np

#: 协议牌名全集
TILES_M = [f"{i}m" for i in range(1, 10)]
TILES_P = [f"{i}p" for i in range(1, 10)]
TILES_S = [f"{i}s" for i in range(1, 10)]
TILES_Z = [f"{i}z" for i in range(1, 8)]
ALL_PROTOCOL_TILES = TILES_M + TILES_P + TILES_S + TILES_Z
AKA_TILES = ["0m", "0p", "0s"]


def _build_map():
    m = {}
    for i, t in enumerate(TILES_M):
        m[t] = i
    for i, t in enumerate(TILES_P):
        m[t] = 9 + i
    for i, t in enumerate(TILES_S):
        m[t] = 18 + i
    for i, t in enumerate(TILES_Z):
        m[t] = 27 + i
    m["0m"], m["0p"], m["0s"] = 34, 35, 36
    return m


TILE_TO_ID37 = _build_map()
ID37_TO_TILE = {v: k for k, v in TILE_TO_ID37.items()}

#: 多尺度模板尺寸
SCALES = [(64, 96), (48, 72), (32, 48)]


def _to_gray_rgba(img: np.ndarray) -> np.ndarray:
    """RGBA -> 合成到白底的灰度图。"""
    if img.ndim == 2:
        return img
    if img.shape[2] == 4:
        alpha = img[:, :, 3:4].astype(np.float32) / 255.0
        rgb = img[:, :, :3].astype(np.float32)
        bg = np.full_like(rgb, 255.0)
        comp = rgb * alpha + bg * (1 - alpha)
        return cv2.cvtColor(comp.astype(np.uint8), cv2.COLOR_BGR2GRAY)
    return cv2.cvtColor(img[:, :, :3], cv2.COLOR_BGR2GRAY)


def _norm(x: np.ndarray) -> np.ndarray:
    """零均值单位方差；方差过小时返回零向量。"""
    x = x.astype(np.float32)
    s = x.std()
    if s < 1e-3:
        return np.zeros_like(x)
    return (x - x.mean()) / s


@dataclass
class TileTemplate:
    name: str
    image: np.ndarray               # 灰度（白底合成）
    edge: np.ndarray | None = None  # 边缘图
    color: np.ndarray | None = None


@dataclass
class MatchResult:
    name: str = ""
    score: float = 0.0
    second: str = ""
    second_score: float = 0.0
    margin: float = 0.0     # 与次优的差距（越大越可信）

    @property
    def confident(self) -> bool:
        return bool(self.name) and self.margin > 0.03


class TileTemplateBank:
    """牌面模板库 + 多尺度双通道匹配器。"""

    def __init__(self):
        self.templates: dict[str, TileTemplate] = {}
        self._stack: dict[tuple[int, int], tuple[np.ndarray, np.ndarray, list]] = {}
        self._dirty = True

    # ------------------------------------------------------------ 载入
    def add(self, name: str, image: np.ndarray):
        if image is None or getattr(image, "size", 0) == 0:
            return
        gray = _to_gray_rgba(image)
        edge = cv2.Sobel(cv2.Canny(gray, 40, 120), cv2.CV_32F, 1, 1)
        edge = np.abs(edge)
        color = image[:, :, :3].copy() if image.ndim == 3 else None
        self.templates[name] = TileTemplate(name, gray, edge, color)
        self._dirty = True

    def load_dir(self, path: str) -> int:
        """从目录载入 `*.png`。"""
        import glob
        n = 0
        for f in sorted(glob.glob(os.path.join(path, "*.png"))):
            img = cv2.imread(f, cv2.IMREAD_UNCHANGED)
            if img is None:
                continue
            self.add(os.path.splitext(os.path.basename(f))[0], img)
            n += 1
        return n

    def save_npz(self, path: str):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = {}
        for name, t in self.templates.items():
            data[name] = t.image
        np.savez_compressed(path, **data)

    def has_all(self) -> bool:
        return all(t in self.templates for t in ALL_PROTOCOL_TILES)

    # ------------------------------------------------------------ 匹配
    def _build(self):
        if not self._dirty:
            return
        self._stack = {}
        names = sorted(self.templates)
        for (w, h) in SCALES:
            gs, es = [], []
            for n in names:
                g = cv2.resize(self.templates[n].image, (w, h),
                               interpolation=cv2.INTER_AREA)
                e = cv2.resize(self.templates[n].edge, (w, h),
                               interpolation=cv2.INTER_AREA)
                gs.append(g)
                es.append(e)
            G = np.stack(gs).astype(np.float32)
            E = np.stack(es).astype(np.float32)
            # 预归一化
            Gn = np.stack([_norm(g) for g in G])
            En = np.stack([_norm(e) for e in E])
            self._stack[(w, h)] = (Gn, En, names)
        self._dirty = False

    def match(self, patch: np.ndarray) -> MatchResult:
        """匹配一块牌面 -> 确定牌名。"""
        if not self.templates or patch is None or getattr(patch, "size", 0) == 0:
            return MatchResult()
        self._build()
        gray = _to_gray_rgba(patch)
        edge = np.abs(cv2.Sobel(cv2.Canny(gray, 40, 120), cv2.CV_32F, 1, 1))

        best_scores: dict[str, float] = {}
        for (w, h), (Gn, En, names) in self._stack.items():
            g = cv2.resize(gray, (w, h), interpolation=cv2.INTER_AREA)
            e = cv2.resize(edge, (w, h), interpolation=cv2.INTER_AREA)
            gn, en = _norm(g), _norm(e)
            # 通道 A：整体形状相关
            sa = (Gn * gn).reshape(len(names), -1).sum(axis=1) / (w * h)
            # 通道 B：边缘结构相关
            sb = (En * en).reshape(len(names), -1).sum(axis=1) / (w * h)
            # 组合：形状 0.6 + 边缘 0.4
            sc = 0.6 * sa + 0.4 * sb
            for i, n in enumerate(names):
                # 多尺度取最优
                if n not in best_scores or sc[i] > best_scores[n]:
                    best_scores[n] = float(sc[i])

        ranked = sorted(best_scores.items(), key=lambda kv: -kv[1])
        if not ranked:
            return MatchResult()
        best_n, best_s = ranked[0]
        sec_n, sec_s = (ranked[1] if len(ranked) > 1 else ("", 0.0))
        return MatchResult(best_n, best_s, sec_n, sec_s, best_s - sec_s)

    def match_all(self, patches: list[np.ndarray]) -> list[MatchResult]:
        return [self.match(p) for p in patches]
