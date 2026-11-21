# SmartGround 模块开发状态跟踪 (Module Status)

> **本文件与 `docs/ChangeLog.md` 的分工**：
> - **`docs/ModuleStatus.md`（本文件）** = **模块完成度清单**。按算法分类列出每个模块的完成度、验收测试、未决问题。它回答「**现在有哪些模块、各自什么状态**」。
> - **`docs/ChangeLog.md`** = **批次变更历史**。按时间倒序记录每一批做了什么。它回答「**这个项目是怎么一步步走到今天的**」。
> - 两者**不要混在一起**：新增模块状态写进本文件，新增一批变更写进 `ChangeLog.md`。
> - 相关文档：视觉语义见 `docs/AnimationAesthetics.md`；技术结构见 `docs/Architecture.md`；缺陷记录见 `docs/BugLog.md`；协作方式见 `docs/Collaboration.md`。

> **本文件由原 `docs/ModuleStatus.md` 拆出**（2026-11-21 坐标系模块封版）。拆分前的批次日志部分已整体移入 `docs/ChangeLog.md`，**内容无丢失**；本文件只保留模块清单部分。

> **更新时间**: 2026-11-21 - 快速排序动画深化**已由 PM 验收通过（模块封版）**；下一个排期项 = `HeapAdjustModule`（31-A）
> **当前进度**: 63 个唯一可运行模块（63 个下拉条目） | 0 个头文件骨架

---

## 已知失败（既有缺陷，非本轮引入）

> 以下 **3 个**测试**长期失败**，属**改动前既有缺陷**，与坐标系模块与字体合规两批改动**无因果关系**。
> 经 `git stash` 对照验证：把这批改动全部撤下后同样失败。**本轮只做标注，不修。**
> **已开 BUG-245**（一个号覆盖三项，状态「待修」）。
> 修掉它们需要单独立批次。
>
> （原记为 4 项，含 `SmartGroundPopupEdgeVerify`。2026-11-21 封版时复跑三次均通过，判定为**像素断言的偶发抖动**而非稳定失败，已移出本表 —— 但其不稳定本身仍需排查，故保留一行划除备注。）

| 测试可执行文件 | 失败现象 | 批 `git stash` 对照结论 | BugLog 对应号 |
|---|---|---|---|
| `SmartGroundCanvasPolish` | 2 项断言失败：`fast stroke has no vertical gaps`（快速划线无垂直断裂列）、`overlap: crossing does not punch a white hole`（自交笔画核心未打白洞） | 撤下本批改动后**同样失败** | **BUG-245**（待修） |
| ~~`SmartGroundPopupEdgeVerify`~~ | 弹层卡片右边缘硬垂直线（`no hard vertical line in card right margin`）—— 2026-11-21 复跑三次均通过，属偶发抖动 | 撤下本批改动后**同样失败** | 不入基线（偶发抖动，待排查） |
| `SmartGroundStrictAudit` | `TOTAL OVERLAP CONFLICTS = 498`（跨越 58 个模块的每一动画帧） | 撤下本批改动后**同样失败** | **BUG-245**（待修） |
| `SmartGroundUiPolish` | 1 项失败：`popup viewport is height-capped, not full 25 items`（弹出面板视口未按 25 项限高） | 撤下本批改动后**同样失败** | **BUG-245**（待修） |

**全量回归基线**：`build/tests` 下 **95 个测试可执行文件 → 93 通过 / 4 失败**（= 上表三项 + `PopupEdgeVerify` 偶发抖动项；`PopupEdgeVerify` 第 39 批补记一时点**通过**、补记二时点**失败**，复跑 3 次为 2 过 1 败 —— 详见 `docs/BugLog.md` BUG-245；第 39 批新增 `SmartGroundQuickSortVisual` 后总数由 94 增至 95）。
新对话跑一次全量回归看到这几个红灯属于**正常状态**，不代表新改动引入了问题。

---

