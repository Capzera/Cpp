# CapJong 变更历史 (ChangeLog)

## 2026-12-09 04:39 · PM最终验收通过

- 网页端助手模块完结（PM明确确认）。
- status_window.update_status：英文动作统一中文展示，兼容kan/kang等别名；保持牌名与数值文本。


## 2026-12-09 04:31 · 流局按钮网图依据

- 更新action_buttons布局注释及文档：网图支持流局/立直/跳过等宽底板及排列，无布局数值变更。
- 沿用本轮32项回归结果，待实局验收。

## 2026-12-09 04:29 · PM按钮组合核对（待验收）

- action_buttons.BUTTON_ORDER：流局改最左，保留截图chi叠层。
- test_action_buttons.test_pm_all_27_button_windows：13组舍牌及14组自摸，两种分辨率，检查完整性、次序及边界；抢暗杠复用窗口检查。
- 32项测试通过，未实测组合位置不作通过声明。


## 2026-12-09 04:16 · 按钮不显示与庄家末框修复（待验收）

- browser_overlay.RENDER_JS：ensure不复用旧renderer，先dispose重装，修复旧OCR几何过滤固定按钮框。
- action_buttons.layout_action_buttons：补chi上层、其他候选下层布局。
- assistant/browser_assistant：庄家末槽恢复draw_gap，保留显示排序。
- 31项回归通过，新增旧renderer替换断言及叠层布局检查，实局待验收。


## 2026-12-09 03:56 · 固定比例按钮提示（待验收）

- action_buttons.layout_action_buttons：合法候选合并、固定比例布局、Q/偏好/排名与灰色取消框。
- browser_overlay.update：停用按钮截图/OCR，按canvas同步缩放；框选过期保留，隐藏重复顶部操作句，保留立直弃牌。
- 31项回归通过，包含组合布局与主路径不调用OCR；多按钮实际排列待验收。


## 2026-12-09 03:41 · PM通过后小调整（待验收）

- game_state/proto_adapter/assistant/browser_assistant：庄家开局显示排序与drawn分离，开局不加独立摸牌间隙。
- live_pipeline：局次后显示Y本场；browser_overlay边框3→4px。
- browser_assistant/browser_overlay：传递合法候选Q排序，OCR按钮显示排名/Q/相对偏好；action_buttons新增九种九牌/流局标签。
- 新增庄家起手与多按钮评分回归，更新场况文字断言；实际几何与游戏字体OCR待PM复测。


## 2026-12-09 03:10 · 闪烁整改、状态详情与OCR内存释放（待验收）

- action_buttons：动作白名单过滤discard/none，worker及时清图片引用，WinRT清每轮引用。
- browser_overlay：完整视口采图后本地裁剪，PIL与BytesIO显式关闭，无截图文件。
- live_pipeline：中文宝牌、结算状态、听牌荣和/自摸番数及可见剩余张数，已鸣牌历史去重；自家和牌显示结算番符。
- assistant/status_window：底部新增听牌/和牌详情并随内容增高。
- 23项状态/实时回归通过（含1620录制局面）；闪烁实局与长时内存待验收。


## 2026-12-09 02:48 · 跨场串流与页面闪烁修复（待验收）

- live_pipeline：reset_session重建会话；未知座次缓冲可见动作并逐条回放，每动作同步。
- cdp_client：按序交付帧/重置，认证仅识别方法，游戏WS关闭和大厅房间边界清会话。
- browser_assistant：清除旧决策/场景，渲染线程释放旧OCR资源。
- browser_overlay：body固定隔离层，隐藏溢出，不改游戏父容器布局。
- diagnostics.py（新增）：2MB×5错误日志、最近80个可见动作，输出至D:\CapJongData\logs\assistant.log。
- liqi_proto：恢复响应方法标记、修复operation默认seat=0识别。
- 回归扩展：延迟座次四种情况、顺序会话边界；网页30次覆盖层刷新尺寸稳定。

## 2026-12-09 02:32 · 再次牌河异常诊断

- run_browser.ps1：启动前清理本项目旧助手，现场确认清除两套实例。
- StateBuilder认证：缺身份不回退座次0；新认证清旧座次。
- EventBuffer/LivePipeline：输出具体牌河差异与事件日志。
- 新增认证座次保持测试；13项核心回归通过。唯一新版已连接，现场根因仍待复核，未标通过。


## 2026-12-09 · 牌河生命周期与位次热修

- `LivePipeline.on_ws_message`：明确新局事件重置桥接与旧建议，修复跨对战重复东一局造成旧牌河冲突的路径。
- `LivePipeline.status` / `StatusWindow.update_status`：同分依初始座次判位，显示 1位～4位，无并列。
- 新增连续重复东一局与全员同分轮庄测试；12 项核心、6 项状态回归通过。待实局验收。


## 2026-12-09 · 第二轮体验优化（待验收）

- `hand_layout.py` / `hand_geom.json`：摸牌间隙比例 0.012→0.016，偏移现场待标定。
- `mjai_bridge.py` / `ai_engine.py` / `decision_overlay.py` / `live_pipeline.py`：独立立直后弃牌分支、专用建议字段和框选，保持实时引擎不变。
- `browser_assistant.py` / `tools/run_browser.ps1`：周期刷新几何，传递动作框选请求，显式本地权重路径与失败退出。
- `test_live_regressions.py`：增加立直分支隔离、合法切牌与框选回归，11 项通过；真实模型两例立直切牌通过。
- `browser_overlay.py`：实时 DOM 几何、ResizeObserver / visualViewport / scroll 重绘、坐标宿主原点修正。新增 `action_buttons.py`：系统 Windows OCR 后台识别可见按钮文字、短期有效与缩放失效保护；框住已识别文字，不冒充完整按钮外沿。新增 `tools/test_action_buttons.py`，5 项通过；本机合成中文图 OCR 识别吃 / 碰 / 杠 / 跳过 / 立直通过，实际游戏待验收。
- `status_window.py` / `assistant.py` / `liqi_proto.py` / `live_pipeline.py`：浮窗显示顺位、局名、自家巡目和实际宝牌；新增 `tools/test_status_context.py`，5 项通过。
- 已查询公开权重和数据元信息，未下载；模型升级与防守学习窗口方案同步至计划与风险记录。


## 2026-12-09 · 修复实局状态与框选不一致（待验收）

