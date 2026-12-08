"""牌面识别器 v7（**D-117**）。

**v6 的失败原因**
    用「饱和度 > 45」当彩色图案，但模板 PNG 带 alpha，
    透明区域的 RGB 是**未定义的垃圾值**（很多是纯色），
    导致模板图案覆盖率普遍 **0.9+**（一整张都是「图案」），
    自匹配塌缩成 `9s`。

**v7 的修法**
    * **模板**：直接用 **alpha 通道**当图案掩膜 —— 那是官方给出的
      精确字形/圆点轮廓，零阈值、零噪声。
    * **实战牌面**：先把 alpha 合成为白底，再估计「米白底色」，
      用「与底色的差异」+「饱和度」两路求并集得到图案。

**匹配**
    图案掩膜 -> 包围盒归一化到 90x130 -> 与模板做 IoU。

**适用范围（D-109）**
    弃牌 / 他家弃牌 / 副露 / 摸牌 = 正面朝上，可识别。
    **我方手牌 = 背面朝上，物理不可见** -> 必须走协议侧。

**只读。**
"""
from __future__ import annotations

import os
from dataclasses import dataclass

import cv2
import numpy as np

TILE_NAMES = ([f"{i}{s}" for s in "mps" for i in range(1, 10)] +
              [f"{i}z" for i in range(1, 8)] +
              ["0m", "0p", "0s"])

TARGET_W, TARGET_H = 90, 130
TEMPLATE_DIR = r"D:\CapJongData\templates\tiles_hi"


# ---------------------------------------------------------------- 图像工具

def _composite_white(img: np.ndarray) -> np.ndarray:
    """把带 alpha 的图合成到白底，返回 BGR。"""
    if img is None or getattr(img, "size", 0) == 0:
        return np.zeros((1, 1, 3), np.uint8)
    if img.ndim == 2:
        return cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    if img.shape[2] == 4:
        a = img[:, :, 3:4].astype(np.float32) / 255.0
        rgb = img[:, :, :3].astype(np.float32) * a + 255.0 * (1 - a)
        return rgb.astype(np.uint8)
    return img[:, :, :3]


def _gray(img: np.ndarray) -> np.ndarray:
    bgr = _composite_white(img)
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)


