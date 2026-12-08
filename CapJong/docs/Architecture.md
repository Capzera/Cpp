# CapJong 技术架构 (Architecture)

> 2026-12-09 04:39：PM验收通过网页端助手。StatusWindow.update_status在展示边界将英文动作token转中文，保留协议/引擎内部动作编码。

> 2026-12-09 04:31：PM补充网图支持流局/立直/跳过等宽底板及排列；沿用固定宽度，不增加识别依赖。网图非本机精确坐标标定。

> 2026-12-09 04:29：核对PM 13组舍牌+14组自摸窗口，补全组合回归；流局调整至下行最左。保留实图chi上层、pon/ron/pass下层，不以外部AI单行顺序覆盖实图。32测试通过，未实测组合位置待验收。

> 2026-12-09 04:16：覆盖层ensure强制dispose旧JS renderer并重建，避免助手重启沿用旧payload过滤逻辑。固定按钮支持chi上层、其他按钮下层（依据PM第四张图）；庄家完整排序保留，最后显示槽恢复draw_gap。31项回归通过，含旧renderer替换断言。

> 2026-12-09 03:56：按PM授权改固定按钮布局；action_buttons.layout_action_buttons按合法Q候选合并按钮，右端跳过锚点及行间距取PM两张1024×576截图估算；browser_overlay.update不调用OCR/截图，按canvas几何缩放，1.5秒过期。无评分取消项灰框；有按钮框时隐藏重复操作文字，立直切牌保留。多按钮顺序/间距待现场验收。

> 2026-12-09 03:41：GameState.opening_deal区分庄家14张配牌显示，adapter排序显示手牌但保留drawn供规则桥使用；开局不应用独立摸牌间隙。动作评分沿用统一Q排序，将合法action_candidates传至OCR框选，每类按钮显示最佳变体分值及全体动作排名。字牌/赤牌映射不合并。

> 2026-12-09 03:10：仅真实动作按钮启动OCR，discard/none不采图；完整视口截图后PIL本地裁剪，避免CDP clip改变渲染表面。图片仅走内存/管道，队列上限1；PIL/BytesIO显式关闭，worker识别后删除图片引用，WinRT finally释放对象。状态新增中文宝牌、结算中、协议听牌番数及可见剩余张数（鸣牌历史去重）。

> 2026-12-09：CDP drain_events 按顺序提供 frame/reset，认证请求仅提取方法名，不保留凭据；游戏WS关闭、authGame、房间大厅请求及空发牌重置会话。LivePipeline 每动作同步 bridge，未知座次缓冲到可见自家操作/摸牌确认后逐条重建。DOM覆盖层 fixed+contain:strict+overflow:hidden 挂body，不修改游戏父容器，不观察父容器尺寸。Diagnostics 保存最近80个过滤后动作，错误日志2MB×5轮转。

> 2026-12-09 02:32：run_browser 启动前清除本项目旧助手，避免共享覆盖层竞争；authGame 缺身份保持已观测座次，不猜0；新认证重识别座次。牌河异常保留检查并记录 actor/old/new/round/event。

> 2026-12-09 修正：新局生命周期以 ActionNewRound 为边界无条件 reset bridge，不能仅用 chang/ju/ben 区分跨对战同名局。位次按 (-score, initial_absolute_seat) 排序，协议固定座位即起始东南西北，ju 只轮转庄家。覆盖此前共享名次方案。

> 2026-12-09 体验优化：桥接保留当前局真实事件日志，`riichi_discard_state()` 在独立 PlayerState 回放并推演 reach，给出立直后合法弃牌建议，不更改实时状态 / 不发送游戏操作。`Decision.riichi_recommendations` 与动作提示一同展示。启动器支持 `--model-path` / `-ModelPath`，指定权重加载失败不静默回退。覆盖层改为读取实时 canvas / 宿主矩形，监听尺寸、滚动、visualViewport 变化重绘；按钮仅用 Windows OCR 识别画面文字，后台限频、1.5 秒过期、缩放失效，不读取 Unity 内存。状态浮窗显示顺位、场局、自家巡目与实际宝牌。防守解释拟采用可见状态规则事实与不确定性推断分层，不把 Q 当概率。

