# SmartGround 架构与动画引擎

## 运行机制

### 录制

用户点击「绘制可视化效果」后，MainWindow 先重建布局，随即自动调用当前模块的 runAlgorithm 完成后台录制（不再需要独立的「动画帧计算」按钮）。模块执行算法并生成 AnimFrame 序列，帧数据包含动作类型、索引或节点 ID、附加值、批量目标、说明文字和公式文字。

### 播放

单步或定时器播放取出下一帧并调用 renderFrame。算法状态变化由帧记录表达，渲染模块根据动作类型更新图元并在允许时播放 Qt 动画。

### 撤销

“上一步”将帧索引回退一格，以录制时的输入重建布局，再关闭 m_animated 并重放目标位置前的所有帧。场景重建和帧回放期间不创建或启动属性动画。

### 完整重播

播放到末尾后再次自动播放时，MainWindow 使用录制输入重建布局并从帧 0 开始播放。新建布局、切换算法或修改输入后，旧帧序列会失效，避免不同输入的数据混播。

## 实时可编辑数据

老师可以在播放过程中直接双击画布上的数组格、结点或边权标签修改数值，修改是真实生效的，不是装饰。

- src/render/EditableModel.h：按 `scope|row#index` 存放实时覆盖值，`scope` 取模块名，不同模块互不干扰。
- IModule 提供槽位登记接口 `registerArraySlot(block, row, index)` / `registerNodeSlot(id, row, index)` / `registerEdgeSlot(key, row, index)`，把画布图元映射到具体的数据行与下标；`liveValue(row, index, computed)` 在算法计算时优先读取覆盖值，缺失时回落到算法算出的值。
- `MainWindow::rebuildCurrentLayout()` 在建图后自动调用 `enableLiveEditing()`，为已登记的图元开启就地编辑并接上编辑事件。
- 编辑发生时 `applyLiveEditsAndReplay()` 接管：以非动画模式重建场景 → 重新执行 `runAlgorithm()` → 快进到原帧位置。于是后续所有动画帧都按老师改后的数值继续计算，下游状态（如前缀和 `S[i+1]`）会跟着重新推导。
- 重新点击「绘制可视化效果」会清空当前模块的全部覆盖值，回到老师原始输入。

## 核心类型

AnimFrame 位于 src/engine/AnimFrame.h，统一使用 ActionType 描述图论、数组、前缀和/差分、栈队列、二分查找和堆操作。

IModule 位于 src/modules/IModule.h，定义模块名称、默认输入、构建布局、录制帧、渲染帧和重置接口。基类保存唯一的 protected QGraphicsScene 指针。派生模块不应再次声明 m_scene。

IModule 同时预置了一批面向未来的空实现钩子，供新模块选择性覆盖：`getCategoryName()`、`getComplexityNote()`、`getTeachingTip()`、`getStepCost()`、`validateInput()`、`onCanvasDoubleClick()`、`onCanvasBackgroundClick()`、`applyTheme()`。开发阶段允许保留这些骨架，项目完工后再统一瘦身。

## 公共动画辅助函数

IModule 提供 playSwapAnim、playShiftAnim、playExtractAnim、playPointerMove、playScaleAnim、playPointersSync 和 playValueFlight。playValueFlight 保留源图元状态，将数值沿弧线飞入目标数组格，可用于图节点入队和 DP 候选状态。

**值飞行的两条统一约定**（BUG-248 修复后确立，所有值飞行一律遵守）：

- **飞行字形按视觉中心对齐锚点** —— `playValueArcFlight()` 起飞前量出字形的 `boundingRect()` 并把位置**减去半宽 / 半高**，使字形的**视觉中心**精确落在锚点（格心）上。`FloatingText` 的字形是画在固定尺寸盒子（60×40）正中的，若按盒子左上角定位，飞行数字会**恒定偏移 (+30, +20)**，落地时不在格心。
- **值在飞行期间只存在于空中一处** —— 起飞前把**参与互换的格子**的 `showValue` 置 false，飞行结束后再写回终值。否则目标格会**提前显示终值**，与空中的同值字形**叠在一起**，观感即「错位」。

