"""牌身检测器。

核心思路
    雀魂的牌是**紧挨着**排成一行（牌河是 3 行 x 6 列网格）。
    关键观察：**牌与牌之间的缝隙是整列暗像素**，而牌面上的符号
    虽然也有深色笔画，但不会让整列都变暗（笔画只占牌宽的一部分）。

    所以：把 ROI 按行投影切成"牌行"，在牌行内用列投影找出"整列无亮像素"
    的位置作为牌缝，再按缝切分。

为什么之前的方法不行
    - 形态学闭运算（7x7）：把整排牌粘成一块 → 连通域废掉
    - 只用连通域：牌面符号会把牌身切碎（1p 的圆圈把牌身分成两半）
    - 纯局部极小找缝：牌面上的笔画会造成局部极小，把一张牌切两半
    - 大核竖向闭运算修复牌身：水平方向会跨过牌缝 → 又粘成一块

    → 必须在"行内"用"整列无亮像素"这个**全局**判据，不能用局部极小。
"""
from __future__ import annotations

import cv2
import numpy as np

# 单张牌正立时的宽高比（贴图 26x40）
TILE_ASPECT = 0.65


class TileDetector:
    """行投影切行 + 整列暗缝切分。"""

    def __init__(
        self,
        white_lo: int = 120,
        min_w: int = 8,
        min_h: int = 12,
        max_aspect: float = 1.8,
        row_frac: float = 0.25,
        gap_dark: int = 1,
        grow_ratio: float = 3.0,
        row_win: int = 41,
        scale_aware: bool = True,
    ):
        self.white_lo = white_lo
        self.min_w = min_w
        self.min_h = min_h
        self.max_aspect = max_aspect
        # 行投影阈值（相对最大行亮像素数）
        self.row_frac = row_frac
        # 一列里"暗像素"个数 <= 此值 -> 视为牌缝
        self.gap_dark = gap_dark
        # D-024：行带沿列范围生长的最大倍数（相对核心行带高度）
        self.grow_ratio = grow_ratio
        # D-024：局部自适应阈值的窗口大小（行数）
        self.row_win = row_win
        # D-033：窗口大小按画面高度缩放（720p 用 41，4K 要更大）
        self.scale_aware = scale_aware
        self._scale = 1.0

    def _row_win(self, frame_h: int) -> int:
        """局部自适应窗口的行数 —— 随画面高度缩放。

        720p (720) -> 41；1080p -> 61；4K (2160) -> 123。
        """
        if not self.scale_aware:
            return self.row_win
        return max(3, int(frame_h * 0.057) | 1)

    # ---------- 主入口 ----------
    def detect(
        self,
        region: np.ndarray,
        cols: int = 0,
        rows: int = 0,
    ) -> list[tuple[int, int, int, int]]:
        """检测牌身。

        Parameters
            cols  列数（网格模式）。>0 时按格子检测，0 走自由模式。
            rows  行数（网格模式）。
        """
        if region is None or region.size == 0:
            return []
        h, w = region.shape[:2]
        gray = cv2.cvtColor(region, cv2.COLOR_BGR2GRAY)
        thr = self._threshold(gray)
        if thr is None:
            return []

        if cols and rows:
            return self._detect_grid(gray, thr, rows, cols)
        return self._detect_free(gray, thr)

    # ---------- 网格模式 ----------
    def _detect_grid(
        self, gray: np.ndarray, thr: int, rows: int, cols: int
    ) -> list[tuple[int, int, int, int]]:
        h, w = gray.shape[:2]
        mask = (gray > thr).astype(np.uint8)
        pitch_y = h / rows
        pitch_x = w / cols

        boxes: list[tuple[int, int, int, int]] = []
        for r in range(rows):
            y0 = int(round(r * pitch_y))
            y1 = int(round((r + 1) * pitch_y))
            if y1 <= y0:
                continue
            for c in range(cols):
                x0 = int(round(c * pitch_x))
                x1 = int(round((c + 1) * pitch_x))
                if x1 <= x0:
                    continue
                cell = mask[y0:y1, x0:x1]
                if cell.sum() / max(1, cell.size) < 0.06:
                    continue  # 空格子
                box = self._box_in_cell(cell, x0, y0)
                if box is not None:
                    boxes.append(box)
        return boxes

    def _box_in_cell(
        self, cell: np.ndarray, ox: int, oy: int
    ) -> tuple[int, int, int, int] | None:
        """格子内定位牌身（用外轮廓，填实内部空洞）。"""
        h, w = cell.shape[:2]
        if cell.sum() < 30:
            return None
        contours, _ = cv2.findContours(cell, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            return None
        best = max(contours, key=cv2.contourArea)
        if cv2.contourArea(best) < 20:
            return None
        x, y, bw, bh = cv2.boundingRect(best)
        if bw < self.min_w or bh < self.min_h:
            return None
        ar = bw / max(1, bh)
        if ar < 0.20 or ar > self.max_aspect:
            return None
        return (ox + int(x), oy + int(y), int(bw), int(bh))

    # ---------- 自由模式 ----------
    def _detect_free(self, gray: np.ndarray, thr: int) -> list[tuple[int, int, int, int]]:
        h, w = gray.shape[:2]
        mask = (gray > thr).astype(np.uint8)

        boxes: list[tuple[int, int, int, int]] = []
        for y0, y1 in self._find_rows(mask):
            boxes.extend(self._split_row(mask, y0, y1))
        return sort_boxes_grid(boxes)

    # ---------- 亮列分段模式（D-020）----------
    def detect_runs(
        self,
        region: np.ndarray,
        min_tile_w: int = 0,
    ) -> list[tuple[int, int, int, int]]:
        """按"亮列连续段"切牌 —— 适合牌河这种**牌与牌之间有明显空隙**的布局。

        为什么需要第二种切法
            手牌是**紧挨着**排的（间隙 2px），牌缝是 1 像素的整列暗线
            -> 用"整列暗缝"（`_split_row`）。
            但牌河的牌是**分散在 3x6 网格里**的，间隙可能有 7-70 像素，
            根本没有"整列暗缝"这回事 -> 必须直接找"亮列段"。

        实测（合成牌桌，1280x720）：
            暗缝法在牌河上把一张牌切成两半（21+30）
            亮列段法：手牌 13/13、牌河 6/6、10/10 全对
        """
        if region is None or region.size == 0:
            return []
        gray = cv2.cvtColor(region, cv2.COLOR_BGR2GRAY)
        thr = self._threshold(gray)
        if thr is None:
            return []
        mask = (gray > thr).astype(np.uint8)

        boxes: list[tuple[int, int, int, int]] = []
        for y0, y1 in self._find_rows(mask):
            band = mask[y0:y1]
            bright = (band > 0).any(axis=0)
            for x0, x1 in _bright_runs(bright):
                w = x1 - x0
                if w < max(self.min_w, min_tile_w):
                    continue
                seg = band[:, x0:x1]
                ys = np.where(seg.any(axis=1))[0]
                if len(ys) == 0:
                    continue
                h = int(ys.max()) - int(ys.min()) + 1
                if h < self.min_h:
                    continue
                ar = w / max(1, h)
                if ar < 0.20 or ar > self.max_aspect:
                    continue
                boxes.append((x0, y0 + int(ys.min()), w, h))
        return sort_boxes_grid(boxes)

    def _find_rows(self, mask: np.ndarray) -> list[tuple[int, int]]:
        """行投影找牌行。

        D-024：行带阈值必须是**局部自适应**的，不能用全局阈值。

        问题
            全局阈值 = `row.max() * row_frac`。手牌一行有 13 张牌（1080p 下 598 个
            亮像素），阈值就是 598*0.04 ≈ 24。但牌河里**单独一张牌**只有 33px 宽，
            牌面的数字笔画又细，某些行只剩 15~28 个亮像素 < 24 ->
            行带根本形不成，或被**拦腰截断**（只留下顶部 12 行）。

            结果：牌被当成 33x12 的"扁牌"，长宽比 2.75 > `max_aspect` -> 被丢弃。
            典型：1080p 的 7m @(653,660,33,50)，行带只剩 y660..672。

        做法
            1. **局部自适应阈值**：对每一行，用它附近 `row_win` 行窗口内的**局部最大**
               亮像素数当基准。孤立的一张牌，窗口内的局部最大就是它自己的峰值，
               于是阈值会自动降到适合小牌的尺度；手牌那种宽行则仍按宽行算。
            2. **沿列范围生长**：核心行带定下来后，再沿着它覆盖的列范围向下/向上
               生长 —— 只要相邻行在这个列范围内还有亮像素，就说明还是同一张牌。

        实测（合成牌桌，5 分辨率 × 20 样本，牌河共 1567 张）：
            全局阈值（现状）        -> 1542/1567 = 98.40%
            + 沿列范围生长          -> 1555/1567 = 99.23%
            + 局部自适应阈值        -> 1567/1567 = 100.00%
        """
        h, w = mask.shape[:2]
        row = (mask > 0).sum(axis=1).astype(np.float32)
        if row.max() <= 0:
            return []

        # --- 局部自适应阈值 ---
        # 每行的基准 = 附近 row_win 行窗口内的最大亮像素数。
        # 孤立小牌 -> 基准就是自己的峰值 -> 阈值自动适配；
        # 手牌/整排行 -> 基准是整行的量 -> 阈值仍然偏严，不会把噪声当牌。
        win = max(3, int(self._row_win(h)) | 1)
        local_max = cv2.dilate(row.reshape(1, -1), np.ones((1, win), np.uint8))[0]
        thr = np.maximum(2.0, local_max * self.row_frac)
        on = row >= thr

        core: list[tuple[int, int]] = []
        i = 0
        while i < h:
            if on[i]:
                j = i
                while j < h and on[j]:
                    j += 1
                if j - i >= self.min_h:
                    core.append((i, j))
                i = j
            else:
                i += 1

        # ---- 沿列范围生长，补回被截断的部分（D-024）----
        rows: list[tuple[int, int]] = []
        for (y0, y1) in core:
            span = np.where((mask[y0:y1] > 0).any(axis=0))[0]
            if len(span) == 0:
                rows.append((y0, y1))
                continue
            x_lo = int(span[0])
            x_hi = int(span[-1]) + 1
            limit = (y1 - y0) * self.grow_ratio

            # 向下生长
            yb = y1
            while yb < h and (yb - y1) < limit:
                if (mask[yb, x_lo:x_hi] > 0).any():
                    yb += 1
                else:
                    break
            # 向上生长
            yt = y0
            while yt > 0 and (y0 - yt) < limit:
                if (mask[yt - 1, x_lo:x_hi] > 0).any():
                    yt -= 1
                else:
                    break
            rows.append((yt, yb))
        return rows

    def _split_row(
        self, mask: np.ndarray, y0: int, y1: int
    ) -> list[tuple[int, int, int, int]]:
        """在一行内按"整列暗"找牌缝并切分。"""
        band = mask[y0:y1]
        h, w = band.shape[:2]
        if h < self.min_h:
            return []

        # 先把行带**裁到有内容的两端**（D-018）。
        #   否则牌河左侧的大片背景会形成一整段连续暗列，
        #   取中点就得到一个落在空白处的假切点，把牌并成一大块。
        cols = (band > 0).any(axis=0)
        idx = np.where(cols)[0]
        if len(idx) == 0:
            return []
        x_lo, x_hi = int(idx[0]), int(idx[-1]) + 1
        band = band[:, x_lo:x_hi]
        w = band.shape[1]

        # 每列的暗像素数（相对于行高）
        dark = (band == 0).sum(axis=0)
        gap = dark >= (h - self.gap_dark)

        # 找出连续暗列段 -> 每段中点为切点
        cuts = _run_midpoints(gap)
        # 合并过近的切点（一张牌被内部暗列切成两半）
        cuts = merge_close_cuts(cuts, max(2, int(h * TILE_ASPECT * 0.5)))
        bounds = [0] + cuts + [w]

        out: list[tuple[int, int, int, int]] = []
        for i in range(len(bounds) - 1):
            x0, x1 = bounds[i], bounds[i + 1]
            seg_w = x1 - x0
            if seg_w < self.min_w:
                continue
            seg = band[:, x0:x1]
            if seg.sum() < 30:
                continue
            ys = np.where((seg > 0).any(axis=1))[0]
            if len(ys) == 0:
                continue
            sy0, sy1 = int(ys.min()), int(ys.max()) + 1
            bh = sy1 - sy0
            bw = seg_w
            ar = bw / max(1, bh)
            if ar < 0.20 or ar > self.max_aspect:
                # 太宽：可能是多张牌粘在一起，再按 DP 切一次
                for b in self._split_wide(seg, x_lo + x0, y0 + sy0):
                    out.append(b)
                continue
            out.append((x_lo + x0, y0 + sy0, bw, bh))
        return out

    def _split_wide(
        self, seg: np.ndarray, ox: int, oy: int
    ) -> list[tuple[int, int, int, int]]:
        """对过宽的段做二次切分（DP）。"""
        h, w = seg.shape[:2]
        if w / max(1, h) <= self.max_aspect:
            return [(ox, oy, w, h)]

        col = (seg > 0).sum(axis=0).astype(np.float32)
        target_w = h * TILE_ASPECT
        lo = max(1, int((w * 0.75) / target_w))
        hi = min(24, max(lo, int((w * 1.25) / target_w) + 1))

        best_bounds: list[int] | None = None
        best_score = -1e18
        for n in range(lo, hi + 1):
            bounds = self._dp_split(col, n, target_w)
            if len(bounds) < 2:
                continue
            score = self._split_score(col, bounds, target_w)
            if score > best_score:
                best_score = score
                best_bounds = bounds
        if best_bounds is None:
            return []

        out = []
        for i in range(len(best_bounds) - 1):
            x0, x1 = best_bounds[i], best_bounds[i + 1]
            if x1 - x0 < self.min_w:
                continue
            piece = seg[:, x0:x1]
            ys = np.where((piece > 0).any(axis=1))[0]
            if len(ys) == 0:
                continue
            out.append((ox + x0, oy + int(ys.min()), x1 - x0, int(ys.max()) - int(ys.min()) + 1))
        return out

    def _split_score(self, col: np.ndarray, bounds: list[int], target_w: float) -> float:
        score = 0.0
        for i in range(len(bounds) - 1):
            score -= abs((bounds[i + 1] - bounds[i]) - target_w) / max(1.0, target_w)
        cmax = max(1.0, float(col.max()))
        for b in bounds[1:-1]:
            score += col[b] / cmax
        return score

    def _dp_split(self, col: np.ndarray, n: int, target_w: float) -> list[int]:
        """把列投影切成 n 段，最大化"切在缝上"的收益。

        D-040：**向量化**。原实现是纯 Python 三重循环
        （`for seg` × `for j` × `for i`），在 4K 全屏上要 **70 秒/帧**，
        直播时根本没法用。

        改成 numpy 滑动窗口最大值：
            转移是 `max_{i in [j-max_w, j-min_w]} (prev[i] + cost[i])`，
            窗口**宽度固定**（`L = max_w - min_w + 1`），所以可以用
            `sliding_window_view` 一次算完所有 j 的最优值和 argmax。

        结果与原实现**逐位相同**（用随机列投影做了等价性回归测试）。
        """
        W = len(col)
        if n <= 1 or W < n * self.min_w:
            return [0, W]

        min_w = self.min_w
        max_w = max(min_w * 2, int(target_w * 1.8))
        # 窗口长度固定
        L = max_w - min_w + 1
        if L <= 1:
            return [0, W]

        NEG = -1e18
        prev = np.full(W + 1, NEG, dtype=np.float64)
        prev[0] = 0.0
        parents: list[np.ndarray] = []

        col_f = np.asarray(col, dtype=np.float64)
        cost = -col_f

        for seg in range(1, n + 1):
            cur = np.full(W + 1, NEG, dtype=np.float64)
            par = np.full(W + 1, -1, dtype=np.int64)
            last_row = (seg == n)

            # A = prev + cost（cost 项只在 j<W 且非最后一行的全部 j 上成立）
            A = prev[:-1] + cost          # 长度 W，对应 i = 0..W-1
            valid = prev[:-1] > NEG / 2

            # ---- 滑动窗口最大（窗口 = A[k-L+1 .. k]）----
            if L <= W:
                win = np.lib.stride_tricks.sliding_window_view(A, L)  # (W-L+1, L)
                sw_max = win.max(axis=1)                # k = L-1 .. W-1
                # 存**窗口内偏移 m**，绝对下标 = k + m（k 因查询而变，
                # 不能在这里就把 L-1 加进去 —— 那样得到的是窗口内偏移而非绝对下标）
                sw_off = win.argmax(axis=1)
            else:
                sw_max = np.empty(0)
                sw_off = np.empty(0, dtype=np.int64)

            # 边界：j < max_w 时 lo 被夹到 0 -> 是**前缀最大值**
            pref_max = np.maximum.accumulate(np.where(valid, A, NEG))
            pref_arg = np.zeros(W, dtype=np.int64)
            best_v = NEG
            best_i = -1
            for i in range(W):
                if valid[i] and A[i] > best_v:
                    best_v = A[i]
                    best_i = i
                pref_arg[i] = best_i

            j_start = seg * min_w
            for j in range(j_start, W + 1):
                hi = j - min_w
                lo = max(0, j - max_w)
                if hi < lo:
                    continue
                if hi >= W:
                    hi = W - 1
                if last_row and j == W:
                    # 末段末位不加 cost
                    seg_v = prev[lo:hi + 1]
                    if seg_v.size == 0 or np.all(seg_v <= NEG / 2):
                        continue
                    bi = int(np.argmax(seg_v))
                    cur[j] = float(seg_v[bi])
                    par[j] = lo + bi
                    continue

                if hi >= L - 1:
                    k = hi - (L - 1)      # 滑动窗口视图里的下标
                    v = float(sw_max[k])
                    # 绝对下标 = 窗口起点 + 窗口内偏移
                    bi = int(sw_off[k]) + (hi - (L - 1))
                else:
                    v = float(pref_max[hi])
                    bi = int(pref_arg[hi])
                if v <= NEG / 2 or bi < 0:
                    continue
                cur[j] = v
                par[j] = bi

            prev = cur
            parents.append(par)

        if prev[W] <= NEG / 2:
            return [0, W]

        bounds: list[int] = []
        j = W
        for seg in range(n, 0, -1):
            i = int(parents[seg - 1][j])
            if i < 0:
                return [0, W]
            bounds.append(i)
            j = i
        bounds.reverse()
        bounds.append(W)
        return bounds

    # ---------- 公共 ----------
    def _threshold(self, gray: np.ndarray) -> int | None:
        """求"牌身亮像素"的阈值。

        D-033：不能用纯 Otsu。
            雀魂牌桌背景**不一定是深色** —— PM 的自定义皮肤/新桌布是
            中灰（约 80~130），Otsu 会把阈值定在 129，
            于是**整个背景都算"亮"**，行投影失效，
            检测器把整帧当成一行 -> 一张牌都检不出。

        新做法：取**亮尾分位数**。
            牌面是最亮的一小撮（米白/白）。
            取 P98 亮度再打个折，就落在"牌面 vs 背景"之间。
            对深色桌布和灰色桌布都成立。
        """
        # --- 候选 1：亮尾分位数 ---
        p98 = int(np.percentile(gray, 98))
        thr_p = max(self.white_lo, int(p98 * 0.86))

        # --- 候选 2：Otsu（老逻辑）---
        otsu, _ = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        thr_o = max(self.white_lo, int(otsu * 0.85))

        # 选**更高**的那个：宁可阈值偏高（少认背景），也不要偏低（整帧变牌）
        thr = max(thr_p, thr_o)
        if (gray > thr).sum() < 100:
            return None
        return thr


def _run_midpoints(flags: np.ndarray) -> list[int]:
    """把布尔数组里的连续 True 段，每段取中点，返回切点列表。

    D-019：暗列段如果**很宽**（> `wide_limit`），说明那里本来就是空白/间隙，
    不是牌缝。此时应按"段的两端"切，而不是取中点 ——
    否则一段 300px 的空白会在正中间产生一个假切点，
    把左右两边的牌并成一个超宽的块。

    例：牌河右侧一整片背景（x=773..1160）被当成"暗列段"，
    中点 966 会把一张牌切成两半。
    """
    cuts: list[int] = []
    n = len(flags)
    i = 0
    wide_limit = 4
    while i < n:
        if flags[i]:
            j = i
            while j < n and flags[j]:
                j += 1
            if (j - i) > wide_limit:
                # 宽暗段 = 空白区。段的两端都是真实的牌边界，
                # 在 i-1 和 j 处切（保留左边的牌、去掉右边空白）。
                cuts.append(i - 1 if i > 0 else i)
                if j < n:
                    cuts.append(j)
            else:
                cuts.append((i + j - 1) // 2)
            i = j
        else:
            i += 1
    return cuts


def merge_close_cuts(cuts: list[int], min_gap: int) -> list[int]:
    """合并距离过近的切点（同一张牌被切两半的情况）。

    一张牌内部可能有一条 1px 的暗列（比如牌面上有贯穿的深色笔画，
    或者渲染时牌面被分成两半）。这会产生两个相距很近的切点，
    把一张牌切成两片。合并它们即可。

    `min_gap` 大于等于牌宽的一半时，两片才是不同的牌。
    """
    if not cuts:
        return []
    cuts = sorted(cuts)
    out = [cuts[0]]
    for c in cuts[1:]:
        if c - out[-1] < min_gap:
            # 取中点，保留对称性
            out[-1] = (out[-1] + c) // 2
        else:
            out.append(c)
    return out


def _bright_runs(bright: np.ndarray) -> list[tuple[int, int]]:
    """返回布尔数组里连续 True 段的 [start, end) 区间。"""
    runs: list[tuple[int, int]] = []
    n = len(bright)
    i = 0
    while i < n:
        if bright[i]:
            j = i
            while j < n and bright[j]:
                j += 1
            runs.append((i, j))
            i = j
        else:
            i += 1
    return runs


def sort_boxes_grid(boxes: list[tuple[int, int, int, int]]) -> list[tuple[int, int, int, int]]:
    """把框排成阅读顺序：先上后下（行），行内先左后右。"""
    if not boxes:
        return []
    items = [(b[0] + b[2] / 2.0, b[1] + b[3] / 2.0, b) for b in boxes]
    items.sort(key=lambda t: t[1])

    rows: list[list[tuple]] = [[items[0]]]
    for it in items[1:]:
        prev = rows[-1]
        row_y = sum(p[1] for p in prev) / len(prev)
        tol = max(6.0, max(p[2][3] for p in prev) * 0.55)
        if abs(it[1] - row_y) > tol:
            rows.append([it])
        else:
            prev.append(it)

    out: list[tuple[int, int, int, int]] = []
    for r in rows:
        r.sort(key=lambda t: t[0])
        out.extend(t[2] for t in r)
    return out
