"""**D-152 · Chrome DevTools Protocol (CDP) 客户端**（纯标准库）。

**为什么换方案**
    原生客户端走 SOCKS5 注入，客户端自己做 DNS，
    于是：
    * `Host` 头是裸 IP -> 上游 `410 Gone`（D-151）
    * TLS 没有 SNI -> 证书 CN 退化成 IP -> 客户端拒（D-147）
    * CDN 轮换 IP 有死节点 -> 20 秒超时（D-148/D-150）

    浏览器方案（仿小苏菲）则完全绕开：
    **Playwright/CDP 直接从页面里拿到 WebSocket 帧，
    完全不需要 MITM、不需要证书、不需要 SNI 改写。**

**本模块做什么**
    1. 通过 `--remote-debugging-port` 连上 Edge/Chrome 的 CDP；
    2. 订阅 `Network.webSocketCreated` / `Network.webSocketFrameReceived`；
    3. 把**服务端下发的帧**原样吐给调用方（喂 `LiqiParser`）。

**零外部依赖**：WebSocket 握手 + 帧解析全部手写（stdlib only）。

**参考**
    * CDP: https://chromedevtools.github.io/devtools-protocol/
    * RFC 6455 WebSocket
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import socket
import struct
import threading
import time
import urllib.request
from typing import Callable, Iterator


# ---------------------------------------------------------------- CDP 连接
class CDPConnection:
    """CDP WebSocket 连接（stdlib 实现的最小 WebSocket 客户端）。

    **只做两件事**：发 JSON 文本帧、收 JSON 文本帧。
    够用即可，不做分片重组以外的花活。
    """

    def __init__(self, ws_url: str, timeout: float = 30.0):
        self.ws_url = ws_url
        self.timeout = timeout
        self.sock: socket.socket | None = None
        self._buf = b""
        self._lock = threading.Lock()
        self._recv_thread: threading.Thread | None = None
        self._running = False
        #: 收到一条 CDP 消息时的回调
        self.on_message: Callable[[dict], None] | None = None
        #: 连接断开时的回调
        self.on_close: Callable[[], None] | None = None

    # -------------------------------------------------- 握手
    def connect(self) -> None:
        # ws://127.0.0.1:9222/devtools/page/<id>
        rest = self.ws_url.split("://", 1)[1]
        hostport, _, path = rest.partition("/")
        host, _, port = hostport.partition(":")
        port = int(port or 80)

        s = socket.create_connection((host, port), timeout=self.timeout)
        s.settimeout(self.timeout)
        self.sock = s

        key = base64.b64encode(os.urandom(16)).decode()
        req = (
            f"GET /{path} HTTP/1.1\r\n"
            f"Host: {hostport}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n"
            "\r\n"
        )
        s.sendall(req.encode())

        # 读 HTTP 响应头
        head = b""
        while b"\r\n\r\n" not in head:
            d = s.recv(4096)
            if not d:
                raise ConnectionError("CDP 握手失败：连接被关闭")
            head += d
        status = head.split(b"\r\n", 1)[0].decode(errors="replace")
        if "101" not in status:
            raise ConnectionError(f"CDP 握手失败：{status}")

        # 校验 Sec-WebSocket-Accept（RFC 6455）
        expected = base64.b64encode(
            hashlib.sha1(
                (key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()
            ).digest()
        ).decode()
        got = ""
        for line in head.decode(errors="replace").split("\r\n"):
            if line.lower().startswith("sec-websocket-accept:"):
                got = line.split(":", 1)[1].strip()
        if got != expected:
            raise ConnectionError("CDP 握手失败：Sec-WebSocket-Accept 不匹配")

        self._running = True
        self._recv_thread = threading.Thread(target=self._recv_loop, daemon=True)
        self._recv_thread.start()

    # -------------------------------------------------- 收发
    def alive(self) -> bool:
        """连接是否还活着。

        **D-159**：断网 / 页面崩溃后，socket 会断，
        但 `sendall` 未必立刻报错（数据进了 OS 缓冲区）。
        → 上层用这个判断**快速失败**，不阻塞主循环。
        """
        return bool(self._running and self.sock is not None)

    def _send_frame(self, opcode: int, payload: bytes) -> None:
        """发一个 WebSocket 帧（客户端必须掩码）。"""
        assert self.sock is not None
        b1 = 0x80 | opcode
        n = len(payload)
        if n < 126:
            hdr = struct.pack("!BB", b1, 0x80 | n)
        elif n < (1 << 16):
            hdr = struct.pack("!BBH", b1, 0x80 | 126, n)
        else:
            hdr = struct.pack("!BBQ", b1, 0x80 | 127, n)
        mask = os.urandom(4)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        with self._lock:
            self.sock.sendall(hdr + mask + masked)

    def send_json(self, obj: dict) -> None:
        self._send_frame(0x1, json.dumps(obj).encode("utf-8"))

    def _recv_exact(self, n: int) -> bytes:
        while len(self._buf) < n:
            d = self.sock.recv(65536)
            if not d:
                raise ConnectionError("CDP 连接被关闭")
            self._buf += d
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def _recv_frame(self) -> tuple[int, bytes]:
        hdr = self._recv_exact(2)
        b1, b2 = hdr[0], hdr[1]
        opcode = b1 & 0x0F
        masked = b2 & 0x80
        ln = b2 & 0x7F
        if ln == 126:
            ln = struct.unpack("!H", self._recv_exact(2))[0]
        elif ln == 127:
            ln = struct.unpack("!Q", self._recv_exact(8))[0]
        mask = self._recv_exact(4) if masked else None
        data = self._recv_exact(ln) if ln else b""
        if mask:
            data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        return opcode, data

    def _recv_loop(self) -> None:
        try:
            while self._running:
                opcode, data = self._recv_frame()
                if opcode == 0x8:      # close
                    break
                if opcode == 0x9:      # ping -> pong
                    self._send_frame(0xA, data)
                    continue
                if opcode == 0xA:      # pong
                    continue
                if opcode in (0x1, 0x2):
                    try:
                        obj = json.loads(data.decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        continue
                    if self.on_message:
                        try:
                            self.on_message(obj)
                        except Exception:  # noqa: BLE001
                            pass
        except Exception:  # noqa: BLE001
            pass
        finally:
            self._running = False
            if self.on_close:
                try:
                    self.on_close()
                except Exception:  # noqa: BLE001
                    pass

    def close(self) -> None:
        self._running = False
        try:
            self._send_frame(0x8, b"")
        except Exception:  # noqa: BLE001
            pass
        try:
            if self.sock:
                self.sock.close()
        except Exception:  # noqa: BLE001
            pass


# ---------------------------------------------------------------- 页面发现
def list_pages(port: int = 9222) -> list[dict]:
    """列出所有可 attach 的页面。"""
    url = f"http://127.0.0.1:{port}/json/list"
    with urllib.request.urlopen(url, timeout=8) as r:
        return json.loads(r.read().decode("utf-8"))


# ---------------------------------------------------------------- 输入模拟
class InputSimulator:
    """通过 CDP 模拟鼠标点击和键盘输入。

    **为什么需要**
    雀魂网页端是 **Unity WebGL**，登录框**画在 canvas 上**，
    DOM 里**没有 `<input>` 元素**（实测 `inputs: []`）。
    → 只能用 CDP 的 `Input.dispatchMouseEvent` / `dispatchKeyEvent`。

    **坐标系**
    CDP 的鼠标坐标是 **CSS 像素**（相对视口左上角），
    与截图的**物理像素**差一个 `devicePixelRatio`（实测 1.5）。
    → 截图坐标要 `/ dpr` 才能喂给 CDP。
    """

    def __init__(self, conn: "CDPConnection"):
        self.conn = conn
        self._id = 1000

    def _send(self, method: str, params: dict) -> None:
        self._id += 1
        self.conn.send_json({"id": self._id, "method": method, "params": params})

    def click(self, x: float, y: float, button: str = "left",
              clicks: int = 1) -> None:
        """在 CSS 坐标 (x, y) 处点击。"""
        import time as _t
        for _ in range(clicks):
            for ev in ("mousePressed", "mouseReleased"):
                self._send("Input.dispatchMouseEvent", {
                    "type": ev,
                    "x": x, "y": y,
                    "button": button,
                    "clickCount": 1,
                    "buttons": 1 if ev == "mousePressed" else 0,
                })
            _t.sleep(0.08)

    def move(self, x: float, y: float) -> None:
        self._send("Input.dispatchMouseEvent", {
            "type": "mouseMoved", "x": x, "y": y, "buttons": 0,
        })

    def type_text(self, text: str, delay: float = 0.05) -> None:
        """逐字符输入。

        **Unity WebGL 的坑（D-154）**
        只发 `keyDown(text=...)` **输入不进** Unity 的输入框
        （实测手机号框仍是空的）。
        Unity 走的是浏览器的**原生文本输入通道**，
        → 必须发 **`rawKeyDown` + `char` + `keyUp`**，
          并且 `rawKeyDown` 要带**正确的 `windowsVirtualKeyCode`**
          （对应字符的 ASCII 码）。
        """
        import time as _t
        for ch in text:
            vk = ord(ch)
            # rawKeyDown：模拟真实按键（带虚拟键码）
            self._send("Input.dispatchKeyEvent", {
                "type": "rawKeyDown",
                "key": ch,
                "text": ch,
                "code": f"Key{ch.upper()}" if ch.isalpha() else
                        (f"Digit{ch}" if ch.isdigit() else "Unidentified"),
                "windowsVirtualKeyCode": vk,
                "nativeVirtualKeyCode": vk,
            })
            # char：把字符送进文本输入通道
            self._send("Input.dispatchKeyEvent", {
                "type": "char", "text": ch, "key": ch,
                "windowsVirtualKeyCode": vk,
                "nativeVirtualKeyCode": vk,
            })
            self._send("Input.dispatchKeyEvent", {
                "type": "keyUp",
                "key": ch,
                "windowsVirtualKeyCode": vk,
                "nativeVirtualKeyCode": vk,
            })
            _t.sleep(delay)

    def press_key(self, key: str, code: str | None = None,
                  vk: int | None = None) -> None:
        """按特殊键（Enter / Tab / Backspace 等）。"""
        params = {"key": key}
        if code:
            params["code"] = code
        if vk:
            params["windowsVirtualKeyCode"] = vk
            params["nativeVirtualKeyCode"] = vk
        self._send("Input.dispatchKeyEvent", {"type": "rawKeyDown", **params})
        self._send("Input.dispatchKeyEvent", {"type": "keyUp", **params})


def find_game_page(port: int = 9222, host_kw: str = "maj-soul") -> dict | None:
    """找到雀魂游戏页（`type == "page"` 且 URL 含关键词）。"""
    try:
        pages = list_pages(port)
    except Exception:  # noqa: BLE001
        return None
    for p in pages:
        if p.get("type") == "page" and host_kw in p.get("url", ""):
            return p
    # 退而求其次：第一个普通页面
    for p in pages:
        if p.get("type") == "page" and not p.get("url", "").startswith("devtools://"):
            return p
    return None


# ---------------------------------------------------------------- 帧收集器
class WebSocketCollector:
    """从 CDP 抓取指定页面的**服务端下行** WebSocket 帧。

    用法：
    ```python
    col = WebSocketCollector()
    col.start(port=9222)
    for payload in col.frames():
        ...
    ```
    """

    def __init__(self) -> None:
        self._frames: list[bytes] = []
        self._events = []
        self._game_ws = None
        self._lock = threading.Lock()
        self._ws_ids: dict[int, str] = {}
        self._conn: CDPConnection | None = None
        self._ready = threading.Event()
        self._msg_id = 0

    # -------------------------------------------------- 生命周期
    def start(self, port: int = 9222, host_kw: str = "maj-soul",
              timeout: float = 20.0) -> bool:
        if self._conn is not None:
            self._conn.close()
            self._conn = None
        page = find_game_page(port, host_kw)
        if not page:
            print("[cdp] 找不到雀魂页面", flush=True)
            return False
        ws_url = page.get("webSocketDebuggerUrl")
        if not ws_url:
            print("[cdp] 页面没有 webSocketDebuggerUrl", flush=True)
            return False

        conn = CDPConnection(ws_url)
        conn.on_message = self._on_cdp_message
        conn.on_close = lambda: self._ready.set()
        try:
            conn.connect()
        except Exception as e:  # noqa: BLE001
            print(f"[cdp] 连接失败: {e}", flush=True)
            return False
        self._conn = conn

        # 订阅 WebSocket 帧
        self._send("Network.enable")
        self._ready.set()
        print(f"[cdp] 已 attach: {page.get('url', '')[:70]}", flush=True)
        return True

    def stop(self) -> None:
        if self._conn:
            self._conn.close()

    def _send(self, method: str, params: dict | None = None) -> None:
        assert self._conn is not None
        self._msg_id += 1
        self._conn.send_json({
            "id": self._msg_id,
            "method": method,
            "params": params or {},
        })

    # -------------------------------------------------- 消息处理
    def _on_cdp_message(self, obj: dict) -> None:
        method = obj.get("method", "")
        params = obj.get("params", {})

        if method == "Network.webSocketCreated":
            info = params.get("url", "") or params.get("request", {}).get("url", "")
            wid = params.get("requestId")
            self._ws_ids[wid] = info
            print(f"[cdp] WS 建立 {wid}: {info[:90]}", flush=True)

        elif method == "Network.webSocketFrameSent":
            response = params.get("response", {})
            if response.get("opcode") != 2:
                return
            try:
                raw = base64.b64decode(response.get("payloadData", ""))
                # Only retain the request method; never retain auth credentials.
                from liqi_proto import _protobuf_fields, _get_field
                name = _get_field(_protobuf_fields(raw[3:]), 1) if raw and raw[0] == 2 else None
                if name == b".lq.FastTest.authGame":
                    with self._lock:
                        self._game_ws = params.get("requestId")
                        self._events.append(("reset", "authGame"))
                elif name in (b".lq.Lobby.fetchRoom", b".lq.Lobby.createRoom",
                              b".lq.Lobby.joinRoom", b".lq.Lobby.leaveRoom"):
                    with self._lock:
                        self._events.append(("reset", "lobby/room"))
            except Exception:
                pass

        elif method == "Network.webSocketFrameReceived":
            # 关键：只有服务端 -> 客户端的帧才是对局数据
            payload = params.get("response", {}).get("payloadData", "")
            if not payload:
                return
            try:
                raw = base64.b64decode(payload)
            except Exception:  # noqa: BLE001
                raw = payload.encode("utf-8", errors="replace")
            from liqi_proto import _protobuf_fields, _get_field
            if raw and raw[0] == 1:
                name = _get_field(_protobuf_fields(raw[1:]), 1)
                if name == b".lq.ActionPrototype":
                    self._game_ws = params.get("requestId")
            with self._lock:
                self._frames.append(raw)
                self._events.append(("frame", raw))
                if len(self._events) > 8192:
                    self._events = [("reset", "queue overflow; waiting for new deal")]
                if len(self._frames) > 4096:
                    del self._frames[:2048]

        elif method == "Network.webSocketClosed":
            wid = params.get("requestId")
            if wid == self._game_ws:
                with self._lock:
                    self._events.append(("reset", "game websocket closed"))
                    self._game_ws = None
            if wid in self._ws_ids:
                print(f"[cdp] WS 关闭 {wid}", flush=True)

    # -------------------------------------------------- 取帧
    def frames(self) -> Iterator[bytes]:
        """产出新的服务端下行帧（阻塞直到有数据）。"""
        idx = 0
        while True:
            with self._lock:
                if idx < len(self._frames):
                    out = self._frames[idx]
                    idx += 1
                    yield out
                    continue
            time.sleep(0.05)

    def drain_events(self):
        """Ordered frames and session boundaries for the live assistant."""
        with self._lock:
            out, self._events = self._events, []
            self._frames.clear()
        return out

    def drain(self) -> list[bytes]:
        """取出并清空当前累积的帧。"""
        with self._lock:
            out = list(self._frames)
            self._frames.clear()
            self._events.clear()
        return out

    @property
    def count(self) -> int:
        with self._lock:
            return len(self._frames)