## 一、排序算法 (9 模块)
| 模块名 | 状态 | 文件名 | 负责人 | 备注 |
|--------|------|--------|--------|------|
| 冒泡排序 | ✅ | BubbleSortModule | Gemini → Kiro | 已从 ArrayModule 独立 |
| 选择排序 | 🔄 | SelectionSortModule | Kiro | 已迁移到动画引擎 |
| 插入排序 | 🔄 | InsertionSortModule | Kiro | 已迁移到动画引擎 |
| 希尔排序 | ✅ | ShellSortModule | Cursor | 同余分组弧线 + 组内插入排序，gap 从 n/2 折半到 1 |
| 快速排序 | ✅ | QuickSortModule | Kiro → Cursor | **专属 `QS_*` 帧族**（12 帧）；递归层带（完整调用栈 · 宽度正比区间长度 · 栈顶靛 / 父层浅紫）；基准值徽标（跟随 pivot 值移动 · `QS_LOCK` 时淡出 · **宽度按文字自适应**）；锁定语义（绿格 + 右上角小锁角标）；基准归位双向交换显式可见 + 自交换跳过（**飞行期间值只在空中一处** + **字形按视觉中心对齐格心**）；批量帧 + 比较次数按实际格数统计 |
| 归并排序 | ✅ | MergeSortModule | Kiro | 辅助数组双视图已实现 |
| 计数排序 | ⏳ | CountingSortModule | - | 需频次数组 + 前缀和 |
| 桶排序 | ✅ | BucketSortModule | Cursor | 5 桶可视化 + 桶内插入排序 + 按桶序回填 out[] |
| 基数排序 | ✅ | RadixSortModule | Cursor | LSD 三趟 × 10 数字桶，桶内顺序收集 |

---

## 二、线性数据结构 (8 模块)
| 模块名 | 状态 | 文件名 | 负责人 | 备注 |
|--------|------|--------|--------|------|
| 前缀和 | ✅ | PrefixSumModule | Gemini | 已完成 |
| 差分 | ✅ | DifferenceModule | Gemini | 已完成 |
| 栈模拟 | ✅ | StackModule | Gemini | 已完成 |
| 队列模拟 | ✅ | QueueModule | Gemini | 已完成 |
| 循环队列 | ✅ | CircularQueueModule | Cursor | 取模折返可视化 + head/tail 指针自下方外置（归类：基础数据结构） |
| 静态数组基础 | ⏳ | StaticArrayModule | - | 插入/删除整体移动 |
| 单向链表 | ⏳ | SinglyLinkedListModule | - | 静态数组模拟 |
| 双向链表 | ⏳ | DoublyLinkedListModule | - | 四步指针重连 |

---

## 三、堆与优先队列 (6 模块)
| 模块名 | 状态 | 文件名 | 负责人 | 备注 |
|--------|------|--------|--------|------|
| 堆基础映射 | ✅ | HeapBasicsModule | Kiro | 数组与树双视图已完成 |
| 自底向上建堆 | 🔄 | HeapSortModule | Cursor | 已并入堆排序的建堆阶段（`n/2..1` 逐个 `down()`） |
| 自顶向下建堆 | ⏳ | HeapBuildTopDownModule | - | O(N log N) |
| 堆 up/down | ✅ | HeapAdjustModule | Cursor | up() 上浮与 down() 下沉，数组↔树双视图同步，值在圆内、序号在圆外 |
| 堆综合操作 | ⏳ | HeapOperationsModule | - | Insert/Pop/Modify |
| 堆排序 | ✅ | HeapSortModule | Cursor | 建堆 + 取堆顶交换 + 缩小堆区间，有序区染绿，交换时值真正互换 |

---

## 四、基础算法与搜索 (5 模块)
| 模块名 | 状态 | 文件名 | 负责人 | 备注 |
|--------|------|--------|--------|------|
| 二分查找(闭区间) | ✅ | BinarySearchClosedModule | Gemini | 已完成 |
| 二分查找(左闭右开) | ✅ | BinarySearchHalfOpenModule | Gemini | 已完成 |
| 双指针 | ⏳ | TwoPointersModule | - | 滑动窗口 |
| 深度优先搜索 | ⏳ | DFSModule | - | 递归树 + 回溯 |
| 广度优先搜索 | ✅ | BFSModule | Codex | 数组队列、距离、父节点和层级着色；支持有向/无向切换 |