IModule 另提供绘制类辅助：drawLabel、drawCaption（统一字体与配色）、applyNodeHighlight、clearNodeHighlights（统一高亮复位）、attachEdge、detachAllEdges（统一边注册与解绑，防止画布撕裂）。

新模块优先调用已有辅助函数；发现新的重复视觉效果时先抽取公共接口，再由模块调用。

m_animated=false 时必须直接设置最终图元状态，不得创建或启动 QPropertyAnimation。布局初始化也应尊重此状态，确保撤销与重播快速完成。

## 图元

- GraphNode、GraphEdge：图论节点和有向/无向边
- ArrayBlock：数值格和可选语义标签
- PointerBlock：带标签的移动指针
- StackBlock：Tarjan 栈元素
- FloatingText：用于数值移动过程的临时文字

图元坐标、绘制边界和指针中心偏移以 src/render/GraphElements.cpp 为准。

绘制边界与实际绘制范围必须严格一致：所有 `boundingRect()` 都用 `QFontMetrics::horizontalAdvance()` 动态计算文本宽度，宽度公式与 `paint()` 中的绘制公式共用同一个常量（例如 `PointerBlock` 统一使用 `max(40, 文本宽+8)`）。一旦绘制超出包围盒，Qt 的脏区失效就会漏掉那些像素，指针移动后会留下永久残影。文本内容变化时必须调用 `prepareGeometryChange()`。

`ArrayBlock` / `GraphNode` / `GraphEdge` 均支持双击就地编辑，编辑期间本体的文字绘制被抑制（`m_editor != nullptr` 守卫），由子 `QGraphicsTextItem` 独占显示，避免新旧数字重叠。回车提交、Esc 取消、焦点丢失自动提交，由 `EditorWatcher` 事件过滤器统一处理。

## UI 层（自研控件，零第三方依赖）

- src/ui/UiTheme.h：全项目设计令牌。所有颜色、圆角、间距、字体必须取自此处，禁止在业务代码写死色值。
- src/ui/widgets/：自绘控件库。
  - MyButton：Solid / Soft / Ghost 三种变体，含悬停、按下、聚焦态。
  - MyToggleSwitch：iOS 风格滑动开关，灰色 OFF、绿色 ON，滑块位移带缓动。
  - MyRadioButton、MyCheckBox：自绘指示器，CheckBox 支持 `ratio` 属性驱动透明度与可用态。
  - MyComboBox：自绘下拉浮层。列表项为独立 `ComboRow` 控件，浮层是真正的 `Qt::Popup` 顶层窗口（自绘 `ComboCard` 白底圆角卡片 + 投影），内嵌 `QScrollArea` 使长列表可滚动（视口上限 268px，自定义细滚动条）；选中行用 `accentSoft` 高亮；点击外部或 Esc 自动关闭。
  - MyTextEdit：圆角边框、聚焦高亮、细滚动条、OI 格式占位提示。
  - MyCollapsible：可折叠面板，用 maximumHeight 动画做流线展开/收起。
  - MyColorPicker：自绘无极取色器。顶部 `ColorPreview` 为纯色预览卡；中部 `ColorField` 上半是饱和度 × 明度二维取色区（白→纯色横向渐变叠加黑色纵向渐变），下半是 0–359° 连续色相条，两者均支持按下即定位与拖动实时取色；下方是色相 / 饱和 / 明度滑块、Hex 输入与 R / G / B 数字输入，全部通过 `syncInputs()` 双向同步（`m_syncing` 标志防信号回环）。
- 规范：不得再向用户暴露原生 QPushButton / QRadioButton / QCheckBox / QComboBox / QTextEdit。

## 画布与网格

