# SmartGround 协作协议 (Collaboration Protocol)

> **定位**：本文件是 SmartGround **跨会话协作契约**的唯一载体 —— 承载「怎么和你（PM）配合」「一个模块怎么算做完」「什么时候该开新对话」「交接怎么写」。
> **分工**：设计理念与视觉语义见 `docs/AnimationAesthetics.md`；技术结构与职责边界见 `docs/Architecture.md`；缺陷与修复历史见 `docs/BugLog.md`；模块完成度与未决问题见 `docs/ModuleStatus.md`；批次变更历史见 `docs/ChangeLog.md`。
> **本文件不重复**上述文档的内容，只规定**协作方式**。

---

## 1. 协作协议 (Collaboration Protocol)

### 1.1 模块制开发 · 单对话单目标

- **一个模块 = 一个新对话。** 不在同一对话里连开两个新模块，避免上下文互相污染。
- **一个对话只有一个目标。** 该对话只服务一个模块（或一批同源改动）。
- 对话可以无限长，但**目标不变**。目标变了 = 该开新对话了。

### 1.2 只有你明确说「通过」才算完成

- **模块完成的唯一判据是 PM（Rodriguez）明确说「通过」。**
- 我**不能**自行判断「已经通过你的预期」。测试全绿、构建成功、文档已更新 —— 这些只是**必要条件**，不是**充分条件**。
- 同理，我**不能**自行宣布某个 Bug「已修复到你会满意」。修完必须交给你验收。
- 因此我不会说「这个模块已经完工」，只会说「已改完，请验收」。

### 1.3 不编造 · 不假设 · 不越界

- **不确定的内容必须问你**，不许编造，不许假设未读文件的内容。
- 引用你的偏好时必须**可追溯**（本对话原文 / BugLog / 代码）。无法追溯的标注「待确认」并问你。
- 不擅自删除未获批准的资产（如 `docs/Batch31_Storyboards.md` —— 它是待审提案，删除前必须问你）。
- 移动 / 删除文件前必须先出**清单**等你确认，不得先斩后奏。

### 1.4 PM 授权模式

- **你是项目经理，只审最终结果**；技术决策与全流程执行由我承担。
- 收到一批修改要求后，一次性完成「评估 → 编码 → 编译 → 测试 → 文档同步」，**不中途停下来问「是否继续」**。
- 仅以下三类硬阻塞允许打断：外部第三方依赖（先出方案）、需求互斥冲突无法消解、破坏用户数据的操作。

### 1.5 分镜先行

- 新算法模块**先出动画分镜**（指针、辅助结构、标签、颜色/状态语义），经你确认后才写 C++。
- 分镜未确认前不写实现代码。

### 1.6 回复格式

- **不 dump 全量源码**。只说：改了哪个文件的哪个函数、改了什么、验证结果如何。
- 新建文件：报文件名 + 作用，不贴全文。

---

## 2. 交接规则 (Handoff Rules)

### 2.1 收尾封版流程（模块通过后执行）

1. 更新 `docs/BugLog.md`（本模块修的缺陷，ID 连续，不重排历史）
2. 更新 `docs/ModuleStatus.md`（该模块完成度 / 验收测试 / 未决问题）
3. 更新 `docs/ChangeLog.md`（追加本批次变更条目）
4. 更新 `docs/AnimationAesthetics.md`（若本模块产生了新的视觉概念，**先写宪法再写代码**）
5. 更新 `docs/Architecture.md`（若新增了子系统或改变了职责边界）
6. 跑全量回归 + 两棵构建树重建
7. 生成《交接摘要》
8. 给出 git 提交建议 / 执行本地提交（**不 push**，除非你明确同意）
9. 输出《新对话冷启动包》（见 §4.1）
10. 问你：「当前模块已完成，是否开新对话进入下一模块以节省 token？」

### 2.2 《交接摘要》格式（强制字段）

每次提醒开新对话时必须输出以下七栏，缺一不可：

```
《交接摘要》
  当前目标    : <本对话在做什么>
  已完成      : <已落地并验证的内容>
  未完成      : <未做完 / 被阻塞的内容>
  修改文件    : <按 src / tests / docs 分组的文件清单>
  验证结果    : <构建状态 + 测试通过/失败数 + 新增断言数>
  已知风险    : <遗留缺陷、既有失败项、二期增强项>
  下一步      : <下一个动作，以及新对话应读取的文档清单>
```