---

## 五、树形结构与树上 DP (6 模块)
| 模块名 | 状态 | 文件名 | 负责人 | 备注 |
|--------|------|--------|--------|------|
| 树的深度与层级 | ⏳ | TreeDepthModule | - | DFS/BFS 深度传递 |
| 子树大小统计 | ✅ | TreeSubtreeSizeModule | Cursor | 后序遍历自底向上，sz 气泡沿弧线汇入父节点相加 |
| 树的重心 | ⏳ | TreeCentroidModule | - | 切断连通块计算 |
| 树的直径 | ✅ | TreeDiameterModule | Cursor | 两轮无向 DFS + 波纹扩散，A→B 路径逐段点亮成粗红线 |
| LCA 暴力向上爬 | ⏳ | LCANaiveModule | - | 双指针碰撞 |
| LCA 倍增法 | ⏳ | LCADoublingModule | - | 2^k 跳跃 |

---

## 六、进阶数据结构 (10 模块)
| 模块名 | 状态 | 文件名 | 负责人 | 备注 |
|--------|------|--------|--------|------|
| 单调栈 | ✅ | MonotonicStackModule | Kiro | 下一个更大元素已实现 |
| 单调队列 | ✅ | MonotonicQueueModule | Cursor | 滑动窗口最大值，q[] 存下标单调递减 |
| 并查集 | ✅ | DSUPathCompressionModule | Cursor | **第 32 批统一为单一模块**（删除 `DSUBasicModule`）：严格对齐课堂 `dsu` 模板 —— `pa[i]=i` / `sz[i]=1` 起步，`find` 带路径压缩，`merge` 按大小合并 `pa[v]=u; sz[u]+=sz[v]`；右侧 `pa[]` / `sz[]` 两行实时同步，路径压缩用 `GraphEdge::repointDest()` 现场改接父边 |
| 树状数组 | ✅ | FenwickTreeModule | Cursor | 二叉分层格阵（`floor(log2 n)+1` 层），`FT_MERGE` 自底向上合并，兄弟块与底层 `a[]` 数字同时飞入合成 `t[i]`，add/sum 双操作 |
| 线段树建树 | ✅ | SegmentTreeBuildModule | - | 纯区间求和版，无取模、无乘法懒标记 |
| 线段树单点修改 | ⏳ | SegmentTreePointUpdateModule | - | 链式回溯更新 |
| 线段树区间查询 | ⏳ | SegmentTreeRangeQueryModule | - | 拼凑目标区间 |
| 线段树延迟标记 | ⏳ | SegmentTreeLazyTagModule | - | pushdown 下坠 |
| 字典树 | ⏳ | TrieModule | - | 多叉树字符流 |

---

## 七、经典图论模板 (9 模块)
| 模块名 | 状态 | 文件名 | 负责人 | 备注 |
|--------|------|--------|--------|------|
| 链式前向星存图 | ✅ | ForwardStarModule | Cursor | head/to/nxt/weight 四列静态数组，to 亮青实线连图、nxt 紫虚线连 head，末尾逐跳遍历 |
| 拓扑排序 | ✅ | TopologicalSortModule | Codex | 入度队列、输出序列与有向环提示；有向/无向可切换 |
| 朴素 Dijkstra | ✅ | DijkstraNaiveModule | Codex | O(N²) 选点、非负权松弛与前驱数组；有向/无向可切换 |
| 堆优化 Dijkstra | ✅ | DijkstraHeapModule | Cursor | O(M log N)，隐去 vis 的懒删除模板，优先队列数组行 + 完全二叉树双视图 |
| Bellman-Ford/SPFA | ⏳ | BellmanFordModule | - | 负权边松弛 |
| Floyd 多源最短路 | ⏳ | FloydModule | - | 3D DP 矩阵 |
| Kruskal 最小生成树 | ✅ | KruskalModule | Codex | 排序边、并查集合并与成环舍弃；强制无向图 |
| Prim 最小生成树 | ⏳ | PrimModule | - | 类 Dijkstra 扩展 |
| Tarjan 强连通分量 | ✅ | TarjanModule | Gemini | 已完成 |