def _hsv(img: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(_composite_white(img), cv2.COLOR_BGR2HSV)


# ---------------------------------------------------------------- 图案提取

def template_pattern(img: np.ndarray) -> np.ndarray | None:
    """模板图案掩膜 = **alpha 通道**（官方精确字形）。"""
    if img is None or img.ndim != 3 or img.shape[2] != 4:
        return None
    a = (img[:, :, 3] > 100).astype(np.uint8)
    if a.sum() == 0:
        return None
    return a


def live_pattern(bgr: np.ndarray) -> np.ndarray | None:
    """实战牌面 -> 图案掩膜。

    牌面结构：**米白底 + 深色字/彩色圆点**。

    **关键（D-118）：必须先切出「牌身」，再在牌身里找图案。**
        否则裁切框外的**桌面背景**会被一起算成「墨迹」，
        图案掩膜被背景污染 -> 任何牌都匹配不上。

    步骤
    1. 用局部高通找「比周围亮」的**牌身**连通域
    2. 牌身内取高亮度低饱和像素做「米白底色」参考
    3. 图案 = 明显暗于底色的像素 ∪ 高饱和像素（**只在牌身内**）
    4. 去掉孤立噪点
    """
    if bgr is None or bgr.size == 0:
        return None
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    s, v = hsv[:, :, 1], hsv[:, :, 2]
    if v.size == 0:
        return None

    # ---- 1. 牌身：局部比背景亮 ----
    body = _tile_body(v)
    if body is None:
        return None

    # ---- 2/3. 只在牌身内找图案 ----
    base = float(np.percentile(v[body > 0], 85)) if body.sum() else 0.0
    if base < 25:
        return None
    thr = max(20.0, base - 70.0)

    dark = (v < thr) & (body > 0)
    colored = (s > 55) & (body > 0)
    m = (dark | colored).astype(np.uint8)

    # ---- 4. 清理 ----
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((2, 2), np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    if m.sum() == 0:
        return None
    return m


def _tile_body(v: np.ndarray) -> np.ndarray | None:
    """找「牌身」：局部高通后的大块连通域（牌比桌面亮）。"""
    if v.size == 0:
        return None
    k = min(51, (min(v.shape) // 2) * 2 + 1)
    if k < 3:
        return None
    bg = cv2.medianBlur(v, k)
    hi = ((v.astype(np.int16) - bg.astype(np.int16)) > 12).astype(np.uint8)
    hi = cv2.morphologyEx(hi, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(hi, 8)
    if n <= 1:
        return None
    # 取面积最大的连通域当牌身
    kbest = 1 + int(np.argmax(st[1:, 4]))
    area = st[kbest, 4]
    if area < 60:
        return None
    return (lab == kbest).astype(np.uint8)


def _normalize(mask: np.ndarray) -> np.ndarray | None:
    """掩膜 -> 包围盒归一化到 90x130（float 0/1）。"""
    if mask is None or mask.size == 0:
        return None
    cols = np.where(mask.sum(axis=0) > 0)[0]
    rows = np.where(mask.sum(axis=1) > 0)[0]
    if len(cols) == 0 or len(rows) == 0:
        return None
    crop = mask[rows.min():rows.max() + 1, cols.min():cols.max() + 1]
    if crop.size == 0:
        return None
    r = cv2.resize(crop.astype(np.float32), (TARGET_W, TARGET_H),
                   interpolation=cv2.INTER_AREA)
    return (r > 0.25).astype(np.float32)


def norm_live(bgr: np.ndarray) -> np.ndarray | None:
    m = live_pattern(bgr)
    return _normalize(m) if m is not None else None


def norm_template(img: np.ndarray) -> np.ndarray | None:
    m = template_pattern(img)
    if m is None:
        # 无 alpha -> 退回实时算法
        return norm_live(_composite_white(img))
    return _normalize(m)


# ---------------------------------------------------------------- 结果

@dataclass
class TileGuess:
    name: str = ""
    score: float = 0.0
    second: str = ""
    second_score: float = 0.0

    @property
    def margin(self) -> float:
        return self.score - self.second_score

    @property
    def confident(self) -> bool:
        return bool(self.name) and self.margin > 0.02 and self.score > 0.45


# ---------------------------------------------------------------- 匹配器

class TileMatcher:
    """正面朝上牌面识别器。"""

    def __init__(self, template_dir: str = TEMPLATE_DIR):
        self.templates: dict[str, np.ndarray] = {}
        for name in TILE_NAMES:
            f = os.path.join(template_dir, f"{name}.png")
            if not os.path.exists(f):
                continue
            img = cv2.imread(f, cv2.IMREAD_UNCHANGED)
            if img is None:
                continue
            self.templates[name] = img
        if not self.templates:
            raise RuntimeError(f"没有模板: {template_dir}")
        self._stack: tuple[np.ndarray, list[str]] | None = None
        self.blank = "5z"

    def _build(self):
        if self._stack is not None:
            return
        names = sorted(self.templates)
        M = []
        for n in names:
            p = norm_template(self.templates[n])
            M.append(p if p is not None
                     else np.zeros((TARGET_H, TARGET_W), np.float32))
        self._stack = (np.stack(M), names)

    @property
    def coverage(self) -> dict[str, float]:
        self._build()
        M, names = self._stack
        return {n: round(float(M[i].mean()), 3) for i, n in enumerate(names)}

    def match_face(self, face: np.ndarray) -> TileGuess:
        """匹配一块**正面朝上**的牌面。"""
        if face is None or getattr(face, "size", 0) == 0:
            return TileGuess()
        self._build()
        bgr = _composite_white(face)
        pat = norm_live(bgr)
        if pat is None:
            g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            if float(g.std()) < 16.0:
                return TileGuess(self.blank, 0.5, "", 0.0)
            return TileGuess()
        M, names = self._stack
        inter = (M * pat).reshape(len(names), -1).sum(axis=1)
        union = pat.sum() + M.reshape(len(names), -1).sum(axis=1) - inter
        iou = inter / (union + 1e-9)
        order = np.argsort(-iou)
        n0 = names[order[0]]
        s0 = float(iou[order[0]])
        n1 = names[order[1]] if len(names) > 1 else ""
        s1 = float(iou[order[1]]) if len(names) > 1 else 0.0
        return TileGuess(n0, s0, n1, s1)

    def match_tile(self, tile: np.ndarray) -> TileGuess:
        g = _gray(tile)
        if g.size == 0:
            return TileGuess()
        m = (g > 150).astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
        n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
        if n <= 1:
            return self.match_face(tile)
        k = 1 + int(np.argmax(st[1:, 4]))
        bx, by, bw, bh, a = st[k]
        if a < 100:
            return self.match_face(tile)
        return self.match_face(tile[by:by + bh, bx:bx + bw])

    def match_batch(self, faces: list[np.ndarray]) -> list[TileGuess]:
        return [self.match_face(f) for f in faces]


def main():
    m = TileMatcher()
    print(f"模板 {len(m.templates)} 种")
    cov = m.coverage
    print(f"覆盖率: min={min(cov.values()):.3f} max={max(cov.values()):.3f}")
    odd = {k: v for k, v in cov.items() if v > 0.70 or v < 0.05}
    print(f"异常: {odd}")

    ok = 0
    bad = []
    for name, img in m.templates.items():
        g = m.match_face(img)
        if g.name == name:
            ok += 1
        else:
            bad.append((name, g.name, round(g.score, 3)))
    print(f"自匹配 {ok}/{len(m.templates)}")
    for b in bad[:14]:
        print("   错:", b)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