- src/core/ViewportFitter.h：统一画布居中与自适应缩放。`fitToItems()` 执行 `fitInView(KeepAspectRatio)`，把缩放钳制在 0.25 - 2.4，再 `centerOn` 内容中心。禁止在 MainWindow 手写变换矩阵。
- src/render/SceneGrid.h：隐形对齐网格。`magneticAlign()` 在 magnetRange 半径内把节点吸附到邻近节点的横纵坐标轴；`snapToCell()` 按 cell 尺寸吸附到隐形晶格；按住 Ctrl 临时关闭吸附进行自由摆放。
- 画布左下角提供「启用对齐网格」开关，开启时显示淡色点线参考网格。

## 坐标系子系统 (Cartesian Subsystem)

坐标系是**自由结构**而非算法模块 —— 它没有 `AnimFrame` 录制序列、没有 `m_animated` 锁，直接操控画布。视觉语义见 `docs/AnimationAesthetics.md` 第 9 节。

### 职责边界

| 组件 | 文件 | 职责 | **不**负责 |
|---|---|---|---|
| `CartesianModule` | `src/modules/CartesianModule.*` | 降级为 `IModule` 的薄壳：提供模块名、默认输入、构建/清空入口，把实际操作委派给引擎 | 不持有几何状态 |
| `CartesianEngine` | `src/render/CartesianElements.*` | **几何与坐标的唯一真相源**：`originScene()` / `scale` / `step`（分度尺）、`toScene()` / `toMath()` / `snapMath()` / `snappedMath()`、点 / 线段 / 曲线的增删改查、视口范围裁剪（`updateViewport()`） | 不处理鼠标事件；不画 UI |
| `CartesianPointItem` / `CartesianSegmentItem` / `CartesianCurveItem` / `CartesianGridItem` | `src/render/CartesianElements.*` | 原生 `QGraphicsObject`，直接接管鼠标事件并自绘 | 不存算法状态 |
| `ToolController` | `src/canvas/ToolController.*` | **坐标系画布的全部输入处理**：左键落点 / 拖点、连线选点、**右键与中键平移**、双击派发 | 不直接操作 `CartesianEngine` 内部容器，只调它的公开 API |
| `CanvasView` | `src/canvas/CanvasView.*` | 视口变换、滚动同步、**普通画布**的左键 / 中键平移（`ScrollHandDrag` 与滚动条） | **不处理坐标系平移**（见下） |
| `CartesianPanel` | `src/ui/widgets/CartesianPanel.*` | 左侧面板：模块下拉、坐标系设置、**对象列表**（滚动区、双击改坐标、⋮ 菜单编辑） | 不持有几何状态，刷新由引擎信号驱动 |
| `CartesianInfoPanel` | `src/ui/widgets/CartesianInfoPanel.*` | 右侧**检视浮层**（只读），双击对象时出现 | 不提供编辑（编辑走左侧 ⋮ 菜单） |
| `CartesianExpression` | `src/core/CartesianExpression.*` | 函数表达式解析（剥离 `f(x) =` / `y =` 前缀，容错教科书写法） | 不参与绘制 |

### 平移归属：只此一处

**坐标系模式下的画布平移只允许在 `ToolController` 一处实现。**

- `ToolController` 用状态位 `m_cartesianPanning` 承载「正在平移」，**右键与中键共用**（右键 = 抓画面，中键 = 备用平移键）。
- 增量计算与符号约定**只有一份**：`originScene() + QPointF(delta.x(), delta.y())` —— **两轴同号，且与鼠标同向**（手与画面同向，像抓住一张纸往外拉）。
- `CanvasView::eventFilter()` 的中键平移分支**必须以 `!m_cartesianEngine` 为条件**（仅在非坐标系模式生效）。否则两处各自处理会导致方向与手感打架 —— 这是 BUG-242 / BUG-243 的根因所在。
- 普通画布的平移走 `QGraphicsView::ScrollHandDrag`（`Select` 工具）或 `CanvasView` 的中键分支 + 滚动条，与坐标系是两套独立通路。