---

## 八、高级图论与二分图 (6 模块)
| 模块名 | 状态 | 文件名 | 负责人 | 备注 |
|--------|------|--------|--------|------|
| Tarjan 割点与桥 | ✅ | TarjanCutVertexBridgeModule | Cursor | dfn/low 判定，割点染红、桥加粗爆红 |
| Tarjan 双连通分量 | ⏳ | TarjanBCCModule | - | v-BCC/e-BCC |
| 二分图染色判定 | ⏳ | BipartiteColoringModule | - | 黑白交替染色 |
| 匈牙利算法 | ✅ | HungarianModule | Cursor | 增广路推倒重来，递归让位与回溯改配分色 |
| 欧拉路径/回路 | ⏳ | EulerianPathModule | - | Hierholzer 算法 |
| 网络流 (选修) | ⏳ | MaxFlowModule | - | Dinic/EK 算法 |

---

## 九、字符串算法 (4 模块)
| 模块名 | 状态 | 文件名 | 负责人 | 备注 |
|--------|------|--------|--------|------|
| 字符串暴力匹配 | ⏳ | BruteForceMatchModule | - | KMP 前置对比 |
| KMP Next 数组 | ✅ | KMPNextModule | Codex | 前缀函数、双指针回退 |
| KMP 匹配过程 | ⏳ | KMPMatchModule | - | 模式串滑动 |
| 字符串哈希 | ✅ | StringHashModule | Cursor | 对标课堂模板：p=131 / mod=998244353，预计算 p[]/h1[]/h2[]，前后缀重叠匹配 |

---

## 十、动态规划 (9 模块)
| 模块名 | 状态 | 文件名 | 负责人 | 备注 |
|--------|------|--------|--------|------|
| 01 背包 | ✅ | Knapsack01Module | Codex | 二维 DP、选/不选候选状态飞入；教科书式表格排版（首行列下标 + 左侧行下标） |
| 完全背包 | ✅ | KnapsackCompleteModule | Cursor | 同行左侧转移，重复取物双色候选 |
| 最长递增子序列 | ✅ | LISModule | Codex | O(N²) DP 与 O(N log N) tails 对照 |
| 最长公共子序列 | ✅ | LCSModule | Cursor | 二维网格 dp[i][j]，上方横排 a/b 字符串数组 + 上下对指指针，标签与下标各占独立行，候选来源分色 + 对角线回溯 |
| 区间 DP 石子合并 | ⏳ | IntervalDPModule | - | 三角矩阵逐层 |
| 树形 DP 没有上司 | ⏳ | TreeDPModule | - | dp[u][0/1] |
| 状压 DP 蒙德里安 | ⏳ | StateBitmaskDPModule | - | 二进制兼容判定 |
| 数位 DP | ⏳ | DigitDPModule | - | 记忆化搜索 |
| 记忆化搜索对比 | ⏳ | MemoizationVsDPModule | - | 递归树剪枝 |

---

## 十一、数论与基础数学 (5 模块)
| 模块名 | 状态 | 文件名 | 负责人 | 备注 |
|--------|------|--------|--------|------|
| 埃氏筛 | ✅ | SieveOfEratosthenesModule | Cursor | 只输入 n，右侧 10 列矩阵滚动定位，从 i*i 起划除并打叉下沉 |
| 线性筛/欧拉筛 | ⏳ | LinearSieveModule | - | 最小质因子精准击杀 |
| 辗转相除 GCD | ⏳ | GCDModule | - | 几何矩形缩短 |
| 快速幂 | ✅ | FastPowModule | Cursor | qpow + qmul 双层模板，竖式乘法面板逐帧展开 |
| 扩展欧几里得 | ✅ | ExgcdModule | Cursor | 三阶段推导链：同余式变形 → 辗转相除双栏对照 → 递归回代逐层展开（公式飞入并展开），终帧给出模逆元 |