- `liqi_proto.py`：修复 seat 默认值、合法空动作、副露扣牌、暗杠 / 加杠处理、理牌顺序和摸牌跟踪；异常关闭本局推荐并记录错误。
- `proto_adapter.py`：映射实际庄家与供托、传递摸牌和暗杠 / 加杠类型。
- `live_pipeline.py` / `assistant.py`：桥接失败不推理，清除过时建议，决策绑定手牌快照，对手摸牌仅以未知牌推进引擎。
- `browser_assistant.py` / `decision_overlay.py` / `hand_layout.py`：读取决策快照、字牌 / 赤五精确映射、摸牌独立间隙和浮点步长，补充动作文本展示。
- 新增 `tools/test_live_regressions.py`：零座位、碰牌扣除、对手弃牌操作、37 种牌名、精确向听、框选与同名摸牌副本、录制流回归。
- 新增 `runtime/shanten.py`：无外部依赖的普通型 / 七对子 / 国士精确向听计算，覆盖 14 张牌；修复 `hand_tile_ids` 漏掉 MJAI 字牌与赤五。
- 验证：独立向听与规则引擎在 1417 个待摸牌状态全部一致，真实模型 1620 个状态回归无错误、全流计算 1.89 秒；1620 状态张数守恒；字牌 / 赤五 / 摸牌间隙断言通过；编辑文件 lint 无错误。8 项持久回归通过；1442 个候选标记与快照手牌精确牌名核对通过。统一动作评分已实现：同一 Q 向量比较所有 mask 合法动作、候选排序、特殊动作不再附带弃牌框。9 项测试通过，真实模型弃牌 201 / 跳过 54 / 荣和 6 / 立直 2 / 碰 2，链路错误 0。多杠目标细分评分未实现；实局几何待验收。


## 2026-12-09 · 只读抓包授权与实时动作解码修复

- `.cursorrules`：按 PM 授权允许只读抓包 / CDP WebSocket / 协议解析；禁止向服务器发送假数据，保留可见信息边界与默认关闭点击。
- `runtime/liqi_proto.py`：新增 `decode_live_action`，在 `_parse_notify` 的 ActionPrototype 分支先执行完整长度 / 位置 XOR 再解析 protobuf；恢复 / 回放路径不加 XOR。
- 验证：本地录制的 1703 条动作完整公式解析全部成功；仅循环 9 字节公式在 734 条 len=14 弃牌上全部失败。状态 / MJAI 和实局箭头另行验证。
- 状态重建回归：14 次开局均读到 13 / 14 张自家手牌且 active=True，构建异常 0，最终状态可见边界审计为空。两条摸牌为显式默认值，官方 MessageToDict 输出空字典，与解析器一致；不能以空字典判解码失败。
- 编辑文件 lint 无错误；清理预检项目 1.97 MB，仅有 Python 缓存待清理，随后执行清理脚本。
- 同步项目总览、架构、模块状态、计划、决策、风险；未新增依赖或下载模型。


> 批次倒序。每条：日期 / 批次 / 内容 / 影响。

---

## 2026-12-07 · BATCH-005 · M0 完成 + D-001 权重兼容性验证通过 ★

**这是项目第一个技术里程碑 —— 引擎链路已打通。**

### 成果

**1. D-001 验证通过（项目最大技术风险解除）**
`tools/verify_weights.py` 实测全 PASS：
```
[PASS] import mortal.*
[PASS] torch.load -> config: version=4 conv_channels=192 num_blocks=40
[PASS] load mortal      missing=[] unexpected=[]   (10.79M 参数)
[PASS] load current_dqn missing=[] unexpected=[]   (0.05M 参数)
[PASS] load aux_net     missing=[] unexpected=[]   (dims=[4])
[PASS] 推理: obs(1,1012,34) -> phi(1,1024) -> q(1,46)
[PASS] sm_120 支持: RTX 5080 capability=(12,0) arch_list 含 sm_120
[PASS] 显存: free=15.57GB / total=17.07GB
```
交叉印证：权重 `encoder.net.0.weight=(192,1012,3)` ↔ libriichi `obs_shape(4)=(1012,34)`；
权重 `current_dqn.net.weight=(47,1024)` ↔ `ACTION_SPACE=46`（1+46=47）→ **完全吻合**。

**2. libriichi 自编译成功（Python 3.12 ABI）**
- `cargo build -p libriichi --lib --release` → 10m49s
- 需 `PYO3_PYTHON` 绑定目标 Python，否则链到系统 3.14 报 `DLL load failed`
- 产物名 `riichi.dll` ≠ 模块名 `libriichi` → 须重命名为 `libriichi.pyd`

**3. PyTorch 2.10.0+cu128 装好，RTX 5080 实算通过**
- `cuda.is_available()=True`，`arch_list` 含 `sm_120`
- fp16 4096³ matmul 热跑 **2.05 ms → 67.1 TFLOPS**
- **修正 R-002**：之前"14.5GB 显存被占"是 LoL 在跑，关掉后占用 4.3GB，真实可用 **15.5GB**