### 无限画布的实现位置

「无限」的正确实现是**视口驱动**，不是「数组开大」：

- `ViewportFitter::setInfiniteCanvas()` 把场景矩形放宽到 ±1e7，否则 `expandSceneRect()` 依据 `itemsBoundingRect()` 算出的矩形会把平移范围**死死卡住**。
- `CanvasView::scrollContentsBy()` 覆写为**在滚动时同步视口**，保证平移后网格立即跟上来。
- `CartesianGridItem::boundingRect()` **跟随视口**（可预留余量），**禁止**使用巨大的固定包围盒（如 ±2000000）—— 那会让场景索引与碰撞检测退化。
- 网格线的起止与条数**由当前视口的数学范围动态算出**，绝不预生成固定数量的网格线。
- `CartesianEngine::updateViewport()` 依据视口数学范围裁剪曲线可见段；采样遇到**出界**时只**切断当前这一段**，绝不清空整条曲线。
- 判据：把原点平移 10 万个单位以后，网格的**绘制像素数应与原点处基本一致**（`SmartGroundCartesianGridExtent` 断言此性质）。

### 坐标系模式下关闭 SceneGrid

- 对齐网格（`src/render/SceneGrid.h`）按固定 56px 画对齐辅助线，与坐标系自己的数学网格（随分度尺变化）**语义冲突、视觉打架**，进入坐标系模块时必须关闭。
- `SceneGrid::Config` 是**全局静态状态**，切换模块时必须**显式重置**，不能指望它自己恢复默认值。
- 同时隐藏的还有全部算法专属控件：算法输入框、构建按钮、单步 / 自动播放按钮、脚本文字开关。

---

## 附录：模块开发七步 + 常见陷阱

> 本附录承接原 `docs/DevGuide.md`（该文件已并入本手册，内容无丢失）。

### 模块开发七步

**步骤 1：提出并确认动画分镜**
说明游标、辅助图元、标签、颜色语义和关键帧。获得用户确认后，再编写模块代码。

**步骤 2：创建模块骨架**

```cpp
// XxxModule.h
#ifndef XXXMODULE_H
#define XXXMODULE_H
#include "IModule.h"
#include "render/GraphElements.h"
#include <vector>
#include <QObject>

class XxxModule : public QObject, public IModule {
    Q_OBJECT
public:
    XxxModule();
    QString getModuleName() const override;
    QString getDefaultInput() const override;
    void buildLayout(QGraphicsScene* scene, const QString& inputData) override;
    std::vector<AnimFrame> runAlgorithm() override;
    void renderFrame(const AnimFrame& frame) override;
    void reset() override;
private:
    std::vector<AnimFrame> m_frames;
};
#endif
```

派生类**不得声明 `m_scene`**；在 `buildLayout` 中把传入的 scene 赋给 `IModule` 基类指针。

**步骤 3：实现 `buildLayout`**
解析输入数据 → 创建并定位图元到 scene → 初始化模块状态。

**步骤 4：实现 `runAlgorithm`（核心）**
使用竞赛风格代码实现算法逻辑 → 在关键状态变化处 `m_frames.push_back({...})` → 返回完整帧序列。

**步骤 5：实现 `renderFrame`**
按 `frame.type` 分支处理；`m_animated == true` 时创建 `QPropertyAnimation`，`m_animated == false` 时直接修改属性（用于撤销重绘）。

**步骤 6：实现 `reset`**
清空所有容器 → 重置指针为 `nullptr` → 准备下一次 `buildLayout`。

**步骤 7：注册模块**
`MainWindow.cpp` 构造函数中 `registeredModules.push_back(new XxxModule());`；`CMakeLists.txt` 中加入 `src/modules/XxxModule.cpp`。

### 竞赛风格模板