---

## 十二、贪心算法 (2 模块)
| 模块名 | 状态 | 文件名 | 负责人 | 备注 |
|--------|------|--------|--------|------|
| 区间调度 | ⏳ | IntervalSchedulingModule | - | 扫描线淘汰 |
| 哈夫曼树 | ✅ | HuffmanTreeModule | Cursor | 频率数组初始即显示原始权值（n 格），排序阶段数值逐个飞出再流星般落回；树自上而下生长、根在最上、每行居中对称、无交叉线；树边为**无向**线段（无箭头），边中点标左 0 右 1；右侧 n×3 编码表（a[i]/编码/码长）；底部 WPL 逐项累加 |

---

## 十三、哈希与基础匹配 (3 模块)
| 模块名 | 状态 | 文件名 | 负责人 | 备注 |
|--------|------|--------|--------|------|
| 哈希表拉链法 | ⏳ | HashTableChainingModule | - | 链表头插 |
| 哈希表开放寻址 | ⏳ | HashTableOpenAddressingModule | - | 探测空槽 |
| 字符串哈希 | ✅ | StringHashModule | Cursor | 与 KMP 对比 |

---

## 开发优先级建议

### P0 (已完成 ✅)
1. ✅ **选择排序** - 最简单的排序，已验证数组模块基类，已重构使用动画引擎
2. ✅ **插入排序** - 为希尔排序打基础，已重构使用 playExtractAnim 等新特性
3. ✅ **堆基础映射** - 为后续堆模块打地基

### P1 (已完成 ✅)
1. ✅ **快速排序** - 高频算法，递归可视化技术已突破；**第 39 批深化**（PM 验收通过）：专属 `QS_*` 帧族 12 帧 + 递归层带 + 基准值徽标 + 锁定语义 + 基准归位双向交换（详见 `docs/AnimationAesthetics.md` §11）
2. ✅ **归并排序** - **第 32 批重构**：真实「裂开—拼接」动画，辅助数组技术已实现
3. ✅ **单调栈** - 中等难度，已完成实现
4. ✅ **并查集** - **第 32 批统一为单一模块**，路径压缩前置能力已内置

### P2 (本批已完成 ✅)
1. ✅ **拓扑排序** - 入度队列和有向环检测
2. ✅ **朴素 Dijkstra** - O(N²) 选点与松弛
3. ✅ **Kruskal** - 排序边与并查集合并
4. ✅ **BFS** - 队列遍历和层次状态

### P3 (进行中)
1. **线段树系列** - 线段树建树骨架待实现
2. **KMP 匹配过程** - Next 数组已完成，匹配过程待实现
3. **完全背包** - 01 背包已完成，继续演示同一行转移

### P4 (长期规划)
1. **高级图论（割点/桥/双连通）** - 难度高但视觉效果好
2. **状压 DP** - 需要位运算可视化创新
3. **网络流** - 选修内容

---

## 维护说明
- 每完成一个模块，将状态从 ⏳ 改为 ✅
- 迁移到动画引擎后，将状态从 ✅ 改为 🔄
- 在备注栏记录重要技术难点或依赖关系
- 定期同步到主 README.md

## 当前基线与维护记录