> 2026-12-09 实局修复：状态机遵循 protobuf 默认 seat=0；自家牌按理牌顺序保存并独立跟踪摸牌；副露按 froms 扣除自家消耗牌。桥接不得补造自家摸牌，对手摸牌仅传未知牌以推进巡序。错误时清除建议；渲染绑定决策快照并精确区分字牌表示和赤五。摸牌间隙参数仅在实际摸牌位置生效，数值待现场标定。`ai_engine.build_decision` 在同一次观测、同一 Q 向量中比较所有 mask 合法动作，保留评分排序候选；特殊动作胜出时清除弃牌框。`shanten.py` 对实际手牌计算普通型 / 七对子 / 国士向听数，避免本地 Python 扩展缺少 `real_time_shanten` 时直接展示内部预摸牌向听。

> 2026-12-09 当前边界：PM 允许只读抓包 / CDP WebSocket 观测 / 协议解析，禁止向服务器发送伪造、篡改或重放请求。协议可见字段为主，视觉作备选和交叉校验；保留 VisibleOnlyFilter。实时 ActionPrototype.data 在 protobuf 解析前执行长度 / 位置 XOR，恢复与回放数据不得套用该变换。旧章节与此冲突时，以本条及 `.cursorrules` 为准。

---

## 1. 分层与职责边界

```
┌─────────────────────────────────────────────────────────────────┐
│ L5 表现层  overlay/                                              │
│   overlay_window.py   透明置顶层（PySide6）                       │
│   arrow_renderer.py   三角形箭头 / 序号 / 颜色语义                │
│   hud_panel.py        向听/听牌/和率/危险度/Top-3 建议面板        │
│   action_layer.py     可选：模拟鼠标点击（默认关闭）              │
└─────────────────────────────────────────────────────────────────┘
                              ▲ 建议 / 标注
┌─────────────────────────────────────────────────────────────────┐
│ L4 决策层  engine/                                              │
│   advisor.py          Top-N 切牌候选 + EV 排序 + 置信度           │
│   explain.py          中文理由生成（向听/进张/危险度/攻防）        │
│   scenario.py         攻/守判定（点数、巡目、他家状态）            │
│   inference.py        引擎抽象层（Mortal / 本地权重 / 在线 API）   │
└─────────────────────────────────────────────────────────────────┘
                              ▲ 状态 / 特征
┌─────────────────────────────────────────────────────────────────┐
│ L3 牌理层  mahjong/                                              │
│   state_builder.py    识别结果 → libriichi GameState             │
│   hand_info.py        向听/进张/有效牌/和牌点数（libriichi 计算）   │
│   danger.py           危险度（现物/筋/壁/振听）                   │
│   caller_info.py      他家手切摸切推断（图像信号 → 统计）          │
└─────────────────────────────────────────────────────────────────┘
                              ▲ 画面元素
┌─────────────────────────────────────────────────────────────────┐
│ L2 识别层  vision/                                               │
│   capture.py          窗口捕获（DXGI Desktop Duplication / mss）  │
│   calibrator.py       区域标定（手牌槽/河/宝牌/按钮/信息区）       │
│   tile_detector.py    YOLO(37类) + 模板匹配 双轨                  │
│   river_detector.py   四家牌河（含横置立直牌）                    │
│   meld_detector.py    副露（吃碰杠暗杠）                           │
│   dora_detector.py    宝牌指示牌                                  │
│   ocr.py              局数/巡目/点数/场风自风                     │
│   stabilizer.py       多帧投票 + 状态机（防抖）                   │
└─────────────────────────────────────────────────────────────────┘
                              ▲ 像素
┌─────────────────────────────────────────────────────────────────┐
│ L1 采集层  runtime/                                              │
│   window_finder.py    枚举窗口（ctypes EnumWindows + psutil）    │
│   window_source.py    WindowSource 抽象（Browser/Steam/Manual）   │
│   capture.py          窗口捕获（DXGI Desktop Duplication / mss）  │
│   scene_state.py      页面状态判别（LOBBY/IN_GAME/SETTLEMENT）     │
│   config.py           标定配置 / 阈值 / 开关（不入库）            │
└─────────────────────────────────────────────────────────────────┘
```

