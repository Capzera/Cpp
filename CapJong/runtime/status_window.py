"""**状态浮窗** —— 常驻右下角，显示助手是否活着、收到多少帧、当前建议（D-139）。

**为什么需要**
    之前只有「覆盖层」一个出口，而覆盖层**只在有牌局数据时才画东西**。
    → 出问题时屏幕上**完全空白**，用户无法区分：
      * 工具没启动
      * 工具启动了但没收到流量
      * 收到流量但识别失败
    → 加一个**始终可见**的浮窗，把内部状态直接说出来。

**零依赖**：只用标准库 `tkinter`。

**用法**
    ```python
    from status_window import StatusWindow
    w = StatusWindow()
    w.update_status(frames=123, connected=True, message="切 1s")
    ```
"""
from __future__ import annotations

import re
import tkinter as tk
from tkinter import font as tkfont


class StatusWindow:
    """右下角常驻状态浮窗（无边框、置顶、可拖动）。"""

    BG = "#101418"
    FG = "#e6edf3"
    OK = "#3fb950"
    WARN = "#d29922"
    ERR = "#f85149"

    def __init__(self, title: str = "CapJong", x: int | None = None,
                 y: int | None = None, width: int = 260):
        self.root = tk.Tk()
        self.root.title(title)
        self.root.overrideredirect(True)          # 无边框
        self.root.attributes("-topmost", True)     # 置顶
        self.root.configure(bg=self.BG)

        # 尺寸与位置（默认右下角）
        self.width = width
        self.height = 150
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        px = x if x is not None else sw - width - 24
        py = y if y is not None else sh - self.height - 24
        self.root.geometry(f"{width}x{self.height}+{px}+{py}")

        # 字体（等宽，中文可用）
        try:
            self.f_title = tkfont.Font(family="Consolas", size=10, weight="bold")
            self.f_body = tkfont.Font(family="Consolas", size=9)
            self.f_big = tkfont.Font(family="Consolas", size=11, weight="bold")
        except tk.TclError:
            self.f_title = self.f_body = self.f_big = None

        # ---- 内容 ----
        self.lbl_title = tk.Label(self.root, text=title, bg=self.BG,
                                  fg=self.FG, anchor="w", font=self.f_title)
        self.lbl_title.pack(fill="x", padx=8, pady=(6, 0))

        self.lbl_state = tk.Label(self.root, text="● 等待连接", bg=self.BG,
                                  fg=self.WARN, anchor="w", font=self.f_big)
        self.lbl_state.pack(fill="x", padx=8)

        self.lbl_detail = tk.Label(self.root, text="第?名 | 局况未知", bg=self.BG,
                                   fg=self.FG, anchor="w", font=self.f_body)
        self.lbl_detail.pack(fill="x", padx=8)

        self.lbl_advice = tk.Label(self.root, text="—", bg=self.BG,
                                   fg=self.OK, anchor="w", font=self.f_big)
        self.lbl_advice.pack(fill="x", padx=8, pady=(2, 0))

        self.lbl_log = tk.Label(self.root, text="", bg=self.BG, fg="#8b949e",
                                anchor="w", font=self.f_body, justify="left")
        self.lbl_log.pack(fill="x", padx=8, pady=(2, 4))

        self.lbl_wait = tk.Label(self.root, text='', bg=self.BG, fg=self.FG,
                                 anchor='w', justify='left', font=self.f_body,
                                 wraplength=width-16)
        self.lbl_wait.pack(fill='x', padx=8, pady=(0, 6))

        # 让窗口**立刻显示出来**（不调 mainloop，靠 update() 驱动）
        try:
            self.root.update_idletasks()
            self.root.update()
        except tk.TclError:
            pass

        # 拖动
        self._drag = None
        for w in (self.lbl_title, self.lbl_state, self.lbl_detail,
                  self.lbl_advice, self.lbl_log):
            w.bind("<ButtonPress-1>", self._on_press)
            w.bind("<B1-Motion>", self._on_drag)
        self.root.bind("<ButtonPress-1>", self._on_press)
        self.root.bind("<B1-Motion>", self._on_drag)
        # 右键关闭
        self.root.bind("<Button-3>", lambda e: self.close())
        # ESC 关闭
        self.root.bind("<Escape>", lambda e: self.close())

        # ---- 关闭按钮（D-144）----
        # 无边框窗口没有系统标题栏，必须自己画一个关闭按钮，
        # 否则用户只能「右键」或「结束进程」。
        self.btn_close = tk.Label(self.root, text="✕", bg=self.BG,
                                  fg="#8b949e", font=self.f_body,
                                  cursor="hand2")
        self.btn_close.place(relx=1.0, x=-6, y=6, anchor="ne")
        self.btn_close.bind("<Button-1>", lambda e: self.close())
        self.btn_close.bind("<Enter>",
                            lambda e: self.btn_close.config(fg="#f85149"))
        self.btn_close.bind("<Leave>",
                            lambda e: self.btn_close.config(fg="#8b949e"))

    # ---------------------------------------------------------- 拖动
    def _on_press(self, event):
        self._drag = (event.x_root, event.y_root,
                      self.root.winfo_x(), self.root.winfo_y())

    def _on_drag(self, event):
        if not self._drag:
            return
        dx = event.x_root - self._drag[0]
        dy = event.y_root - self._drag[1]
        self.root.geometry(f"+{self._drag[2] + dx}+{self._drag[3] + dy}")

    # ---------------------------------------------------------- 更新
    def update_status(self, frames: int = 0, decisions: int = 0,
                      connected: bool = False, advice: str = "",
                      detail: str = "", log: str = "",
                      rank: int | None = None, round_name: str = "",
                      rank_tied: bool = False, wait_detail: str | None = None):
        """刷新浮窗；旧调用参数保留，缺少局况时明确显示未知。"""
        if connected:
            self.lbl_state.config(text="● 已连接", fg=self.OK)
        elif frames > 0:
            self.lbl_state.config(text="● 收到数据", fg=self.WARN)
        else:
            self.lbl_state.config(text="● 等待流量", fg=self.ERR)

        rank_text = f"{rank}位" if rank else "?位"
        self.lbl_detail.config(text=f"{rank_text} | {round_name or '局况未知'}"
                                      + (f" | {detail}" if detail else ""))
        labels = {'pass': '跳过', 'chi': '吃', 'pon': '碰',
                  'kan': '杠', 'kang': '杠', 'ankan': '杠', 'kakan': '杠',
                  'daiminkan': '杠', 'ron': '和', 'tsumo': '自摸',
                  'riichi': '立直', 'reach': '立直', 'ryukyoku': '流局',
                  'hora': '和', 'win': '和', 'discard': '切牌', 'none': '等待操作'}
        advice = re.sub(r'\b[a-z]+\b',
                        lambda match: labels.get(match[0], match[0]), advice)
        self.lbl_advice.config(text=advice or "—")
        if log:
            self.lbl_log.config(text=log)
        if wait_detail is not None:
            self.lbl_wait.config(text=wait_detail)
            self.root.update_idletasks()
            height = max(150, self.root.winfo_reqheight())
            if height != self.height:
                self.height = height
                self.root.geometry(f'{self.width}x{height}')
        self.pump()

    # ---------------------------------------------------------- 生命周期
    def pump(self):
        """处理 GUI 事件。

        **D-144：必须用 `update()`，不能用 `update_idletasks()`**
            `update_idletasks()` **只重绘、不处理事件**，
            所以点击标题栏的关闭按钮**永远没反应**，
            Windows 判定为「未响应」-> 用户只能去结束进程。

            `update()` 才会真正跑事件循环（点击、拖动、关闭）。

        **注意**：tkinter 不是线程安全的，
        所以这个窗口必须在**主线程**里创建和 pump。
        """
        try:
            self.root.update()
        except tk.TclError:
            pass

    def close(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    w = StatusWindow()
    import time
    n = 0
    while True:
        n += 1
        w.update_status(frames=n * 3, decisions=n,
                        connected=n > 5,
                        advice=f"切 1s (p=0.49)" if n > 5 else "",
                        log="演示模式")
        time.sleep(0.5)