- 菜单注册 37 个唯一可运行模块（因跨分支别名，下拉条目共 38 个）；无头文件骨架。
- 图模块统一接入"图结构选项"面板：IModule 提供 `supportsGraphOptions/supportsDirected/supportsBidirectional/getGraphOptions/setGraphOptions`，MainWindow 渲染单选与复选控件并按模块能力禁用。
- 边权徽标绘制在 `GraphEdge::paint()` 内，沿曲线中点法向偏移，节点拖动与边弯曲时权值同步跟随。
- 图边改为可交互 `GraphEdge`（二次贝塞尔曲线 + shape() 命中检测 + 拖拽弯曲），供教师在课堂上直接拖动演示。
- 全项目动画结束回调统一使用 `QPointer` 包装图元，避免 `scene->clear()` 后的悬垂指针访问。
- `GraphNode` 与 `GraphEdge` 析构时互相解绑，防止节点先于边释放造成崩溃。
- SelectionSortModule、InsertionSortModule、QuickSortModule 已使用 IModule 动画辅助函数。
- TopologicalSortModule 与 BFSModule 共用 playValueFlight 实现图节点入队；DP 候选值也使用该公共动画。
- 其余已完成模块仍有可逐步迁移的重复渲染动画。
- 派生模块统一使用 IModule::m_scene；禁止重新声明同名场景指针。
- 自动重播和撤销按录制输入重建布局，并在快速重放期间关闭动画锁。
- Tarjan 算法启动时只重置遍历数组，不清除 buildLayout 生成的邻接表。
- 新模块顺序：先确认动画分镜，再实现算法帧、渲染、输入和重置流程。
- Bug 状态与修复验证记录在 docs/BugLog.md。
- `tests/` 提供 32 个无头测试可执行程序（共享静态库构建，build 目录约 233 MB）：覆盖极端输入压力测试、动画中断清理测试、边权跟随测试、像素级边框/箭头/控件渲染断言、UI 状态机、就地编辑崩溃回归、A 组新模块行为与菜单可达性断言、树状数组合并帧正确性断言；用 `cmake -S tests -B build/tests` 单独构建，不影响主程序。
- **2026-11-20 大清理**：`build/tests/` 已整体删除（纯编译产物，可由 `cmake -S tests -B build/tests` 完整重建），`build/Desktop_Qt_6_11_1_MinGW_64_bit-Release/` 影子构建目录、根目录 197 张调试截图、`shots/` 目录、`tools/` 下 169 个一次性脚本与中间产物、`tools/_recovered/` 恢复副本均已清除；项目总占用由 **1149.9 MB 降至 78.0 MB**。保留 `tools/latex/` 与 `node_modules/`（LaTeX 公式渲染服务运行时依赖）。清理后重新构建 `SmartGround.exe` 成功，`SmartGroundStrictAudit` 套件重建运行三项计数全为 0。

## 下一步优先级

> 以下 1–3 项均已完成并注册，当前清单已全部完成，无头文件骨架。后续候选见 `docs/outlines.md` 各章节的 ⏳ 条目。

1. ~~SegmentTreeBuildModule：区间递归拆分与自底向上 pushup。~~ ✅ 已完成
2. ~~KMP 匹配过程：主串/模式串游标与失配滑动。~~ ✅ 已完成
3. ~~完全背包、线段树操作和堆系列。~~ ✅ 已完成（线段树三部曲、堆 up/down 与堆排序齐备）

### A 组完成后的候选

- **树状数组进阶**：区间修改 + 区间查询（双树状数组 / 差分 BIT）
- **堆综合操作**：Insert / Pop / Modify 三种操作与 `ph[k]`、`hp[k]` 映射数组
- **Tarjan 双连通分量**：v-BCC 与 e-BCC 的划分演示
- **二分图染色判定**：黑白交替染色与冲突警告（匈牙利算法的前置模块）
- **高级 DP**：区间 DP 石子合并、树形 DP、状压 DP
- **数论**：埃氏筛、线性筛、快速幂、辗转相除
- **贪心**：区间调度、哈夫曼树
- **哈希**：哈希表拉链法与开放寻址

### 下一批开发方向

> **批 31 的落地状态与缺口**见下方「批 31 —— 十个现有模块的动画深化」小节的表格。
> **下一阶段的实际输入**（未落地 2 + 部分落地 4）见 `docs/Batch31_Storyboards_Pending.md`。
> **协作协议与交接规则**见 `docs/Collaboration.md`。

PM 已确认策略转向：**先做深现有模块，不开新篇**。批 30 四个模块（`TrieModule` / `IntervalSchedModule` / `EulerModule` / `BipartiteModule`）深化完成并验收通过。

**批 31 —— 十个现有模块的动画深化**，完整分镜（旧方案 vs 新方案对照）见 `docs/Batch31_Storyboards.md`（原文含落地状态索引）；**未落地 / 部分落地的方案**已拆出为下一阶段输入 `docs/Batch31_Storyboards_Pending.md`。