**4. 依赖环境**
- `uv` 0.13.13 → Python 3.12.16 → venv `D:\CapJongData\venv`
- `mortal-298k` 权重 124.72 MB + `config.toml` 已下载至 `D:\CapJongData\models\`

**5. Steam 版雀魂客户端已安装**（PM 提供）
- `D:\Program Files\Steam\steamapps\common\MahjongSoul`
- **Unity IL2CPP 客户端**：`Jantama_MahjongSoul.exe` + `UnityPlayer.dll` + `GameAssembly.dll`
- 与网页版（Chromium + Canvas）是**完全不同的渲染栈** → 印证 `WindowSource` 抽象的必要性
- 窗口类名 `UnityWndClass`，首次启动为 158×26 占位窗口，待进对局后复测

**6. 决策落地**
- D-001 ✅ 方案 A（`mortal-298k`）
- D-002 ✅ 纯推理 → BC 微调两段式，不做完整 RL
- D-005 ✅ 雀魂牌谱主用
- D-006 ✅ 做自动点击，但强制 7 项约束（默认关闭/随机延迟/放最后/小号/不挂机/可确认/可熔断）

### 新增文件

| 文件 | 作用 |
|---|---|
| `tools/verify_weights.py` | 权重兼容性一键验证（libriichi 导入 → 模型构造 → load_state_dict → GPU 推理 → 显存） |
| `tools/extract_torch.py` | wheel 快速解压（uv 解压 2.7GB 极慢，Python `zipfile` 快 10 倍） |
| `docs/Decisions/D-001-Explained.md` | D-001 大白话解释（给不懂技术的 PM 看） |

### 踩过的坑（均已写入 Decisions.md D-004）

| # | 坑 | 解法 |
|---|---|---|
| 1 | 不设 `PYO3_PYTHON` → 链到系统 Python 3.14 | 编译前设 `PYO3_PYTHON=D:\CapJongData\venv\Scripts\python.exe` |
| 2 | 产物 `riichi.dll` ≠ 模块名 `libriichi` | 重命名为 `libriichi.pyd` |
| 3 | `mortal/*.py` 扁平导入 + `config.toml` 相对路径 | `sys.path` 加 `mortal` 目录 + `os.chdir()` |
| 4 | `download.pytorch.org` 直连仅 0.79 MB/s | 换阿里云镜像 **13.4 MB/s** |
| 5 | 单线程下 2.7GB 仍需 58 分钟 | **12 分片并行**（curl `-r` range）→ 4.4 MB/s |
| 6 | uv 解压 2.7GB wheel 极慢 | 改用 Python `zipfile.extractall` |
| 7 | 阿里云 pypi 源的 torch 是 `+cpu` 版 | 显式指定 `pytorch-wheels/cu128/` 路径 |

### 文档变更

| 文件 | 变更 |
|---|---|
| `docs/Decisions.md` | D-001 改为"已定 + 验证通过"；D-002/D-005/D-006 落 PM 决策；D-004 补编译记录与 7 个坑 |
| `docs/Plan.md` | M0 标记完成，含全部踩坑清单 |
| `docs/Risks.md` | R-002 修正（真实可用 15.5GB）；R-003 标记已实证解除；新增 R-016（AGPL 义务） |
| `docs/ModuleStatus.md` | M0 → 待验收；记录 3 项待补实测 |

### 影响
无返工风险。M1 所需的引擎侧全部就绪，**可以立即开工**。

---

## 2026-12-07 · BATCH-004 · libriichi / torch 版本考古（决定 M0 关键路径）

**内容**
追查"能不能直接用本机现成资产"，结论对 M0 影响重大：

**发现 1：两个不同版本的 `libriichi.pyd`**
| 路径 | 大小 | 含引擎 | Python ABI |
|---|---|---|---|
| `_internal\libriichi\libriichi.pyd` | 2.77 MB | ✅ 含 `libriichi\src\agent\mortal.rs`（完整 Mortal 推理） | **3.10**（pyo3 0.21.2） |
| `_internal\bot\libriichi.pyd` | 1.80 MB | ❌ 仅规则/牌理/动作生成 | **3.10** |
（两者 SHA256 不同，确认是两个独立构建）

**发现 2：自带 torch 是老版本**
`_internal\torch\lib\` → `torch_python.dll` 内含版本串 **2.2.1 / 2.4.6**
→ **不支持 Blackwell sm_120（RTX 5080）**

**发现 3：`D:\backup\` 下还有一份完整小苏菲副本**（含第二个 `libriichi\libriichi.pyd`，2.77MB）
→ 兜底权重有两份来源，但**都不能绕开 ABI 问题**

**发现 4**：小苏菲日志显示其 MITM 证书**安装失败**（需管理员权限）
→ 从侧面印证「纯图像识别」路线是小苏菲之外可行且更安全的选择

**结论**：**必须自行编译 `libriichi`**（Rust + pyo3 绑定目标 Python 版本），
不能靠复用现成 `.pyd`。这把"编译 libriichi"从可选优化升级为 **M0 硬性关键路径**。

**文档变更**
| 文件 | 变更 |
|---|---|
| `docs/Decisions.md` | D-001 补充实测（两个 pyd 版本差异 + 兜底路径代价被高估）；D-004 补充 ABI 约束表 |
| `docs/Plan.md` | M0 扩为 1 天，加入"权重兼容性验证实验"作为 D-001 成败判定点 |
| `docs/Risks.md` | R-003 补充实测结论与应对 |

**影响**：无代码产出，未下载任何外部资源。M0 的工作内容与验收标准已因此明确。

---

## 2026-12-07 · BATCH-003 · 客户端形态调研 + 双端支持方案

**内容**
- PM 确认：**Steam 版 + 网页版都要支持**；小苏菲是灵感来源，不 fork 不集成
- 逆向小苏菲 v2.0.4 的实际架构（读 `little-suphx.log` 拿到 Playwright 启动参数）：
  - 浏览器 = Edge/Chromium，viewport **1280×720**，`--force-device-scale-factor=1`
  - 用户数据目录 = `_internal\data`（Chromium profile，含 `Default/`、`Preferences`、`Local Storage`）
  - 注入进程名 `jantama_mahjongsoul`，MITM 端口 10999（本项目**不使用**该链路）
  - MITM 证书未安装成功（需管理员），日志中可见 → 佐证「纯图像识别」路线是可行替代
- 实测本机 **无 Steam 版雀魂客户端**（Steam 库 30 个应用无雀魂条目，全盘搜 `jantama*.exe` 无果）
- **验证了窗口枚举方案**：用 Python + `ctypes` 调 `EnumWindows`/`GetClientRect`/`GetWindowThreadProcessId`，
  成功列出 16 个可见窗口及客户区尺寸 → 这是 L1 捕获层的技术底座
- 确认分辨率隐患：主屏 2560×1440，但 NVIDIA 当前输出 3840×2160

**新增文件**
| 文件 | 作用 |
|---|---|
| `tools/list_windows.py` | 列出可见窗口（hwnd/pid/进程名/窗口类名/客户区尺寸/标题），零外部依赖（ctypes + kernel32），支持 `--json` / `--filter` |

**文档变更**
| 文件 | 变更 |
|---|---|
| `docs/Architecture.md` | L1 拆出 `window_source.py` / `scene_state.py`；新增 §4.1 多客户端支持策略与分辨率归一化规则 |
| `docs/Decisions.md` | 新增 D-009（支持哪些客户端）、D-010（与小苏菲的关系） |
| `docs/Plan.md` | M1 扩为 3–4 天，验收拆双端，标注 Steam 阻塞 |
| `docs/Risks.md` | 新增 R-015（Steam 客户端缺失） |
| `docs/ModuleStatus.md` | M1 备注更新；新增 PM-001 待办；记录 PM 已确认项 |

**影响**：无代码产出。M1 的技术路线从"单一客户端"修正为"`WindowSource` 抽象 + 双端实现"，
网页版先行、Steam 版待 PM 安装客户端后补测。

---

## 2026-12-07 · BATCH-002 · 网络链路实测补全

**内容**
- 补做 BATCH-001 中因后台超时未完成的验证：
  - `raw.githubusercontent.com` 超时 → 改用 GitHub API 成功获取 Mortal `environment.yml`（`python=3.12`）与 `docs/src/SUMMARY.md` 目录结构
  - 服务器 `49.232.147.9` → HuggingFace **直连超时**（curl exit 28），确认需走镜像
- **新增实测**（服务器侧）：`hf-mirror.com` 文件 resolve 端点 **200，6.3 MB/s**（96MB 分片 / 16 秒）；`hf-mirror.com` API 端点 **429 限流**；`pypi.org` 200
- 顺带修正 `tools/check_env.ps1` 的 GPU 架构判断：原用字符串比较把 "12.0" 误判为低于 8.0，已改为数值比较并区分 `>= 9.0`（Blackwell，必须 cu128+）

**文档变更**
| 文件 | 变更 |
|---|---|
| `docs/Decisions.md` | D-008 补入网络实测表与操作要点（绕开 API、直连 resolve、退避重试、串行下载） |
| `docs/Risks.md` | 新增 R-013（HF 镜像 API 限流）、R-014（分片下载中断） |
| `tools/check_env.ps1` | 修复 SM 架构字符串比较 bug |

**影响**：无代码产出，无外部依赖安装。数据集获取路径从"推断"升级为"实测可行"，并明确了 429 这个坑的规避方式。

---

## 2026-12-07 · BATCH-001 · 项目立项与规划

**内容**
- 调研环境与资产：读取本机硬件（RTX 5080 / 9950X3D / 64GB）、服务器 `49.232.147.9`（4C/7GB/无 GPU/919GB，SSH 可直连）、已装的 Rust / MSVC / Python / PyTorch 生态
- 调研开源基座：Mortal (AGPL)、mahjong-helper (MIT)、MIA (AGPL, 与需求高度重合)、quehun (Apache-2.0)、TileMind、Akagi v3、Naki、TanyaoDojo、LLM_Mahjong
- 确认关键事实：Mortal 官方不公开权重；RTX 5080 需 cu128+ 的 PyTorch；HF 需走 `hf-mirror.com`；天凤牌谱许可限制；雀魂 ToS 明确禁止外部辅助
- 发现本机已有雀魂客户端封装「小苏菲 v2.0.4」，内含 `libriichi.pyd` 与 3 个 Mortal 格式 `.pth` 模型（**仅本机推理使用，不分发；不使用其 `online_apikey`；不复用其 MITM 网络层**）
- 建立项目骨架与 8 份文档（见下）

**新增文件**
| 文件 | 作用 |
|---|---|
| `.cursorrules` | 项目规则（红线、目录约定、许可约束、协作模式） |
| `docs/ProjectSummary.md` | 项目总览：目标/非目标/环境/架构/已核实事实 |
| `docs/Plan.md` | M0–M6 阶段计划、验收标准、资源估算 |
| `docs/Architecture.md` | 架构分层与数据流 |
| `docs/ModuleStatus.md` | 模块完成度台账 |
| `docs/Decisions.md` | 8 条技术决策（D-001~D-008），4 条待 PM 决策 |
| `docs/Risks.md` | 12 条风险登记 R-001~R-012 |
| `docs/Collaboration.md` | 协作协议（沿用既有项目契约） |
| `docs/ChangeLog.md` | 本文件 |

**影响**：项目立项完成，未产生任何代码，未下载任何外部数据/模型，未修改系统环境。

---

## 2026-12-08 · BATCH-009 · 手牌识别打通（85.7% / 有序 DP 后 92.3%）

**内容**
- 用 PM 提供的默认皮肤手牌真值（`2m 0m 8m 1p 2p 2p 1s 3s 6s 3z 3z 3z 4z | 4z`）
  校准整条手牌识别链路，定位并修掉 8 个连续踩坑（详见 D-036）
- 找到客户端**原生牌面 sprite**：bundle
  `$0qqswzd7h9hn113$roakb@@_4947shzj3s00llnvb` 里 38 个 90×130 sprite
  = 36 张牌面（含 `0m/0p/0s` 赤宝牌）+ `bg`(牌身) + `bg_fu`
- 全量扫描 8411 个 bundle，确认**只有这一个** bundle 含具名牌面 sprite，
  且它是**活动皮肤**（鳥/竹样式）—— 与用户默认皮肤（数字样式）不一致
- 抓取运行中客户端窗口（2560×1440 原生），实现大厅牌面预览条切图

**新增/重写文件**
| 文件 | 作用 |
|---|---|
| `runtime/tile_recognizer.py` | 墨迹形状 IoU 识别器（32×32 归一化，Otsu 取墨迹） |
| `runtime/hand_reader.py` | 手牌读取器（识别 + 有序 DP + 赤宝牌扩展编号） |
| `runtime/hand_order.py` | 重写：扩展编号空间 34/35/36 + 赤宝牌等效排序 |
| `tools/export_game_tiles.py` | 从客户端 bundle 导出 36 张原生牌面模板 |
| `tools/cut_hand_row.py` | 从对局画面切出 13+1 张手牌（行/列投影） |
| `tools/cut_live_tiles.py` | 从运行中客户端切大厅牌面预览条（34 张） |
| `tools/grab_live_tiles.py` | 用 `PrintWindow` 抓运行中客户端窗口原生画面 |
| `tools/test_end_to_end.py` | 端到端回归：切图 -> 识别 -> DP，对照真值 |

**验证结果**
- 单张 IoU top1：12/14 = **85.7%**（改动前 0%）
- 有序 DP 后手牌：12/13 = **92.3%**，摸牌位 1/1 正确
- 唯一失败：`1s`（用户用数字样式索子，客户端 atlas 是活動皮膚「鳥/竹」样式）

**影响**
单张识别链路已可用，剩余问题定位到「皮肤模板不匹配」而非算法。
未修改系统环境，未下载外部数据/模型，未改动客户端文件（只读）。

---

## 2026-12-08 · BATCH-011 · 对局全程录制器 + 实时场景分类（D-040 ~ D-042）

**一句话**
为 PM 的「东四局演示」搭好了全程录制器。
中途挖出并修掉一个**会让录制彻底失效**的性能坑：
4K 整帧牌面定位要 **70 秒/帧** —— 若直播时同步识别，**每一次打牌都会漏掉**。
改成「直播层只存帧、识别全部离线」，并把 DP 切分向量化（68.5s -> 1.75s）。

**架构决策**
| 层 | 职责 | 耗时/帧 |
|---|---|---|
| 直播层（`tools/record_session.py`） | 抓帧 -> 感知变化检测 -> 存帧 -> 场景分类 | < 200ms |
| 离线层（待做 `tools/analyze_session.py`） | 牌面识别、ROI 标定、事件回放 | 任意 |

**改动**
| 文件 | 改动 |
|---|---|
| `runtime/scene.py` | **新增**。场景分类器：`lobby/room/table/riichi/agari/ryukyoku/settle/inter/unknown`；`SceneTracker` 迟滞防抖 |
| `tools/record_session.py` | **新增**。对局全程录制器；OCR 后台线程（不阻塞抓帧）；场景自适应存帧速率/分辨率 |
| `runtime/detector.py` | `_dp_split` **向量化**（numpy 滑动窗口最大值），68.5s -> 1.75s |
| `runtime/ink_classifier.py` | `classify` 改为**矩阵化批量 IoU**（模板堆成矩阵一次算完），1.75s -> **1ms/张** |
| `tools/test_dp_split.py` | **新增**。向量化等价性回归测试（300 组随机用例，逐位比对原实现） |
| D-041 | `runtime/scene.py` + `tools/record_session.py` | 感知差异检测 + 场景自适应存帧速率/分辨率 |
| D-042 | `runtime/scene.py` | `table` / `inter` 关键词拆分（巡目角标属牌桌，非场间） |
| D-043 | `runtime/scene.py` | OCR 关键词强制 >= 2 字；`unknown` 不参与场景竞争 |
| D-044 | `tools/record_session.py` | `_block_max()` 块内最大值差异检测；牌桌固定 3fps 连续采样 |

**实测数据（本地实测，非估计）**
| 项 | 修复前 | 修复后 |
|---|---|---|
| `_dp_split` 3840 列 | 68.5 s/帧 | **1.75 s/帧**（39x） |
| 单张牌分类 | — | **1 ms**（原逐模板 IoU 约 1.7s/张） |
| 大厅场景抖动 | 每 7 秒跳一次 | **稳定**（迟滞 + OCR 同步） |
| 大厅存帧 | 350 MB / 50 秒（整夜 226GB） | **9.9 MB / 50 秒**（整夜约 4GB） |

**踩过的坑（都已记入 D-04x）**
- **D-040** 向量化时 `argmax` 返回的是**窗口内偏移**而非绝对下标 -> 加了 `L-1` 导致切点全错。
  回归测试 300/300 通过后才敢上。
- **D-041** 大厅有**持续动画**，MD5 逐位比较会每帧都变 -> 改用 128x72 灰度**感知差异**（阈值 6.0）。
- **D-042** 「东N局」原被归到 `inter`（场间），导致**整局牌桌存成降分辨率**。已拆开 `table`/`inter` 关键词。
- **D-043** 单字关键词「和」把大厅误判成"和牌演出"；`unknown` 参与竞争导致每 50 秒抖一次。
  改为关键词强制 >= 2 字、`unknown` 不参与竞争。单元测试 8/8。

**影响**
PM 的演示录制随时可用；识别不再阻塞抓帧，**一帧不丢**。

---

## 2026-12-08 · BATCH-012 · D-044 修复「漏掉每一次打牌」的致命缺陷

**一句话**
    在给 PM 发信号前做了一次**合成最小事件验证**，发现全局差异检测
    **看不见单张牌**（全局差 0.162，阈值 6.0）——
    若不修，PM 打完一整局会发现**一帧打牌都没录到**。

**根因**
一张牌只占 4K 画面的 0.1%，缩到 128×72 后基本被抹平。

**改动**
| 文件 | 改动 |
|---|---|
| `tools/record_session.py` | 新增 `_block_max()`（16×16 块内灰度**最大值**）；块差 > 60 且变化块 >= 3 判定为变化 |
| `tools/record_session.py` | 牌桌场景改为**固定 3fps 连续采样**，完全不依赖差异检测 |

**实测**
| 事件 | 全局差 | 块Max差 | 变化块数 |
|---|---|---|---|
| 单张牌（76×220） | **0.162**（漏） | **173** | **16**（抓到） |
| 大厅动画 | 5.3~9.9 | 200+ | 79~199（噪声，靠速率限流挡） |

**教训**
> **阈值不能靠直觉定，必须造「最小可能的真实事件」验证检测器能看见它。**
> 看不见是**特征选错了**，不是阈值没调好。
> （与 D-037「别猜根因，看像素」同源。）

**影响**
这次是**在 PM 开打前**抓到的。修复后录制器才具备「一帧不丢」的能力。

---

## 2026-12-08 · BATCH-010 · 识别率 85.7% -> **100%**（D-037 边框污染修复）

**一句话**
上一批把 `1s` 认不出的原因归为「皮肤不一致」，**是错的**。
真凶是手牌裁剪里那条**环绕四边的牌身 3D 边框**污染了墨迹掩膜。
剔掉边框后，单张 12/14 -> **14/14**，手牌 -> **13/13**。

**改动**
| 文件 | 改动 |
|---|---|
| `runtime/tile_recognizer.py` | 新增 `strip_frame()`；`ink_signature()` 加 `strip` 参数；`TileRecognizer.signature()` 截图侧剔框、模板侧不剔 |
| `tools/export_game_tiles2.py` | 新增：导出**第二套**原生牌面（26x40，含 0m/0p/0s） |
| `tools/eval_templates_ab.py` | 新增：两套模板 A/B 对照评估 |
| `tools/exp_strip_frame.py` / `exp_strip_frame2.py` / `exp_strip_frame3.py` | 新增：剔框策略选型实验（含「模板侧也剔框会掉到 5/14」的教训） |

**验证**
- 单张 IoU top1：**14/14 = 100%**（原 85.7%）
- 有序 DP 后手牌：**13/13 = 100%**（原 92.3%），摸牌 1/1
- 稳定性：band 2..8 全对；top_n 3/6/10/16 × strict True/False 全对
- 两套原生模板（90x130 / 26x40）都 100%

**顺带修掉**
- `tools/cleanup.ps1`：hashtable 目标导致 `Measure-Object` 取不到 `Length`，
  释放量永远显示 0

**影响**
下一批次的「唯一阻塞项 = 需要 PM 进对局采默认皮肤模板」**解除**。

---

## 2026-12-08 · BATCH-006 · 路线切换 + 小苏菲模型接入 + 项目瘦身

**这是项目的第二个转折点 —— 从「自己训 AI」变成「复用现成 AI」。**

### 1. 路线切换：图像识别 → 只读内存（D-051）
- **证伪**：实战 4K 帧手牌识别置信度中位数 **0.34**，61% < 0.4，
  预测塌缩到 `5z` 占 51%。单张测试图的 100% 是假象。
- **反作弊实测**：雀魂 Steam 版进程只加载 **7 个 DLL**（无任何反作弊 DLL），
  `EasyAntiCheat` 字符串 0 处，ACE 服务/驱动均 STOPPED（且是别的游戏留下的）。
- **结论**：走 `ReadProcessMemory` 只读路线。不做 MITM。

### 2. 小苏菲逆向 → 直接复用其模型（D-053 / D-054）
- `suphx.exe` 是 Nuitka onefile，**内部结构完全暴露**
- 提取到 **官方协议 schema `proto/liqi.proto`**（827 消息，158 KB）
- 提取到 **3 个 Mortal 格式预训练模型**
- **编译 Rust `libriichi`**（26.41s），端到端验证通过：
  ```
  ✅ Brain/DQN strict=True 加载零缺失
  ✅ 推理 8.9ms，输出 q_values + shanten
  ```
- **`runtime/ai_engine.py` 现已自动识别两种权重格式**，
  `MortalEngine.best()` 默认加载小苏菲权重（version=3, device=cuda）

### 3. 大教练 BigCoach 逆向（D-059）
- 两版均为 **Enigma Protector** 商业壳，section 名全抹除，IAT 加密
- 11-27 版与 11-13 版**几乎全变**（公共前缀仅 256 B）
- 静态脱壳成本高 → 待 PM 决定攻法

### 4. 内存读取路线（D-052 / D-058）
- 确认 C# 侧只有视觉层，**牌局逻辑全在 Lua**（ToLua）
- `.majset` = 加密的 UnityFS；AES 密钥**不在任何静态文件**
  （已扫 8,300 万窗口 / 340s，全未命中）
- **转向形态特征路线**：`tools/scan_state.py` 用「牌计数表」
  （开局精确等于 `[4]*27 + [1]*7`）定位，不依赖任何字段名

### 5. 项目瘦身（D-060）
| 位置 | 前 | 后 |
|---|---|---|
| `tools\` | 121 文件 | **43 文件** |
| `runtime\` | 41 文件 | **17 文件** |
| `d:\CapJong` | 1.97 MB | **0.77 MB** |

### 验证
- 17/17 核心模块 import 成功
- `tools/verify_suphx_engine.py` → ✅ 模型可用
- `MortalEngine.best()` → ✅ 小苏菲权重，GPU 6.2ms

### 影响
**训练成本从「数周」降到「几分钟」** —— 以后出新版只需替换模型文件 + 重跑验证脚本。

---

## 2026-12-08 · 视觉层可行性终局判定

### 交付物
| 文件 | 作用 | 状态 |
|---|---|---|
| `tools/extract_tiles_hi2.py` | 正确导出 90x130 牌面模板（用 `m_TextureRect` + alpha）| ✅ |
| `runtime/tile_matcher.py` | v7 牌面识别器（alpha 模板 + 饱和度感知 + 牌身隔离）| ✅ 自匹配 36/36 |
| `runtime/tile_detect.py` | 正面朝上牌面检测（局部高通 + 连通域）| ⚠️ 精度受限于雀魂视角 |
| `tools/sweep_tile_faces.py` | 全帧模板扫描，定位「画面里哪里有可读牌面」| ✅ |
| `tools/validate_vision.py` | 视觉层 vs 协议层交叉验证框架 | ✅ |

### 核心结论（D-119）
    雀魂**本方视角**下：
    * 我方手牌 = **背面朝上**（物理不可见）
    * 他家手牌 = **背面朝上**
    * 弃牌/牌河 = ~40px 且严重模糊（细节量低于 UI 图标）
    → **纯视觉取数不可行**，必须走协议侧。

    视觉层重新定位为：交叉校验 + 屏幕坐标映射 + 场景感知。
    → 视觉识别精度**不再是阻塞项**。

### 与此前结论的冲突处理
    D-048（手牌行 y: 0.75~0.96）→ **作废**，实为牌河
    D-093（视觉层为主路径）→ **修正**为协议侧为主路径
    D-100~D-108（多尺度/透视/IoU 系列匹配失败）
      → **部分根因是模板空白（D-114）**，已修正；部分是真分辨率不足

### 遗留
    * `5z`（白牌）无模板 —— 纯白无墨迹，改用「几乎全白」判别
    * 合成 3D 透视牌匹配仍失败 —— 需在有**可读弃牌**的帧上继续调

---

## 2026-12-08 · 实时主路径完成

### 交付
| 模块 | 状态 |
|---|---|
| `runtime/liqi_proto.py` | 🟢 Protobuf 解析（协议权威状态）|
| `runtime/proto_adapter.py` | 🟢 协议 -> 通用局面（含座位映射）|
| `runtime/mjai_bridge.py` | 🟢 MJAI 事件流（含 5 个 rule violation 修复）|
| `runtime/ai_engine.py` | 🟢 Mortal v3 推理（version 参数修复）|
| `runtime/live_pipeline.py` | 🟢 实时流水线 |
| `runtime/hand_layout.py` | 🟢 手牌 -> 屏幕坐标 |
| `runtime/decision_overlay.py` | 🟢 决策 -> 标记 |
| `runtime/assistant.py` | 🟢 **主入口** |
| `runtime/tile_matcher.py` | 🟡 36/36 自匹配；实战受 D-119 限制 |
| `runtime/tile_detect.py` | 🟡 UI 误检已收紧（154 -> 82/帧）|

### 验证数据
    * 参考流量 1411 帧回放：**0 错误**
    * 产出 1397 次决策，建议全为合法手牌
    * 覆盖层箭头已在真实截图上验证

### 下一步
    1. 接真实 MITM 流（`tools/mitm_addon.py` -> `assistant.py`）
    2. 在真实对局中**标定**手牌几何参数（`hand_layout.HandGeometry`）
    3. 攻/守策略切换（按场况）
    4. 鼠标点击（可选模块，默认关闭）

---

## 2026-12-08 · 进程间链路完成

### 新增
| 文件 | 作用 |
|---|---|
| `tools/tcp_bridge.py` | 本地 TCP 中继（零依赖）|
| `runtime/tcp_client.py` | 分帧客户端 |
| `tools/test_e2e_bridge.py` | 端到端联调测试 |
| `tools/run_assistant.ps1` | 一键启动 |

### 验证
    1411/1411 帧、1397 次决策、0 错误、1.9 秒

### 下一步（需要真实对局）
    1. `mitmdump` 实际抓到雀魂流量 -> 助手出箭头
    2. **标定** `hand_layout.HandGeometry` 的四个比例参数
    3. 攻/守策略切换
    4. 鼠标点击（可选，默认关闭）

---

## 2026-12-08 · 手牌几何自动标定完成

### 新增
| 文件 | 作用 |
|---|---|
| `tools/calibrate_hand.py` | 手牌几何自动标定器 |
| `runtime/hand_geom.json` | 标定结果 |

### 验证
    四个参数与手工值（D-109）全部吻合（差 < 0.001）-> 互相印证
    e2e 复测：1411/1411 帧、1397 决策、0 错误

### 待 PM 配合（**唯一必需项**）
    真实对局中跑一次 `mitmdump` + `run_assistant.ps1`，
    确认覆盖层箭头**落在正确的牌上**。

---

## 2026-12-08 · 实战抓包打通（D-139 ~ D-146）

### 新增
| 文件 | 作用 |
|---|---|
| `runtime/status_window.py` | 右下角常驻状态浮窗（零依赖 tkinter）|
| `tools/kill_conn.py` | 强制断开 TCP 连接（需管理员）|
| `tools/inject_guard.py` | 雀魂进程守护 + 自动重注入 |

### 修掉的坑
| # | 症状 | 根因 |
|---|---|---|
| D-139 | 屏幕完全空白，无法判断工具状态 | 缺常驻可见的状态出口 |
| D-142 | 注入后老连接不走代理 | proxinject 只影响新建 socket |
| D-143 | 游戏服被误拦 | 裸 IP 不在域名白名单 |
| D-144 | 浮窗点关闭「未响应」 | `update_idletasks()` 不处理事件 |
| **D-146** | **6 条线路 20 秒全断** | **裸 IP 连接无 SNI -> 证书 CN 不匹配** |

### 关键数据
    雀魂线路：route-1(IP:7201, 明文) + route-2~6(*.maj-soul.com:443/8443, HTTPS)
    游戏 WebSocket 走 route-3 (:8443)
    SNI 改写后证书 CN = *.maj-soul.com ✅

---

## 2026-12-08 �� Ԥ����Դ�ϲ� + ��Ϣ�߽�ӹ̣�D-155 / D-156��

### ����
| �ļ� | ���� |
|---|---|
| `tools/precache_merge.py` | �ϲ� donor profile �� Service Worker ���棨��������д protobuf����֧�� `--dry-run` / `--verify` / `--dump-manifest` |
| `runtime/visible_filter.py` | `VisibleOnlyFilter`���������ڰ������˰��֣�+ `audit_state`������ƣ�|

### �޸�
| �ļ� | ����ʲô |
|---|---|
| `runtime/live_pipeline.py` | ���� `VisibleOnlyFilter`���� `builder.feed` **֮ǰ**���ˣ���`status()` ���� `boundary_violations` / `filter` |

### ����
    Ԥ�ػ��棺141.8 MB -> **1571.9 MB**��+91 ������Ͱ��102 s��
    �����ʣ�ȫ�� **95.3%** / chs_t ���ķ� **96.81%**
    �ֽ�У�飺donor vs ours **23299/23299 ��ȫһ��**
    ����ʱ��֤��ҳ�� `caches.keys()` ���� **93 ���� / 23945 ��Ŀ**��
                ���غ� **424 ����Ӧ���� DiskCache��0 ����**
    ��Ϣ�߽磺1411 ֡ A/B ���� ���� **4** �� `ActionHule.hules[].hand`��
                ����/����/����/�Ƽ���**��ȫһ��**���߽�Υ�� **0**

### ��������
    `D:\CapJongData\resversion.json` ���� ȸ����Դ���嵥��126327 ����
    �������㸲���� / ��������Ԥ��ʲô��

---

## 2026-12-08 �� ������˼�ͷ���ǲ㣨D-157��

### ����
| �ļ� | ���� |
|---|---|
| `runtime/browser_overlay.py` | ҳ���� DOM ���ǲ㣺CSS �����μ�ͷ / �ƿ� / ��� / �ı� / ������Զ����� canvas �����봰���ƶ� |

### �޸�
| �ļ� | ����ʲô |
|---|---|
| `runtime/browser_assistant.py` | ���� `BrowserOverlay`��`render()` �� DOM �㣻�ر� Win32 ���ǲ� |
| `tools/cleanup.ps1` | **�ų�** `captures\edgeprofile`�����򰴡�7 ��ǰ��������ɾ��Ԥ�ػ��� ���� D-157 �¹ʣ�|
| `tools/precache_merge.py` | ����ʱˢ�� mtime��`--keep-mtime` �ɱ���ԭʱ�����|

### �¹����޸�
    `cleanup.ps1` �ġ�����ʱ֡���桹���� mtime ���� `captures\` �� 7 ��ǰ���ļ���
    �� `copytree(copy2)` **���� donor �ľ�ʱ���** �� 1.3 GB Ԥ�ػ��汻��ɾ��
    �� ˫���޸����� cleanup �ų� profile Ŀ¼���� precache_merge ˢ�� mtime��
    �� ���ؽ������飺**23299/23299 �ļ��ֽ�һ��**��91 Ͱ / 1362 MB / ���� 95.3%��

### ��֤
    * ��ͷ���ǲ㣺CDP DOM ��ѯȷ�� 8 Ԫ����λ����ͼ���ۿɼ�����+��ͷ+���
    * ��ѭ����57 WS ֡ / 56 �ξ��� / **�߽�Υ�� 0**
    * ���ƽ��飺14 ������ -> ���� 9p p=0.476���� 5p����С�շ�Ȩ�أ�

---

## 2026-12-08 19:25 �� ������δ��Ӧ���޸���D-159��

### �û�����
    ���ո������ˣ���ҳ�򲻿����������㸡�����ֳ���δ��Ӧ�ˡ���

### ���
    ���ֽ���**�Ѿ�����**�����ǿ�ס������������
    ���� -> Service Worker ����ҳ�� -> `Runtime.evaluate` ��������
    -> ��ѭ��ͬ������ -> tkinter �¼�ѭ��ͣ�� -> Windows �С�δ��Ӧ����

### ����
| �ļ� | ���� |
|---|---|
| �������ļ���| ȫ��Ϊ�����ļ����޸� |

### �޸�
| �ļ� | ����ʲô |
|---|---|
| `runtime/cdp_client.py` | ���� `CDPConnection.alive()` |
| `runtime/browser_overlay.py` | `_eval` ��ʱ 8s->3s + ��������ʧ�ܣ�`ensure()` �ݵȿ����룻���� `conn_alive()` |
| `runtime/browser_assistant.py` | **��Ⱦ�Ƶ���̨�߳�**����ѭ���쳣���ף����� `_reconnect()` / `_health_check()` / `refresh_status()` �����ϱ� |
| `runtime/assistant.py` | `refresh_status()` ע�Ͳ��佡����˵�� |
| `runtime/status_window.py` | �߶� 132 -> 150�����ɽ����У�|

### �ع���֤��ȫ��ʵ�⣩
| �� | ��� |
|---|---|
| �Ͽ� CDP �� `_eval` | **0.000s** ���أ�ԭ 8s ������|
| ģ��ҳ�����غ�����ע�� | `ensure -> True` |
| **ҳ�����߳̿��� 8 ��** | ���� `Responding=True` ȫ�̱��֣�CPU �������� |
| �����ָ� | ���� 2560x1440 ��ȷ |
| ������ʾ | �����ǲ�: 2560x1440 | δ�յ�Э��֡�����ؿ��Ծ֣���|

### ��ѵ
    **GUI �̲߳��������������� IO**����Ⱦ����ź�̨�̡߳�

---

## 2026-12-08 19:35 �� ���ھ��������D-160��

### ����
    D-159 �޸�����β��鷢�֣�����**����**��ҳ�渲�ǲ�ȴ����
    ������ / �ȴ������ж������� ��һ�ֵľ���û�������

### ����
    * `last_decision` �Ӳ�����գ�`on_frame` ֻ���²��壩
    * `round_active` ֻ������ʱ�� False��**����/�������ֶ�û��**

### �޸�
| �ļ� | ����ʲô |
|---|---|
| `runtime/liqi_proto.py` | `_ev_ActionHule` / `_ev_ActionNoTile` �� `round_active = False` |
| `runtime/assistant.py` | `on_frame()` ���ֽ��������¾��� -> �� `last_decision` / `last_scene` |
| `runtime/browser_assistant.py` | `render()` ����δ���� -> ��ո��ǲ� |

### �ع����
| ���� | ��� |
|---|---|
| A ���ֽ����� + �¾��� | ? ���� |
| B ���ֽ����� + ���� None | ? **����**�����ֻغϼ�ͷ����ʧ��|
| C �����ѽ��� | ? **���** |
| D �����ѽ��� + �¾��� | ? ���� |

### ʵ��
    �����󸲸ǲ���Ԫ�� **0 ��**��ԭ���� 2 ����

---

## 2026-12-08 19:50 �� ���������޸���D-161��

### ����
    D-160 �޸�����β��飺�����︲�ǲ�**����ʾ**������ / �ȴ������ж�����

### �Ų飨ʵ֤�����£�
| ���� | �۲� | ���� |
|---|---|---|
| �ֶ� `textContent=''` | `2->0`��0.5s ���ֱ� 2 | �����Ч����**���д��** |
| ������־����� | `�����ǲ� (kind=none shanten=0 note='�ȴ������ж�')` | **�����Լ��ڻ�** |
| �ټ�״̬��� | `active=True my_hand=[] my_seat=-1` | **ì��**���������λ������ |
| �����ܵ����� | `round_active=False` | ����=**��֡ʱ��** |

### ����
    **ȸ����������Լ�Ҳ�ᷢ `ActionNewRound` / `ActionDealTile`**������Ԥ����������
    ��״̬�����ɡ��Ծֿ�ʼ��-> `round_active=True`��
    �����������**������**��� `shanten=0` -> �������ơ���

### �޸�
| �ļ� | ����ʲô |
|---|---|
| `runtime/liqi_proto.py` | `_ev_ActionNewRound`��`round_active = bool(tiles)`�������Ʋ�����Ծ֣�|
| `runtime/browser_assistant.py` | `in_game = ��λ��Ч �� ���Ʒǿ� �� ���ּ���`��������˫���գ�|
| `runtime/browser_overlay.py` | `update()` ���� bool + ʧ�ܼ��������� `UPDATE_JS_ATOMIC`��payload ԭ�Ӵ��룬���پ� DOM ��ת��|

### �ع����
| �� | ��� |
|---|---|
| ���� ActionNewRound���� tiles��| `round_active=False` ? |
| ��Ծ� ActionNewRound��13 �ţ�| `round_active=True`���������� 0 ? |
| `in_game` 5 ���� | ȫ ? |
| ����ʵ�� | `kids=0`����־�ޡ������ǲ㡹? |

### ��ѵ
    **Э��״̬λ �� ҵ��״̬��** �жϡ��ڴ��ơ�Ҫ��ҵ�񲻱�������λ+���ƣ���

---

## 2026-12-08 22:30 �� D-169 ~ D-179 ��������غɽ��빥��

### �������ߣ�9 ����
| �ļ� | ���� |
|---|---|
| `tools/game_schema.py` | �� Edge ������ȡ��ϷȨ�� schema��protobufjs JSON�� |
| `tools/try_game_schema.py` | �� 2026 �� schema ֱ�ӽ� payload |
| `tools/try_all_game_messages.py` | �����Ϸȫ�� 1206 �� message �������� |
| `tools/payload_fingerprint.py` | λ��ָ�Ʒ���������λ/����λ�� |
| `tools/align_compare.py` | �ο����� vs ��������� ��λ�ö��� |
| `tools/test_key_vs_step.py` | K �� step �Ĺ�ϵ���� |
| `tools/test_layout_h4.py` | ���顸�ֶβ����Ƿ�仯�� |
| `tools/solve_from_ref.py` | �ɲο����ķ��� K |
| `tools/solve_xor*.py` | ����Լ���µ� XOR ��Կ��⣨4 ���汾�� |

### �������ݣ��� `D:\CapJongData\memdump\`��
- `liqi_game.json` �� ��Ϸ 2026 ������ schema��270KB��lq �� 1006 message��
- `liqi_v0.11.{172,184,188,205}.w.json` �� ���汾 schema
- `cache_f4a883cb92f31223_0.bin` �� �ͻ��� luabyte �鵵���� Lua �ֽ��룩
- `game_proto_schema.json`

### ����ժҪ
- �غ� = **���� protobuf XOR ������Կ��**���ṹ��������֤�ݳ�֣�
- K **�� (�¼�, ����) ����**����ȫ�̶ֹ����Ǵ� step ����
- ���ų���ѹ�� / base64 / ���ֽڱ任 / ���ֽ� XOR / λ�任 / ��λ���滻�� /
  ȫ���� pb �� / ��Ϸ 2026 ��ȫ�� 1206 �� message
- **��һ���� PM �İ�**������ v0.11.215 �� liqi.json��270KB ������Դ��

### ��ĿĿ¼
2.0 MB������ 200MB��Զ�������ƣ�


## 2026-12-09 项目整理与桌面启动交付（待 PM 验收）

- 项目名称统一为 CapJong，迁移至 `D:\Program\Cpp\CapJong`，使用父目录现有 Git 仓库；外部模型、Python 环境与专用浏览器缓存仍位于 `D:\CapJongData`。
- 清除项目内测试、实验与废弃协议/MITM/内存方案工具；保留当前浏览器助手和 Steam 屏幕识别相关模块，将识别维护工具集中到 `tools/vision/`。保留代码的依赖关系经过静态检查。
- `tools/desktop_launcher.py` 管理专用浏览器及助手生命周期，使用现有 `captures/edgeprofile`，浏览器/游戏页连续三次检测不到即退出助手。`tools/CapJongLauncher.cs` 提供防重复启动及错误对话框；`tools/build_launcher.ps1` 用系统 C# 编译器构建 `release/CapJong.exe`。
- 双击 `release/CapJong.exe` 启动。它是本机启动器，需要完整源码及现有 Python/模型环境，不是可跨机器直接分发的独立 AI 安装包。日志位于 `D:\CapJongData\logs`，构建无需新增第三方依赖。关闭对应浏览器/雀魂页面会退出助手。
- 本地验证：Python 依赖检查、EXE 编译、离线模拟关闭浏览器后退出助手。未在活动场进行实战验证，PM 尚未验收。
- 风险：只读 CDP 及手动切牌不能证明合规，也不能保证不被检测。当前实现读取页面 WebSocket 并注入提示 DOM；未发现此路径主动发送伪造对局数据。页面可见 DOM 改动，服务器/页面具体检测机制未知，不给出封号概率。刻意乱切不构成安全保证。
- 国服相关补充：[雀魂官方站](https://www.maj-soul.com/index.html) 可检索对局违规处理公告，明确会处罚非法第三方软件；[开发组赛事公告的新浪转载](https://www.sina.cn/news/detail/5361168341532828.html) 明文禁止 AI 辅助。赛事条款不可直接等同于所有普通活动场条款，但也不能推导出活动场允许 AI。
- 官方依据：[日服官方不正行为公告](https://mahjongsoul.com/news/24) 明确禁止让进行中对局获利的外部工具，并说明可能停用账号；[国际服条款](https://mahjongsoul.yo-star.com/terms_of_service) D(xiii) 禁止未经授权的作弊/第三方干预软件。上述来源适用各自运营区，国服活动场最终以游戏内规则及运营方解释为准，不能将活动场视为豁免。
