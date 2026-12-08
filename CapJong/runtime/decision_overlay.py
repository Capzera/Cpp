"""决策 -> 覆盖层标记（D-131）。

**职责**
    把 `ai_engine.Decision`（逻辑层：该切哪张牌）
    转成 `overlay.TileMark` / `TextMark`（像素层：画在哪）。

**关键约束**
    * 只画**建议**，不点鼠标（硬性约束 §1）
    * 普通五与赤五是不同的可见牌，必须精确映射到对应位置
    * 只画 Top-N，前 N 名用不同颜色标出最优

**只读。**
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hand_layout import HandGeometry, arrow_target  # noqa: E402
from overlay import OverlayScene, TextMark, TileMark  # noqa: E402

#: 名次 -> 颜色（绿最优、黄次之、橙第三）
RANK_COLORS = [
    (0, 230, 120),
    (240, 210, 60),
    (250, 150, 40),
]


def decision_to_scene(decision,
                      hand: list[str],
                      screen_w: int,
                      screen_h: int,
                      geom: HandGeometry | None = None,
                      top_n: int = 3,
                      banner: str = "", drawn: bool = False) -> OverlayScene:
    """把一次决策画成一帧覆盖层。"""
    g = geom or HandGeometry()
    scene = OverlayScene(banner=banner)

    recs = (getattr(decision, "riichi_recommendations", None)
            if getattr(decision, "kind", "") == "riichi"
            else getattr(decision, "recommendations", None)) or []
    used: dict[str, int] = {}   # 每种牌已经画了几个（区分同名牌）

    for rank, r in enumerate(recs[:top_n]):
        name = r.name
        # 引擎用协议名；局面使用 MJAI 名。只转换表示，不合并赤五与普通五。
        from liqi_proto import TILE_TO_ID37, id37_to_tile
        lookup = id37_to_tile(TILE_TO_ID37[name]) if name in TILE_TO_ID37 else name
        prefer = used.get(lookup, 0)
        if drawn and hand and hand[-1] == lookup and prefer == 0:
            prefer = hand.count(lookup) - 1
        used[lookup] = prefer + 1

        box = arrow_target(lookup, hand, g, screen_w, screen_h, prefer, drawn=drawn)
        if box is None:
            continue
        color = RANK_COLORS[min(rank, len(RANK_COLORS) - 1)]
        scene.marks.append(TileMark(box=box, rank=rank + 1,
                                    color=color, label=name))

    # 文字信息：向听数 / 听牌 / 提示
    y = int(screen_h * 0.02)
    info = []
    if getattr(decision, "shanten", None) is not None:
        sh = decision.shanten
        info.append(f"向听 {sh}" if sh > 0 else ("听牌" if sh == 0 else "和了"))
    if getattr(decision, "waits", None):
        info.append("听 " + " ".join(decision.waits))
    if info:
        scene.texts.append(TextMark(x=int(screen_w * 0.5), y=y,
                                    text="  |  ".join(info),
                                    color=(255, 255, 255), size=16, bold=True))

    note = getattr(decision, "note", "")
    actions = getattr(decision, "action_candidates", None) or []
    if actions:
        labels = [a.get("label", a.get("action", "")) for a in actions[:4]]
        note = (note + " | " if note else "") + "候选：" + " / ".join(labels)
    if note:
        scene.texts.append(TextMark(x=int(screen_w * 0.5), y=y + 22,
                                    text=note, color=(255, 220, 120), size=14))

    return scene


def main():
    """自测：造一个假决策，看生成的标记。"""
    from dataclasses import dataclass

    @dataclass
    class R:
        name: str
        q: float = 0.0
        prob: float = 0.0
        is_red: bool = False

    @dataclass
    class D:
        recommendations: list
        shanten: int = 2
        waits: list = None
        note: str = "测试"

    hand = ["7m", "7m", "3p", "3p", "6p", "9p", "1s", "4s", "6s",
            "8s", "8s", "W", "P", "7p"]
    d = D(recommendations=[R("1s"), R("3z"), R("9p")], waits=[])
    s = decision_to_scene(d, hand, 3840, 2160)
    print(f"标记 {len(s.marks)} 个，文字 {len(s.texts)} 段")
    for m in s.marks:
        print(f"  {m.label:4s} rank={m.rank} box={m.box}")
    for t in s.texts:
        print(f"  文本 @({t.x},{t.y}): {t.text}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