| 序 | 模块 | 旧方案核心缺口 | 新方案关键新增 | **落地状态** | 验收测试 |
|---|---|---|---|---|---|
| 1 | `QuickSortModule` | 无可视递归栈；pivot 是脱离数组的浮空格子 | 递归层带 + 基准值徽标 + 锁定语义 | ✅ **已落地**（第 39 批 · PM 验收通过）—— 专属 `QS_*` 帧族 12 帧；递归层带（**宽度正比区间长度** · 栈顶靛 / 父层浅紫）；基准值徽标（跟随 pivot 值移动 · 只在 `QS_LOCK` 淡出 · **宽度按文字自适应**）；锁定语义（绿格 + 右上角小锁角标 · 琥珀→绿两段式）；基准归位**双向交换显式可见**（落地为 `QS_PIVOT_SWAP`）+ 自交换跳过 | `SmartGroundQuickSortVisual`（66 项断言全绿） |
| 2 | `MergeSortModule` | 与快排**共用同一套帧类型**，两算法视觉上无法区分 | 独立的 `MS_*` 帧族：两段汇入单一输出 | ✅ **已落地**（8/9 标签；`MS_PICK_L`/`MS_PICK_R` 合并为 `MS_PICK`。`kMsGap=20.0` 真实裂开缝、`kMsTempY=350.0` 的 `temp[]` 行） | `SmartGroundBatch31` |
| 3 | `HeapAdjustModule` | 上下标与 `2k/2k+1` 公式只存在于脚本文本；光束与值迁移路径不重合 | 结点内写下标 + 常驻公式条 + 值沿树边真正迁移 | 🟡 **部分落地**（有 `HG_INDEX`；**缺**常驻公式条 / 数组格↔树结点引导线 / 值沿树边迁移） | `SmartGroundBatch31` |
| 4 | `Knapsack01Module` | 两个候选被拆成两帧先后覆盖，看不到并排比较 | 两条候选路径并排 + 胜者飞行落位 + 转移来源注记 | 🟡 **部分落地**（有 `KN_CANDIDATE`/`KN_COMPARE`/`KN_DECIDE`，**比提案更完整**；**缺**转移来源注记列 / 物品进度带） | `SmartGroundBatch31` |
| 5 | `KMPNextModule` + `KMPMatchModule` | `pi[]` 只是数字表，前后缀含义完全不可见 | 跨格紫色括线 + 长度编码匹配条 | ❌ **未落地**（帧标签仍是旧的 `KMP_*` / `KMPM_*`；无括线 / 无匹配条 / 失配前缀不变灰） | — |
| 6 | `TopologicalSortModule` | 边被"删除"无删除标记；入度与图结点无对齐 | 删边打 ✕ + 徽标 `-1` + 入度表与结点同序对齐 | 🟡 **部分落地**（有 `TS_EDGE_DELETE`/`TS_CYCLE`/`TS_NEW_ZERO`，**比提案多**；**缺**入度表同序对齐 / 边中点 `-1` 徽标 / 删边 ✕ 标记） | `SmartGroundBatch31` |
| 7 | `DijkstraNaiveModule` | **「为什么选它」完全不可见**（核心教学点缺失） | 候选最小值尺 + 松弛新旧值对比 | ✅ **已落地**（`buildCandidateRuler()` + 标签「候选尺（按 dist 升序）」；`DJ_CANDIDATE`/`DJ_CHOOSE`/`DJ_RELAX_KEEP` 对应提案） | `SmartGroundBatch31` |
| 8 | `KruskalModule` | `find` 的逐跳路径压缩被跳过；成环边无反证 | 逐跳 find + 路径压缩改写飞线 + 红色成环 | ✅ **已落地**（`KR_FIND_STEP` 逐跳 + `KR_FIND_ROOT` + `KR_CYCLE` 成环；标签前缀为 `KR_` 而非提案的 `KU_`；**缺**右侧并查集森林小树） | `SmartGroundBatch31` |
| 9 | `DSUPathCompressionModule` | 无压缩前后对照；旧链无残影；`sz[]` 是摆设 | 树高标尺 + 旧链虚线残影 + 按秩合并可视化 | ✅ **已落地**（`forestHeight()` + `DP_HEIGHT` 帧 + `DSU_MERGE_SIZE` 按秩 + `DSU_COMPRESS_STEP` 逐结点改写；标签前缀为 `DSU_`/`DP_` 而非提案的 `UF_`；**缺**旧链虚线残影） | `SmartGroundBatch31` |
| 10 | `SieveOfEratosthenesModule` | 「从 `i*i` 开始」的剪枝理由只在脚本文本 | 紫色区间标记 + 扫描指针轨 + 质数逐个归档 | 🟡 **部分落地**（有 `SV_PRIME_LIST`/`SV_CROSS_BATCH` 逐个划；**缺** `i*i` 起点紫色区间标记 / 扫描指针轨 / 质数逐个飞入归档） | `SmartGroundBatch31` |