**依赖方向严格向下**，L5 可调用 L4，L4 可调用 L3，L3 可调用 L2 的输出结构体，**不得反向依赖**。
Rust 侧（libriichi）通过 `libriichi.pyd` 被 L3 调用，是独立的原生依赖，不参与 Python 分层。

---

## 2. 核心数据流

```
窗口截图 (numpy HxWx3)
  │  capture.py
  ▼
原始帧 + 帧号
  │  stabilizer.py（多帧投票）
  ▼
稳定帧
  │  tile_detector / river_detector / meld_detector / dora_detector / ocr
  ▼
┌──────────────────────────────────────────┐
│ Observation                               │
│  hand: List[Tile]        (含赤宝牌标记)   │
│  river[4]: List[Tile]                     │
│  meld[4]: List[Meld]                     │
│  dora_indicators: List[Tile]              │
│  scores[4]: int                          │
│  round_info: {kyoku, honba, riichi_stick} │
│  seat_info:  {oya, my_seat, honba}       │
│  confidence: {hand, river, meta}          │
└──────────────────────────────────────────┘
  │  state_builder.py
  ▼
libriichi.GameState（部分信息视角）
  │  advisor.py
  ▼
┌──────────────────────────────────────────┐
│ Advice                                    │
│  candidates: [ {tile, ev, rank, reasons} ] │  ← Top-N，N=3 默认
│  stance: "attack" | "defend" | "hold"      │
│  confidence: float                        │
│  warnings: List[str]                      │
└──────────────────────────────────────────┘
  │  arrow_renderer.py / hud_panel.py
  ▼
覆盖层绘制（窗口客户区相对坐标）
```

---

## 3. 关键接口约定

### 3.1 `Observation` 的置信度契约（重要）
- `confidence.hand < 0.98` → **不产出切牌建议**，只显示"识别不可靠"
- 手牌数量 ≠ `3n + 2`（副露计入）→ 拒绝出建议
- `warnings` 非空 → 建议标注"仅供参考"

**设计原则：宁可不给建议，也不给错建议。**

### 3.2 `libriichi` 接入方式
- Rust 侧编译为 `libriichi.pyd`（Windows）/ `libriichi.so`（Linux），Python 侧 `import libriichi`
- L3 只通过 `libriichi` 公开 API 访问牌理，**不自己实现向听/和牌/危险度**
- `libriichi` 的 `state` 特征编码是引擎权重的输入契约 → **libriichi 版本与权重版本必须锁定**（见 Risks R-003）

### 3.3 推理引擎抽象
```python
class InferenceBackend(Protocol):
    def evaluate(self, state: GameState, legal_actions: List[Action]) -> List[float]:
        """返回每个合法动作的 EV（对数效用或放置点，越大越好）"""
```
实现：
- `MortalLocalBackend`：本地权重 + libriichi
- `MortalHttpBackend`：调用 `mjai.ekyu.moe`（需评估隐私与稳定性）
- 决策层只依赖此接口 → 换引擎不改上层

---

## 4. 坐标与标定