---

## 3. 自动提醒开新对话的规则

### 3.1 触发条件（满足**任意两条**即主动提醒）

| # | 条件 |
|---|---|
| 1 | 目标达到你设定的验收标准 |
| 2 | 测试 / 构建 / lint 全部通过 |
| 3 | 相关文档已更新 |
| 4 | 没有未决阻塞问题 |
| 5 | 即将切换到下一个模块 |
| 6 | 对话明显变长，或你开始重复解释同一件事 |

### 3.2 提醒时必须做的事

1. 输出完整《交接摘要》（§2.2 的七栏，一栏不缺）。
2. 问你：「当前模块已完成，是否开新对话进入下一模块以节省 token？」
3. 你同意后，执行 §2.1 的收尾封版流程，并输出《新对话冷启动包》。

---

## 4. 新对话冷启动

### 4.1 《新对话冷启动包》（可直接复制到新对话首条）

```
【模块启动】读取以下文档后，先不要改代码：
  docs/AnimationAesthetics.md      （视觉与美学宪法 —— 颜色语义 / 运动语义 / 布局分层 / 开关语义 / 状态收尾 / 坐标系画布语义 / 字体与字符集规范）
  docs/Architecture.md             （技术结构 —— 录制-播放机制 / IModule / 公共动画辅助 / 坐标系子系统 / 模块开发七步与常见陷阱）
  docs/ModuleStatus.md             （模块完成度 / 验收测试 / 未决问题 / 顶部「已知失败」小节）
  docs/ChangeLog.md                （批次变更历史）
  docs/Collaboration.md            （协作协议 —— 就是本文件）
  Cursor_Workflow.md               （分镜工作流与视觉设计要求）
  docs/BugLog.md                   （已知问题与修复记录）
  .cursorrules                     （项目规则 —— 条款唯一主文件）

项目一句话定位：SmartGround 是一个面向 CSP-J/S 与 NOIP 教学的 C++ Qt6 算法可视化沙盒，
                采用「录制-播放」分离架构，全自绘 UI（零第三方依赖），逐模块交付给 PM 验收。

当前进度节点：笛卡尔坐标系模块（CartesianModule）已由 PM 验收「通过」，按「已完工」计；
              坐标系二期三项（无撤销栈 / 轴无刻度数字 / 曲线无交点标注）标「二期增强 · 挂起 · 不排期」，
              待 Batch31_Pending 全部落地后再评估，本轮不排期。
              Batch31 的十个动画深化方案中 4 个已落地（MergeSort / DijkstraNaive / Kruskal / 并查集）、
              4 个部分落地（HeapAdjust / Knapsack01 / TopologicalSort / SieveOfEratosthenes）、
              2 个未落地（QuickSort / KMP），下一阶段输入见 docs/Batch31_Storyboards_Pending.md。

本次新对话目标：QuickSortModule（快速排序）动画深化 —— Batch31 方案 #1（31-A 批次第一个）。
              完整分镜见 docs/Batch31_Storyboards_Pending.md §1「快速排序（QuickSortModule）」。
              现状：源码中无任何 QS_* 帧标签；pivot 仍是脱离数组的浮空格子 ArrayBlock(400,150)，
              无递归层带、无基准值徽标、无锁定语义。

必须遵守的硬约束：
  - 视觉与动效一律以 docs/AnimationAesthetics.md 为准；新增视觉概念先写宪法再写代码。
  - 结构与职责边界一律以 docs/Architecture.md 为准；坐标系平移只由 ToolController 一处实现。
  - 颜色 = 算法事实；同一时刻活跃强调色不超过 3 种。
  - 落点只有左键一途；坐标系右键 = 抓住画面拖动，手与画面同向。
  - m_animated == false 时不得创建或启动任何 QPropertyAnimation。
  - 禁止裸 QFont(...) 字面量，字体一律走 src/ui/UiFonts.h。
  - UI 不得引入原生 QPushButton / QRadioButton / QCheckBox / QComboBox / QTextEdit。
  - 新增 ActionType 枚举只允许追加在 src/engine/AnimFrame.h 末尾，不得插入中间。

禁止事项：
  - 不改未读过的文件内容；不假设未读文件的内容。
  - 不擅自删除 docs/Batch31_Storyboards.md 或其他未获批准的资产。
  - 不编造未确认的设计理念、偏好或结论。
  - 不 push git。

全量回归基线：94 个测试可执行文件中 91 通过 / 3 已知失败
              （SmartGroundCanvasPolish / SmartGroundStrictAudit / SmartGroundUiPolish，
               见 docs/ModuleStatus.md 顶部「已知失败」小节，BUG-245）。
              这 3 项是改动前既有的缺陷，看到红灯不代表你搞坏了什么。

验收标准：
  - 新增 QS_* 帧族断言全绿（递归层带 / 基准值徽标 / 锁定语义 / pivot 归位）。
  - 两棵构建树重建通过：cmake --build build 与 cmake --build build/tests。
  - 全量回归不低于 91 通过 / 3 已知失败，且失败项集合与基线完全一致（不得新增红灯）。
  - docs/AnimationAesthetics.md（新增视觉概念先入宪法）与 docs/ChangeLog.md 已同步。
```