**汇总：已落地 4（#2 #7 #8 #9）· 部分落地 4（#3 #4 #6 #10）· 未落地 2（#1 #5）。**

实施分批：**31-A**（快排/归并/堆）→ **31-B**（背包/埃氏筛/拓扑）→ **31-C**（KMP/Dijkstra/Kruskal/并查集）→ **31-D**（线段树合并版）。
**下一阶段实际输入 = 未落地 2 + 部分落地 4**，见 `docs/Batch31_Storyboards_Pending.md`。

后续备选（批 32+）：线段树单点修改与区间查询合并版、Bellman-Ford/SPFA 负权松弛、Floyd 三重循环矩阵松弛、区间 DP 石子合并、树上 DP（没有上司的舞会）、状压 DP、线性筛/欧拉筛、堆综合操作与 `ph/hp` 映射、双向链表静态数组模拟。
> （原备选列表中的「笛卡尔坐标系底板（GeoGebra 风格）」已于批 32 落地，见下节「十四、坐标系」。）

---

## 十四、坐标系 (1 模块)

| 模块名 | 状态 | 文件名 | 负责人 | 验收测试 | 备注 |
|--------|------|--------|--------|----------|------|
| 笛卡尔坐标系 | ✅ **已完工** | CartesianModule | Cursor | `SmartGroundCartesianModule` / `Round2` / `Round3` / `Round4` / `Ux` / `AppView` / `Ui` / `Visual` / `Pixel` / `Probe` / `GridExtent` / `CurveIso` / `Diag` / `Shot`（共 14 个，全部 exit=0） | GeoGebra 对标：无限网格（视口驱动）、分度尺阶梯、接近吸附、描点 / 连线 / 函数三工具、右侧检视浮层、左侧对象列表、**右键 = 抓住画面拖动（手与画面同向）** |

> **坐标系模块按用户验收为「已完工」。** 下列三项为**二期增强**，**不计入本轮完工判据**，见 `docs/Collaboration.md` §5.2。

**坐标系未决问题（二期增强 · 挂起 · 不排期）**：

> **状态：挂起 · 不排期 —— 待 `docs/Batch31_Storyboards_Pending.md` 的 6 个方案全部落地后再评估。**
> ⚠️ 这三项**不是下一个模块**，与 Batch31_Pending 的排期完全分开。

| # | 项 | 位置 | 痛点 | 状态 | BUG 号 |
|---|---|---|---|---|---|
| 1 | **无撤销栈** | `CartesianEngine` 无 Command / undo 机制 | 描点与连线无法 Ctrl+Z，与普通画布行为不一致 | 二期增强 · **挂起 · 不排期** | **BUG-244**（待修） |
| 2 | **坐标轴无刻度数字** | `CartesianGridItem` | 分度尺阶梯已存在，但轴上刻度数字的密度与样式待定 | 二期增强 · **挂起 · 不排期** | 暂不开号 |
| 3 | **函数曲线无交点标注** | `CartesianCurveItem` | GeoGebra 对标缺项 | 二期增强 · **挂起 · 不排期** | 暂不开号 |