```cpp
// 正确：静态数组模拟链表
int head[N], to[N], nxt[N], idx;
void add(int u, int v) {
    to[idx] = v; nxt[idx] = head[u]; head[u] = idx++;
}

// 避免：STL容器（除非 map/set 这种不可替代的场景）
std::vector<int> adj[N];
```

### 动画锁机制

```cpp
void XxxModule::renderFrame(const AnimFrame& step) {
    if (step.type == ActionType::AR_SWAP) {
        ArrayBlock* b1 = m_blocks[step.u];
        ArrayBlock* b2 = m_blocks[step.v];
        if (m_animated) {
            QPropertyAnimation* anim = new QPropertyAnimation(b1, "pos");
            anim->setDuration(400);
            anim->start(QAbstractAnimation::DeleteWhenStopped);
        } else {
            b1->setPos(targetPos);
        }
    }
}
```

### 常见陷阱

| 陷阱 | 后果 |
|---|---|
| **忘记处理 `m_animated == false`** | 撤销时动画仍然播放，画面卡顿 |
| **`ActionType` 前缀冲突** | 不同模块用了相同枚举值，渲染混乱 |
| **静态数组未清零** | 在 `reset()` 或 `buildLayout()` 中忘记 `memset` / 重新初始化 |
| **scene 指针管理** | 图元添加到 scene 后由 scene 负责内存管理，**不要手动 delete** |
| **`boundingRect()` 越界裁剪** | 在方块上方 / 下方画文字时，包围盒必须向 y 轴负 / 正方向延展，否则文字被削掉 |
| **绘制超出包围盒** | Qt 的脏区失效会漏掉那些像素，指针移动后留下**永久残影** |
| **持有 scene 图元的裸指针** | `scene.clear()`（撤销 / 重播 / `AnimStress`）会**销毁**图元，模块里的裸指针随即悬垂，再 `delete` 即**二次释放 → 访问冲突**。模块自建的图元一律用 **`QPointer`** 持有，释放前判空 |
| **自绘图元用 `QGraphicsTextItem` 子项** | `IModule::resolveVisualCollisions()` 会把文本项计入**障碍物集**，从而把指针标签横向挤开。自绘标签应用**自绘 `QGraphicsObject`**（`QPainter` 直绘），不要挂 `QGraphicsTextItem` |
| **飞行值与格子终值同时显示** | 同一个数字出现在两处（格内 + 空中），观感即「错位」。起飞前先 `showValue = false`，落地后再写回 |
| **飞行字形按包围盒左上角定位** | `FloatingText` 字形画在固定盒子正中，按左上角定位会**恒定偏移半宽 / 半高**。必须减去半宽 / 半高，使**视觉中心**落在锚点 |

### 调试技巧

- **验证帧序列**：在 `runAlgorithm()` 返回前打印 `m_frames.size()`。
- **单帧调试**：在 `renderFrame()` 入口打印 `frame.type` 与 `frame.explanation`。
- **动画锁测试**：正常播放应流畅；点击「上一步」应瞬间重绘无延迟。

---

## 关键文件

- src/ui/MainWindow.cpp：界面和帧播放状态管理
- src/ui/UiTheme.h：设计令牌
- src/ui/UiFonts.h：字体工厂（字符集唯一入口）
- src/ui/widgets/：自研控件库
- src/core/ViewportFitter.h：视口居中与缩放
- src/render/SceneGrid.h：对齐网格
- src/render/CartesianElements.h：坐标系引擎与图元
- src/modules/IModule.cpp：共享动画实现
- src/modules/TarjanModule.cpp：图论示例模块
- CMakeLists.txt：唯一正式应用目标与源文件清单

已知问题与修复记录见 docs/BugLog.md。
模块完成度与未决问题见 docs/ModuleStatus.md。
批次变更历史见 docs/ChangeLog.md。
协作方式与交接规则见 docs/Collaboration.md。