### 4.2 固定问候语

新对话首条可直接使用（**原文照抄，无需改写**）：

```
【模块启动】读取 docs/AnimationAesthetics.md、docs/Architecture.md、docs/ModuleStatus.md、
docs/ChangeLog.md、docs/Collaboration.md、Cursor_Workflow.md、docs/BugLog.md、.cursorrules。
先不要改代码。复述当前进度、本模块目标、不做范围、分镜/效果、推进步骤、预计询问次数、
验收标准，等我确认。
```

> 这句问候语的四要素是硬性的：**先读文档 → 先复述 → 不改代码 → 等我确认**。
> 本模块（快速排序）的具体分镜与验收标准见 §4.1 冷启动包；
> 问候语本身不含模块名与日期，**任何模块的新对话都通用**，不需要按批次改写。

---

## 5. 后续模块计划

### 5.1 下一阶段主输入：Batch31 未落地方案

来源：`docs/Batch31_Storyboards_Pending.md`（承接 Batch31 提案中「部分落地 + 未落地」的 6 个方案）。
**已落地**的 4 个方案（#2 归并 / #7 朴素 Dijkstra / #8 Kruskal / #9 并查集）留在
`docs/Batch31_Storyboards.md` 做归档，**不重复**列在这里。

| 状态 | 方案 | 缺口摘要 |
|---|---|---|
| 未落地 | #1 `QuickSortModule` | 无递归层带、pivot 仍是脱离数组的浮空格子、无锁定语义、无 `QS_*` 帧族 |
| 未落地 | #5 `KMPNextModule` + `KMPMatchModule` | 无跨格紫色括线、无长度编码匹配条、失配时已匹配前缀不变灰 |
| 部分落地 | #3 `HeapAdjustModule` | 有 `HG_INDEX`；缺常驻公式条、缺数组格↔树结点引导线、缺值沿树边迁移 |
| 部分落地 | #4 `Knapsack01Module` | 有 `KN_CANDIDATE`/`KN_COMPARE`/`KN_DECIDE`；缺转移来源注记列、缺物品进度带 |
| 部分落地 | #6 `TopologicalSortModule` | 有 `TS_EDGE_DELETE`/`TS_CYCLE`/`TS_NEW_ZERO`；缺入度表与结点同序对齐、缺边中点 `-1` 徽标、缺删边 ✕ 标记 |
| 部分落地 | #10 `SieveOfEratosthenesModule` | 有 `SV_PRIME_LIST`/`SV_CROSS_BATCH`；缺 `i*i` 起点紫色区间标记、缺扫描指针轨、缺质数逐个归档 |

**推进顺序**：按批次优先级 **31-A → 31-B → 31-C** 执行。**要调整顺序必须先问你。**

#### 5.1.1 第一个模块（已定）：`QuickSortModule`