- 所有覆盖层绘制坐标 = **目标窗口客户区相对坐标**（左上原点）
- 标定配置记录 `client_size`；运行时若实际客户区尺寸 ≠ 记录值 → **强制重新标定**，不猜
- 每种分辨率 / 缩放比例 / 皮肤 → 独立标定配置，存 `runtime/calib/<profile>.json`
- 识别模型输入统一 resize 到固定尺寸（如 640×640 for YOLO），输出再映射回客户区坐标

### 4.1 多客户端支持策略（2026-12-07 确认：Steam 版 + 网页版都要支持）

实测本机情况：
- **小苏菲 v2.0.4** 用 Playwright 启动 Edge/Chrome，参数含 `--force-device-scale-factor=1`、viewport **1280×720**，
  用户数据目录指向 `_internal\data`（Chromium profile），并带 `--proxy-server=http://127.0.0.1:10999`（MITM）。
- 该 profile 位于 `C:\Users\Administrator\AppData\Local\com.fkc.mahjong-little-suphx\EBWebView` 与
  `_internal\data`（Chromium 风格目录，含 `Default/`、`Local Storage`、`Preferences`）。
- **Steam 版客户端 `jantama_mahjongsoul.exe` 本机未安装**（Steam 库里无雀魂条目）→ Steam 路径的窗口特征需在装好后实测补全。

#### 捕获抽象：`WindowSource`
```
WindowSource
├── BrowserWindowSource     # 网页版：Chromium/Edge 子窗口，client 区 1280×720 起步
├── SteamWindowSource      # Steam 版：独立进程窗口，尺寸待实测
└── ManualWindowSource     # 兜底：用户手动指定 hwnd / 区域
```
三者的差异被**完全隔离在 L1**，L2 以上不感知客户端类型。

#### 识别分辨率策略
| 场景 | 策略 |
|---|---|
| client 区尺寸 == 标定记录尺寸 | 直接用，零重采样（最快、最准） |
| 尺寸不同但同宽高比 | 等比缩放到标定尺寸，**记录 scale 系数**回映射 |
| 宽高比不同（窗口被拉伸） | **拒绝识别**，提示重新标定（防止牌面变形导致误判） |
| client 区 < 标定尺寸 | 不放大（放大无信息增益），改用更高分辨率标定配置 |

#### 页面状态判别（区分"大厅/对局/结算"）
不能只靠"抓到牌"来判断是否在对局。需识别：
- 动作按钮区域（立/碰/杠/和）是否出现
- 牌河区域是否有牌
- 中央信息区（局数/巡目/点数）是否可读
三者组合出 `SceneState ∈ {LOBBY, IN_GAME, SETTLEMENT, UNKNOWN}`。
`IN_GAME` 才允许产出建议。

---

## 5. 线程模型

| 线程 | 职责 | 频率 |
|---|---|---|
| Capture | 窗口捕获 → 环形队列（深度 2，丢旧帧） | 30–60 FPS |
| Vision | 消费队列 → Observation | 按队列 |
| Advisor | Observation → Advice（引擎推理） | 每次局面变化 |
| Overlay | 消费 Advice → 绘制 | 30–60 FPS |

- Overlay 绘制**独立于**识别完成；用 `state_version` 丢弃过期 Advice
- 任何线程异常 → 降级（引擎挂了 → 保留识别 + HUD；识别挂了 → 清空覆盖层）

---

## 6. 存储约定

