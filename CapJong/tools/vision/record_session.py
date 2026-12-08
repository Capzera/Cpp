"""对局全程录制器 —— **你只管打，它负责把该记的都记下来**。

用途（PM 演示用）
    PM 会从大厅 -> 好友对战 -> 添加电脑 -> 进对局，打完东四局后退回大厅。
    本脚本全程守着客户端窗口，把**每一个有信息量的画面**都抓下来并标注。

架构决策（D-040：**识别必须离线化**）
    实测：4K 整帧做牌面定位要 **70 秒/帧**
    （`TileDetector.detect()` 在全屏行带上跑 DP 切分，纯 Python 三重循环）。
    若直播时同步识别，**每一次打牌都会被漏掉** —— 录制就废了。

    所以拆成两层：
      * **直播层**（本脚本）：抓帧 -> 变化检测 -> 存帧 -> 轻量场景分类。
        只做「快」的事，保证**一帧不丢**。
      * **离线层**（`tools/analyze_session.py`）：对存下来的帧做牌面识别、
        副露/牌河 ROI 标定、事件回放。PM 睡觉时我在服务器侧慢慢跑。

    直播层做的三件事，都必须够快：
      1. **变化检测**（64x36 灰度哈希，15ms）—— 只有画面**真的变了**才存盘。
         牌桌画面是离散的：打一张牌 -> 变一次；不动 -> 哈希不变 -> 不存。
      2. **场景分类**（特效覆盖度 50ms + OCR 关键词）
      3. **存帧**（JPEG q92，20ms/帧 4K，比 PNG 快 10 倍且小 5 倍）

    OCR 在**独立线程**里跑（WinRT OCR 要 2.1 秒，绝不能挡住抓帧）。

产出
    D:\\CapJongData\\captures\\session\\<时间戳>\\
        frames\\      原始帧（JPEG @4K 原生分辨率）
        events.jsonl 每个事件一行（场景切换 / 画面变化 / OCR 命中）
        timeline.json 汇总

用法
    python tools\\vision\\record_session.py --hours 8 --label pm_night
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import queue
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                "runtime"))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from scene import SceneTracker, classify, effect_ratio  # noqa: E402

ROOT = r"D:\CapJongData\captures\session"
JPEG_QUALITY = 90

# ---- 按场景的存帧速率（帧/秒）与缩放 ----
# D-041：**场景自适应**存帧。
#   背景：大厅有持续动画，每帧都不同；4K JPEG 约 1.6MB。
#   若全程 2fps 存 4K，9 小时 = 104GB，磁盘必爆。
#   但真正有价值的画面（牌桌/演出/结算）只占整局的 ~10% 时间。
#   所以：大厅/房间用**低速率 + 降分辨率**，牌桌/演出用**高速率 + 原生分辨率**。
SAVE_PLAN = {
    # 场景: (帧/秒, 存图宽度)
    "table":     (3.0, 3840),   # 牌桌 —— 最重要，原生分辨率，高采样率
    "riichi":    (4.0, 3840),   # 立直演出 —— 转瞬即逝，多存
    "agari":     (4.0, 3840),   # 和牌演出
    "ryukyoku":  (4.0, 3840),   # 流局
    "effect":    (4.0, 3840),   # 其它特效
    "settle":    (3.0, 3840),   # 结算
    "inter":     (3.0, 3840),   # 场间
    "room":      (0.3, 1920),   # 好友对战房间
    "lobby":     (0.2, 1920),   # 大厅
    "unknown":   (0.5, 1920),   # 认不出
}
DEFAULT_PLAN = (1.0, 1920)


def _fingerprint(img: np.ndarray) -> np.ndarray:
    """画面指纹 —— 128x72 灰度。

    D-040 的遗留：曾用于判断「画面是否变化」。
    D-044 发现它**看不见单张牌**（全局差 0.162），已改用 `_block_max`。
    这里保留仅为兼容旧调用。
    """
    return cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (128, 72),
                      interpolation=cv2.INTER_AREA).astype(np.int16)


# ---- 块级差异参数（D-044）----
# 块尺寸（原生像素）。4K 下一张牌 76x220 -> 覆盖约 5x14 个块，足够显著。
BLOCK_SIZE = 16
# 块内差值阈值（灰阶）
BLOCK_DIFF = 60
# 需要多少个块变化才算「画面变了」
#   实测大厅动画：79~199 块（噪声，靠场景速率限流挡掉）
#   实测单张牌：  5~24 块（**必须能抓到**，否则漏掉每一次打牌）
#   -> 取 3：宁可多触发（多存帧），不可漏触发（漏打牌）。
#   真正的节流靠 SAVE_PLAN 的场景速率，不靠这个阈值。
BLOCK_MIN_COUNT = 3


def _block_max(img: np.ndarray) -> np.ndarray:
    """把画面压成「16x16 块内的灰度最大值」矩阵。

    为什么用 MAX 而不是均值
        一张牌只占 4K 画面的 0.1%。压到块级后：
          * 均值：这一块大部分是背景，牌带来的变化被稀释 -> 看不见
          * 最大值：牌是**亮**的（米白），块内最大值直接跳上去 -> 看得见

        实测（4K 牌桌帧，仅新增一张 76x220 的牌）：
          全局 128x72 平均差 = 0.162   （完全看不见）
          16x16 块内最大值差 = 125      （清清楚楚）
    """
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.int16)
    h, w = g.shape[:2]
    bs = BLOCK_SIZE
    h2, w2 = (h // bs) * bs, (w // bs) * bs
    if h2 == 0 or w2 == 0:
        return np.zeros((1, 1), dtype=np.int16)
    g = g[:h2, :w2]
    return g.reshape(h2 // bs, bs, w2 // bs, bs).max(axis=(1, 3))


class OcrWorker(threading.Thread):
    """OCR 后台线程。

    WinRT OCR 一帧要 2.1 秒，放在主循环里会让抓帧停顿 2 秒 —— 打牌瞬间必丢。
    所以独立线程 + 最新帧优先（丢旧帧，只处理**当前**最新的那张）。

    「丢旧帧」在这里是正确的：OCR 只是用来**判场景**（大厅/立直/流局），
    旧一帧的 OCR 结果对判定当前场景毫无价值。
    """

    def __init__(self, ocr_fn, interval: float = 1.5):
        super().__init__(daemon=True)
        self.ocr_fn = ocr_fn
        self.interval = interval
        self._q: queue.Queue = queue.Queue(maxsize=4)
        self._stop = threading.Event()
        self.result: list[str] = []
        self.lock = threading.Lock()
        self.n_done = 0
        self.version = 0          # OCR 结果版本号

    def submit(self, img: np.ndarray):
        try:
            self._q.put_nowait(img)
        except queue.Full:
            pass          # 队列满 = 还有旧的没处理，丢掉更旧的

    def run(self):
        while not self._stop.is_set():
            try:
                img = self._q.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                height, width = img.shape[:2]
                if width > 1280:
                    img = cv2.resize(img, (1280, round(height * 1280 / width)))
                ws = self.ocr_fn(img)
                texts = [w.get("text", "") for w in ws]
                with self.lock:
                    self.result = texts
                    self.n_done += 1
                    self.version += 1
            except Exception:
                pass

    def get(self) -> tuple[list[str], int]:
        """返回 (最新 OCR 文字, 版本号)。"""
        with self.lock:
            return list(self.result), self.version

    def stop(self):
        self._stop.set()


class SessionRecorder:
    """对局全程录制器（直播层）。"""

    def __init__(self, out_dir: str):
        self.out_dir = out_dir
        self.frames_dir = os.path.join(out_dir, "frames")
        os.makedirs(self.frames_dir, exist_ok=True)
        self.events_path = os.path.join(out_dir, "events.jsonl")
        self.timeline_path = os.path.join(out_dir, "timeline.json")
        self.frames_index_path = os.path.join(out_dir, "frames.jsonl")
        self.timeline: list[dict] = []
        self.n_events = 0
        self.n_frames = 0
        self.n_saved = 0
        self.t0 = time.time()
        self.prev_fp = None
        self.prev_bmax = None
        self.last_save_t = 0.0
        self.tracker = SceneTracker()
        self.prev_scene = ""
        self.ocr_hit_log: list[str] = []

    # ---------- 落盘 ----------
    def _log_event(self, ev: dict):
        self.timeline.append(ev)
        self.n_events += 1
        with open(self.events_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")

    def _save_frame(self, img: np.ndarray, tag: str,
                    width: int = 0) -> str:
        name = f"{time.time():.3f}_{tag}.jpg".replace(".", "_", 1)
        p = os.path.join(self.frames_dir, name)
        if width and width < img.shape[1]:
            h = int(img.shape[0] * width / img.shape[1])
            out = cv2.resize(img, (width, h), interpolation=cv2.INTER_AREA)
        else:
            out = img
        cv2.imwrite(p, out, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
        self.n_saved += 1
        with open(self.frames_index_path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"file": name, "t": round(time.time() - self.t0, 2),
                                "scene": tag, "w": int(out.shape[1])},
                               ensure_ascii=False) + "\n")
        return name

    # ---------- 主循环 ----------
    def run(self, hours: float, use_ocr: bool = True):
        from capture import WindowCapture
        from window_source import build_source

        src = build_source("steam", None)
        target = src.find()
        if target is None:
            print("[ERROR] 没找到雀魂窗口")
            return 1
        print(f"[INFO] 目标: {target.title}  客户区 {target.client_size}")
        print(f"[INFO] 输出: {self.out_dir}")
        print(f"[INFO] 时长上限 {hours} 小时")

        cap = WindowCapture()
        cap.start()

        ocr_worker = None
        if use_ocr:
            try:
                from grab_window import ocr_lines
                ocr_worker = OcrWorker(ocr_lines, interval=1.5)
                ocr_worker.start()
                print("[INFO] OCR 后台线程就绪")
            except Exception as e:
                print(f"[WARN] OCR 不可用: {e}")

        t_end = time.time() + hours * 3600
        n_grab = 0
        last_ocr_submit = 0.0
        last_ocr_ver = 0
        last_effect = -1.0
        in_table_hint = False
        ocr_seen: set[str] = set()

        try:
            while time.time() < t_end:
                f = cap.grab(target)
                if f is None:
                    time.sleep(0.2)
                    continue
                img = f.image[:, :, ::-1].copy()
                n_grab += 1
                now = time.time()
                self.n_frames += 1

                # ---- 1. 特效覆盖度（演出检测）----
                eff = effect_ratio(img)
                eff_changed = abs(eff - last_effect) > 0.03
                if eff_changed:
                    last_effect = eff

                # ---- 2. 变化检测 ----
                # D-044：**牌桌不能靠「全局差异」判断有没有打牌**。
                #   实测：在牌桌帧上**只新增一张牌**（76x220，4K 原生），
                #   128x72 全局平均差只有 **0.162** —— 远低于任何阈值。
                #   原因：一张牌只占 4K 画面的 0.1%，缩小 30 倍后基本被抹平。
                #   若沿用全局阈值，**每一次打牌都会被漏掉**（这正是要录的东西）。
                #
                #   改用**双策略**：
                #     a) 牌桌场景 -> **固定速率连续采样**（不依赖差异检测）。
                #        桌面上一次完整操作（摸牌->切牌->打牌）约 2~4 秒，
                #        2fps 采样足够覆盖，且绝不漏。
                #     b) 非牌桌场景 -> 用**块级差异**（能看见大厅动画），
                #        配合场景速率限流。
                #
                #   块级差异用「16x16 块内最大值」而不是均值：
                #   均值会被大面积平坦背景稀释；块内最大值能保住「一小块变了」。
                if self.prev_bmax is None:
                    bmax = _block_max(img)
                    self.prev_bmax = bmax
                    changed = True
                    last_diff = 999.0
                else:
                    bmax = _block_max(img)
                    bd = np.abs(bmax - self.prev_bmax)
                    changed = bool((bd > BLOCK_DIFF).sum() >= BLOCK_MIN_COUNT)
                    last_diff = float(bd.max())
                    if changed:
                        self.prev_bmax = bmax
                last_bmax = bmax

                # ---- 3. OCR 提交（后台线程，不阻塞）----
                if ocr_worker is not None and now - last_ocr_submit > 1.5:
                    ocr_worker.submit(img)
                    last_ocr_submit = now

                # ---- 4. 场景分类（**只在 OCR 有新结果时重判**）----
                # 为什么不能每帧重判：抓帧 ~4fps，OCR ~0.7fps。
                # 每帧都拿「最新的 OCR 文字」重新判 -> 同一份 OCR 结果被反复
                # 用来判，会在 lobby/unknown 之间来回抖（实测每 7 秒抖一次）。
                # 正确做法：**OCR 结果变了才重新判场景**，其余时间沿用上次结论。
                ocr_texts, ocr_ver = (ocr_worker.get() if ocr_worker is not None
                                      else ([], 0))
                if ocr_worker is None or ocr_ver != last_ocr_ver:
                    last_ocr_ver = ocr_ver
                    info = classify(img, ocr_texts=ocr_texts,
                                    in_table_hint=in_table_hint)
                    scene = self.tracker.update(info, now - self.t0)
                    info.scene = scene
                else:
                    scene = self.tracker.current
                    info = classify(img, ocr_texts=ocr_texts,
                                    in_table_hint=in_table_hint)
                    info.scene = scene

                # ---- 5. 存帧（场景自适应速率 + 分辨率）----
                # **牌桌特殊处理**（D-044）：牌桌**不依赖差异检测**，
                # 直接按固定速率连续采样。
                #   原因：单张牌的全局差异只有 0.162，差异检测根本看不见。
                #   而牌桌恰恰是**最不能漏**的场景（每一次打牌都是我们要的数据）。
                #   代价可以接受：牌桌 2fps × 1.6MB ≈ 3.2MB/秒 ≈ 200MB/局，
                #   整夜几十局也才几个 GB。
                #
                # 非牌桌场景：用块级差异触发 + 场景速率限流。
                fps, width = SAVE_PLAN.get(scene, DEFAULT_PLAN)
                min_gap = 1.0 / max(0.05, fps)
                # 场景刚切换时**强制存一张**：
                # 大厅的速率只有 0.2fps（5 秒一帧），若按速率限流，
                # 「大厅 -> 房间 -> 牌桌」的过渡会被延迟最多 5 秒，
                # 牌桌的第一帧就丢了 —— 那正是最关键的一帧。
                forced = (scene != self.prev_scene)
                gap_ok = (now - self.last_save_t) >= min_gap
                is_table = scene in ("table", "riichi", "agari", "ryukyoku",
                                     "effect", "settle", "inter")
                want = (gap_ok and (is_table or changed or eff_changed)) or forced
                if want:
                    self.last_save_t = now
                    tag = scene
                    fname = self._save_frame(img, tag, width)
                    self._log_event({
                        "t": round(now - self.t0, 2),
                        "kind": "frame",
                        "file": fname,
                        "scene": scene,
                        "effect": round(eff, 4),
                        "diff": round(last_diff, 2),
                        "evidence": info.evidence[:4],
                    })

                # ---- 6. 场景切换事件 ----
                if scene != self.prev_scene:
                    ev = {
                        "t": round(now - self.t0, 2),
                        "kind": "scene",
                        "from": self.prev_scene,
                        "to": scene,
                        "file": fname if changed or eff_changed else "",
                        "evidence": info.evidence[:5],
                        "ocr": ocr_texts[:14],
                    }
                    self._log_event(ev)
                    print(f"[{ev['t']:>9.1f}s] 场景 {self.prev_scene or '(初)'} "
                          f"-> {scene}   特效{eff:.1%}  抓{n_grab}", flush=True)
                    self.prev_scene = scene
                    if scene == "table":
                        in_table_hint = True
                    elif scene in ("lobby", "room"):
                        in_table_hint = False

                # ---- 7. OCR 关键词首次命中（立直/流局/和牌…）----
                for kw in ("立直", "流局", "荒牌", "和了", "自摸", "荣和",
                           "东一局", "东二局", "东三局", "东四局", "南一局",
                           "连庄", "连风", "过庄"):
                    if kw in ocr_texts and kw not in ocr_seen:
                        ocr_seen.add(kw)
                        self._log_event({
                            "t": round(now - self.t0, 2),
                            "kind": "ocr",
                            "keyword": kw,
                            "scene": scene,
                            "all": ocr_texts[:20],
                        })
                        print(f"[{now - self.t0:>9.1f}s] **命中关键词「{kw}」** "
                              f"场景={scene}", flush=True)

                # 别空转太快
                time.sleep(0.05)
        except KeyboardInterrupt:
            print("\n[INFO] 中断")
        finally:
            if ocr_worker is not None:
                ocr_worker.stop()
            cap.stop()
            self._write_summary()

        print(f"[INFO] 抓帧 {n_grab}，存图 {self.n_saved}，事件 {self.n_events}")
        print(f"[INFO] 输出: {self.out_dir}")
        return 0

    def _write_summary(self):
        scenes: dict[str, int] = {}
        for e in self.timeline:
            if e.get("kind") == "scene":
                scenes[e["to"]] = scenes.get(e["to"], 0) + 1
        summary = {
            "duration_sec": round(time.time() - self.t0, 1),
            "frames_grabbed": self.n_frames,
            "frames_saved": self.n_saved,
            "events": self.n_events,
            "scene_switches": scenes,
            "timeline": self.timeline,
        }
        with open(self.timeline_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=2.0)
    ap.add_argument("--label", default="session")
    ap.add_argument("--no-ocr", action="store_true")
    a = ap.parse_args()

    stamp = time.strftime("%Y%m%d_%H%M%S")
    out = os.path.join(ROOT, f"{stamp}_{a.label}")
    os.makedirs(out, exist_ok=True)
    rec = SessionRecorder(out)
    try:
        return rec.run(a.hours, use_ocr=not a.no_ocr)
    except KeyboardInterrupt:
        return 1


if __name__ == "__main__":
    sys.exit(main())