| 项 | 内容 |
|---|---|
| 模块 | `src/modules/QuickSortModule.{h,cpp}` |
| 批次 | **31-A**（快排 / 归并 / 堆 三件套的第一个） |
| 分镜来源 | **`docs/Batch31_Storyboards_Pending.md` §1「快速排序（`QuickSortModule`）」** —— 完整分镜、帧序列表、关键差异说明 |
| 现状 | 源码中**无任何 `QS_*` 帧标签**；pivot 仍是脱离数组的浮空格子 `ArrayBlock(400, 150)`（`showValue = false`）；无递归层带、无基准值徽标、无锁定语义 |
| 要落地的新增概念 | ① **递归层带**（数组上方的水平胶囊带，每层一个 `[l..r]`）② **基准值徽标**（紫色，贴在区间左端格上方，取代浮空 pivot 格）③ **锁定语义**（已归位格染绿 + 锁定标记） |
| 帧族 | `QS_RESET` / `QS_PUSH` / `QS_PIVOT` / `QS_CURSOR` / `QS_CMP_J` / `QS_CMP_I` / `QS_SWAP` / `QS_MEET` / `QS_PIVOT_HOME` / `QS_LOCK` / `QS_POP` / `QS_DONE` |
| 实现注意 | 新增 `ActionType` 枚举**只允许追加在 `src/engine/AnimFrame.h` 末尾**，不得插入中间 |
| 验收标准 | ① 新增 `QS_*` 帧族断言全绿（递归层带 / 基准值徽标 / 锁定语义 / pivot 归位）② 两棵构建树重建通过 ③ 全量回归不低于 91 通过 / 3 已知失败，失败项集合与基线完全一致 ④ `docs/AnimationAesthetics.md`（新增视觉概念先入宪法）与 `docs/ChangeLog.md` 已同步 ⑤ **PM 明确说「通过」才算完成** |
| 前置流程 | 先出动画分镜（含指针、临时视觉结构、标签、颜色/状态语义）交 PM 确认，**确认后才写 C++** |

### 5.2 暂不排期：坐标系二期三项（**挂起，不在本阶段排期内**）

> **坐标系模块按用户验收为「已完工」。以下三项为二期增强，不计入本轮完工判据。**
> **状态：二期增强 · 挂起 · 不排期 —— 待 Batch31_Pending 全部落地后再评估。**
> ⚠️ **这三项不是下一个模块**，与 §5.1 的 Batch31_Pending 排期**完全分开**。
> 新对话不要因为看到这张表就把它们当成当前任务。

| # | 项 | 位置 | 痛点 | 状态 |
|---|---|---|---|---|
| 1 | **无撤销栈** | `CartesianEngine` 无 Command / undo 机制 | 描点与连线无法 Ctrl+Z，与普通画布行为不一致 | 挂起 · 不排期（**已开 BUG-244**） |
| 2 | **坐标轴无刻度数字** | `CartesianGridItem` | 分度尺阶梯已存在，但轴上刻度数字的密度与样式待定 | 挂起 · 不排期 |
| 3 | **函数曲线无交点标注** | `CartesianCurveItem` | GeoGebra 对标缺项 | 挂起 · 不排期 |

**评估时机**：等 §5.1 的 6 个方案**全部落地**后，再由 PM 决定这三项是否进入排期。**在此之前不得开工。**

### 5.3 既有缺陷（不计入上述两节）

`SmartGroundCanvasPolish` / `SmartGroundStrictAudit` / `SmartGroundUiPolish` 三个测试长期失败，属**改动前既有缺陷**，本轮只标注不修（**已开 BUG-245**）。
详见 `docs/ModuleStatus.md` 顶部「已知失败」小节。

---

**维护**：本文件随协作方式的演进而更新。新增章节时同步更新 §4.1 冷启动包里的文档清单，否则新对话会读不到新文档。

**最后更新**：2026-11-21（坐标系模块封版收尾：§4.1 冷启动包锁定第一个模块为 `QuickSortModule`；§4.2 固定问候语补注「不含占位符、任何模块通用」；§5.1 补「已落地 4 个不再重复」说明；§5.1.1 新增第一个模块专项（QuickSortModule）；§5.2 改为「暂不排期」并与 Batch31_Pending 排期分开；§5.3 更新为 3 项并关联 BUG-245）