| 路径 | 内容 | 入库 |
|---|---|---|
| `d:\CapJong\` | 全部源码与文档 | ✔ |
| `D:\CapJongData\venv` | Python 3.12 venv | ✘ |
| `D:\CapJongData\models` | 推理权重 | ✘ |
| `D:\CapJongData\datasets` | 牌谱/训练张量 | ✘ |
| `D:\CapJongData\captures` | 采集截图（TTL 7 天） | ✘ |
| `D:\CapJongData\runs` | 训练输出（保留 best + 最近 3） | ✘ |
| `d:\CapJong\runtime\` | 标定配置、阈值、开关 | ✘（敏感/机器相关） |

---

## 7. 外部依赖清单（引入前需 PM 确认）

| 依赖 | 用途 | 许可 | 体积 |
|---|---|---|---|
| PyTorch 2.10+cu128 | 训练 / 自研模型推理 | BSD-3 | ~3GB |
| onnxruntime-gpu | 生产推理 | MIT | ~200MB |
| opencv-python | 图像处理 | Apache-2.0 | ~60MB |
| PySide6 | 覆盖层 UI | LGPL-3.0 | ~80MB |
| dxcam / mss | 屏幕捕获 | MIT | 小 |
| libriichi (Mortal) | 规则/特征/推理 | **AGPL-3.0** | 编译产物 ~10MB |
| ultralytics (可选) | YOLO 训练 | AGPL-3.0 | ~50MB |

---

## 8. 录制层架构（BATCH-011 新增）

```
                    直播层（PM 演示时运行，< 200ms/帧）
                    ┌──────────────────────────────────────────┐
 雀魂窗口 3840x2160 │  WindowCapture (PrintWindow)            │
   (后台窗口)  ────>│      ↓                                    │
                    │  感知变化检测 (128x72 灰度差, 阈值 6.0)   │
                    │      ↓  变了才继续                     │
                    │  场景分类 (特效覆盖度 50ms)               │
                    │      ↓                                  │
                    │  存帧 (JPEG q90, 场景自适应速率/分辨率)   │
                    │      ↓                                  │
                    │  events.jsonl + frames.jsonl            │
                    └──────────────────────────────────────────┘
                              ↓
                    离线层（PM 睡觉后在服务器侧跑）
                    ┌──────────────────────────────────────────┐
  frames/*.jpg  ───>│  TileLocator (1.75s/帧 @4K)              │
                    │      ↓                                  │
                    │  InkTileClassifier (1ms/张)              │
                    │      ↓                                  │
                    │  ROI 标定 (副露4区/牌河4区/手牌行)      │
                    │      ↓                                  │
                    │  事件回放 -> StateTracker                │
                    └──────────────────────────────────────────┘
```

**为什么必须分两层**
4K 整帧牌面定位实测 **68.5 秒/帧**（`TileDetector.detect()` 的 DP 切分）。
若直播时同步识别，**每一次打牌都会被漏掉**。
向量化后降到 1.75s/帧 —— 仍不适合直播实时，故识别一律离线。

**关键设计点**
| 点 | 做法 | 原因 |
|---|---|---|
| OCR | 独立线程 + 最新帧优先队列 | WinRT OCR 2.1s/帧，阻塞主循环会丢帧 |
| 场景判定 | 绑定 OCR 版本号变化时才重判 | 抓帧 4fps vs OCR 0.7fps，每帧重判会抖 |
| 场景迟滞 | 计数单位是「判定次数」 | 按帧计数 0.75s 就切，太敏感 |
| 变化检测 | 128x72 感知差异，非 MD5 | 大厅持续动画，MD5 每帧都变 |
| 存帧 | 场景自适应 fps + 分辨率 | 大厅降速降分辨率，牌桌原生分辨率 |

---

## 2026-12-08 · 架构修订：协议侧为主路径

### 修订内容
    基于 D-119 实测结论，架构主线调整为：

    ```
    ┌─────────────────────────────────────────────┐
    │  主路径（权威状态）                          │
    │  协议侧 Protobuf 解析 (runtime/liqi_proto.py)│
    │    -> 手牌 / 牌河 / 副露 / 立直 / 点数        │
    └──────────────────┬──────────────────────────┘
                       │  状态 + 牌序
                       v
    ┌─────────────────────────────────────────────┐
    │  AI 引擎 (runtime/ai_engine.py)             │
    │    -> Q 值 / 切牌候选 / 攻守策略              │
    └──────────────────┬──────────────────────────┘
                       │
                       v
    ┌─────────────────────────────────────────────┐
    │  覆盖层 (runtime/overlay.py)                │
    │    -> 屏幕坐标映射 -> 画三角形箭头            │
    └─────────────────────────────────────────────┘

    ┌─────────────────────────────────────────────┐
    │  辅助（视觉层）                              │
    │  runtime/tile_detect.py                      │
    │    -> 交叉校验 / 坐标映射 / 场景感知          │
    │    （不再承担取数职责）                      │
    └─────────────────────────────────────────────┘
    ```

### 关键不变式
    1. **视觉层不作为取数来源** —— 雀魂本方视角牌面不可见（D-119）
    2. **视觉层必须提供屏幕坐标** —— 覆盖层画箭头依赖它
    3. **鼠标点击默认关闭** —— 沿用既定硬性约束

### 待办
    * `runtime/liqi_proto.py` -> `runtime/ai_engine.py` 实时接线
    * `runtime/ai_engine.py` -> `runtime/overlay.py` 决策接线
    * 手牌 13 张的屏幕坐标映射（需在真实对局中校准）

---

## C ���� �� �������ʵ����������D-152 / D-155 / D-156��

```
������������������������������������������������������������������������������������������������������������������������
��  Edge 150  (--remote-debugging-port=9222)                ��
��  --user-data-dir=D:\CapJongData\captures\edgeprofile      ��
��                                                          ��
��  ������������������������������������������������������������������������������������������������������������  ��
��  �� Service Worker CacheStorage  (1.57 GB, 93 Ͱ)      ��  ��
��  ��   v0.11.215.w/lang/base/extendRes/charactor/...    ��  ��
��  ��   v0.10.1.w/audio/sound/...                        ��  ��
��  ��   �� �� tools/precache_merge.py �� donor �ϲ�        ��  ��
��  ��   �� ����/����/Ƥ��/��Ч Ԥ�أ���λ���ٿ�����         ��  ��
��  ������������������������������������������������������������������������������������������������������������  ��
���������������������������������Щ�������������������������������������������������������������������������������������
                �� CDP  Network.webSocketFrameReceived
                v
������������������������������������������������������������������������������������������������������������������������
��  runtime/cdp_client.py     (�� stdlib, ���ⲿ����)        ��
��    WebSocketCollector  ->  base64 ���� -> ԭʼ�ֽ�        ��
���������������������������������Щ�������������������������������������������������������������������������������������
                v
������������������������������������������������������������������������������������������������������������������������
��  runtime/liqi_proto.py     LiqiParser                    ��
��    Protobuf -> ParsedMessage                            ��
���������������������������������Щ�������������������������������������������������������������������������������������
                v
������������������������������������������������������������������������������������������������������������������������
��  runtime/visible_filter.py   �� ��Ϣ�߽�բ�� (D-156)     ��
��    VisibleOnlyFilter.apply(msg)                          ��
��    �� StateBuilder ֮ǰ����һ�С����˰��֡��ֶ�            ��
��    �������ҷ�����/�ƺ�/��¶/����/����/��ֱ/���            ��
��    ���룺HuleInfo.hand / RecordRound.hands / ...        ��
���������������������������������Щ�������������������������������������������������������������������������������������
                v
������������������������������������������������������������������������������������������������������������������������
��  runtime/liqi_proto.py     StateBuilder                  ��
��    -> proto_adapter.to_game_state   ��λ��ӳ�� + ����ת��  ��
��    -> mjai_bridge.LibriichiBridge   MJAI �¼���           ��
��    -> libriichi.PlayerState(0)      ֻά���ҷ�һ��ʵ��      ��
���������������������������������Щ�������������������������������������������������������������������������������������
                v
������������������������������������������������������������������������������������������������������������������������
��  runtime/ai_engine.py   MortalEngine (С�շ�Ȩ��)         ��
��    -> build_decision -> Decision(�Ƽ��� / Qֵ / ����)      ��
���������������������������������Щ�������������������������������������������������������������������������������������
                v
������������������������������������������������������������������������������������������������������������������������
��  runtime/decision_overlay.py -> runtime/overlay.py        ��
��    ��Ļ����ӳ�� -> �������μ�ͷ����괩͸��                ��
������������������������������������������������������������������������������������������������������������������������
```

### �ؼ�����ʽ�����£�
    1. **ֻ���ѿɼ���Ϣ** ���� ��**��������**ǿ�ƣ�D-156����
       `status().boundary_violations` �����
    2. **����Э���/�ͻ���** ���� �������ֻ��ҳ���Լ��� WebSocket
    3. **�����Ĭ�Ϲر�**
    4. **Ԥ�ػ����Ǿ�̬�ʲ�** ���� ������¼̬���ϲ����漰�κ��˺�����

### Steam ��·�ߣ������У�·����������
    ԭ���ͻ��˸��� **Proxifier / Clash TUN + mitmproxy**��ϵͳ��͸����������
    **����** SOCKS5 ע�� ���� �ͻ������õ�������SNI ��Ȼ��ȷ��
    D-143~D-151 �Ĳ���ȫ������Ҫ��
    ץ֡��ڴ� CDP ���� mitmproxy��**Protobuf/MJAI ����������ȫ����**��


## 2026-12-09 项目整理与桌面启动交付（待 PM 验收）

- 项目名称统一为 CapJong，迁移至 `D:\Program\Cpp\CapJong`，使用父目录现有 Git 仓库；外部模型、Python 环境与专用浏览器缓存仍位于 `D:\CapJongData`。
- 清除项目内测试、实验与废弃协议/MITM/内存方案工具；保留当前浏览器助手和 Steam 屏幕识别相关模块，将识别维护工具集中到 `tools/vision/`。保留代码的依赖关系经过静态检查。
- `tools/desktop_launcher.py` 管理专用浏览器及助手生命周期，使用现有 `captures/edgeprofile`，浏览器/游戏页连续三次检测不到即退出助手。`tools/CapJongLauncher.cs` 提供防重复启动及错误对话框；`tools/build_launcher.ps1` 用系统 C# 编译器构建 `release/CapJong.exe`。
- 双击 `release/CapJong.exe` 启动。它是本机启动器，需要完整源码及现有 Python/模型环境，不是可跨机器直接分发的独立 AI 安装包。日志位于 `D:\CapJongData\logs`，构建无需新增第三方依赖。关闭对应浏览器/雀魂页面会退出助手。
- 本地验证：Python 依赖检查、EXE 编译、离线模拟关闭浏览器后退出助手。未在活动场进行实战验证，PM 尚未验收。
- 风险：只读 CDP 及手动切牌不能证明合规，也不能保证不被检测。当前实现读取页面 WebSocket 并注入提示 DOM；未发现此路径主动发送伪造对局数据。页面可见 DOM 改动，服务器/页面具体检测机制未知，不给出封号概率。刻意乱切不构成安全保证。
- 国服相关补充：[雀魂官方站](https://www.maj-soul.com/index.html) 可检索对局违规处理公告，明确会处罚非法第三方软件；[开发组赛事公告的新浪转载](https://www.sina.cn/news/detail/5361168341532828.html) 明文禁止 AI 辅助。赛事条款不可直接等同于所有普通活动场条款，但也不能推导出活动场允许 AI。
- 官方依据：[日服官方不正行为公告](https://mahjongsoul.com/news/24) 明确禁止让进行中对局获利的外部工具，并说明可能停用账号；[国际服条款](https://mahjongsoul.yo-star.com/terms_of_service) D(xiii) 禁止未经授权的作弊/第三方干预软件。上述来源适用各自运营区，国服活动场最终以游戏内规则及运营方解释为准，不能将活动场视为豁免。
