#include "QuickSortModule.h"
#include <QRegularExpression>
#include <QPropertyAnimation>
#include <QVariantAnimation>
#include <QPointer>
#include <QFont>
#include <QPainter>
#include <QTimer>
#include "ui/UiFonts.h"

namespace {
constexpr double kRibbonGap = 10.0;
constexpr double kRibbonBaseW = 40.0;
constexpr double kRibbonPerCell = 14.0;
constexpr double kRibbonCapsuleH = 34.0;
constexpr double kBadgeH = 26.0;
constexpr double kBadgeW = 74.0;
constexpr double kBadgePadX = 12.0;
constexpr double kBadgeGapY = 44.0;
}

QuickSortRibbonCapsule::QuickSortRibbonCapsule(const QString& text, const QColor& fill, const QColor& edge, int intervalLen)
    : m_text(text), m_fill(fill), m_edge(edge) {
    setZValue(20);
    m_w = kRibbonBaseW + qMax(1, intervalLen) * kRibbonPerCell;
}

void QuickSortRibbonCapsule::setFill(const QColor& c) {
    if (m_fill == c) return;
    prepareGeometryChange();
    m_fill = c;
    update();
}

QRectF QuickSortRibbonCapsule::boundingRect() const {
    return QRectF(0, 0, m_w, kRibbonCapsuleH);
}

void QuickSortRibbonCapsule::paint(QPainter* painter, const QStyleOptionGraphicsItem*, QWidget*) {
    painter->setRenderHint(QPainter::Antialiasing);
    const QRectF r = boundingRect().adjusted(0.5, 0.5, -0.5, -0.5);
    painter->setBrush(m_fill);
    painter->setPen(QPen(m_edge, 1.4));
    painter->drawRoundedRect(r, 9.0, 9.0);
    painter->setPen(QColor(70, 62, 118));
    painter->setFont(UiFonts::mono(12, true));
    painter->drawText(r, Qt::AlignCenter, m_text);
}

QuickSortPivotBadge::QuickSortPivotBadge(const QColor& fill) : m_fill(fill) {
    setZValue(22);
    const QFontMetrics fm(UiFonts::mono(12, true));
    m_w = qMax(kBadgeW, fm.horizontalAdvance(m_text) + kBadgePadX * 2.0);
}

void QuickSortPivotBadge::setText(const QString& text) {
    if (m_text == text) return;
    prepareGeometryChange();
    m_text = text;
    const QFontMetrics fm(UiFonts::mono(12, true));
    m_w = qMax(kBadgeW, fm.horizontalAdvance(text) + kBadgePadX * 2.0);
    update();
}

void QuickSortPivotBadge::setFill(const QColor& c) {
    if (m_fill == c) return;
    prepareGeometryChange();
    m_fill = c;
    update();
}

QRectF QuickSortPivotBadge::boundingRect() const {
    return QRectF(0, 0, m_w, kBadgeH);
}

void QuickSortPivotBadge::paint(QPainter* painter, const QStyleOptionGraphicsItem*, QWidget*) {
    painter->setRenderHint(QPainter::Antialiasing);
    const QRectF r = boundingRect().adjusted(0.5, 0.5, -0.5, -0.5);
    painter->setBrush(m_fill);
    painter->setPen(QPen(m_fill.darker(140), 1.4));
    painter->drawRoundedRect(r, 8.0, 8.0);
    painter->setPen(QColor(255, 255, 255));
    painter->setFont(UiFonts::mono(12, true));
    painter->drawText(r, Qt::AlignCenter, m_text);
}

QuickSortModule::QuickSortModule()
    : m_mathText(nullptr), m_conclusionText(nullptr), m_startX(0),
      m_ptrI(nullptr), m_ptrJ(nullptr), m_pivotBlock(nullptr), m_badge(nullptr) {}

QString QuickSortModule::getModuleName() const { return "快速排序"; }
QString QuickSortModule::getDefaultInput() const { return "10\n6 1 2 7 9 3 4 5 10 8"; }
QString QuickSortModule::getInputHint() const {
    return "第一行输入一个正整数 n，表示数组长度\n"
           "第二行输入 n 个整数，即待排序的数组";
}

QColor QuickSortModule::qIdle() const { return QColor(206, 218, 234); }
QColor QuickSortModule::qFocus() const { return QColor(245, 185, 66); }
QColor QuickSortModule::qLocked() const { return QColor(92, 192, 138); }
QColor QuickSortModule::qRibbonTop() const { return QColor(142, 143, 199); }
QColor QuickSortModule::qRibbonParent() const { return QColor(234, 224, 244); }
QColor QuickSortModule::qPivot() const { return QColor(124, 107, 214); }
QColor QuickSortModule::qMuted() const { return QColor(154, 164, 178); }

void QuickSortModule::buildLayout(QGraphicsScene* scene, const QString& inputData) {
    m_scene = scene; m_blocks.clear(); m_frames.clear(); m_data.clear();
    m_ptrI = nullptr; m_ptrJ = nullptr; m_pivotBlock = nullptr; m_badge = nullptr;
    clearRibbon();
    m_ribbonStack.clear();
    m_locked.clear();

    QStringList items = inputData.split(QRegularExpression("\\s+"), Qt::SkipEmptyParts);
    if (items.isEmpty()) return;
    int n = items[0].toInt();
    for (int i = 1; i <= n && i < items.size(); ++i) m_data.push_back(items[i].toInt());
    n = m_data.size();
    m_startX = 400 - (n * 60) / 2;

    m_mathText = createScriptText(m_scene, "");
    m_mathText->setFont(UiFonts::mixed(18, true));
    m_mathText->setDefaultTextColor(QColor(180, 50, 50));
    m_mathText->setPos(300, 18);

    m_conclusionText = createStatusText(m_scene, "");
    m_conclusionText->setFont(UiFonts::mixed(16, true));
    m_conclusionText->setDefaultTextColor(QColor(40, 140, 70));
    m_conclusionText->setPos(300, kConclusionY);

    for (int i = 0; i < n; ++i) {
        ArrayBlock* block = new ArrayBlock(i, m_data[i]);
        m_scene->addItem(block);
        block->setPos(m_startX + i * kCellW, kArrayY);
        m_blocks[i] = block;
        registerArraySlot(block, "a", i);
    }

    m_badge = new QuickSortPivotBadge(qPivot());
    m_badge->setText("pivot");
    m_badge->setPos(0, 0);
    m_badge->setVisible(false);
    m_scene->addItem(m_badge.data());

    m_ptrI = new PointerBlock("i", QColor(220, 50, 50));
    m_ptrI->setShaftLength(kShaftI);
    m_ptrI->setDirection(PointerBlock::Up);
    m_ptrI->setPos(m_startX + kCellW / 2.0, kArrayY + kCellH + 2.0);
    m_ptrI->setOpacity(0);
    m_ptrI->setProperty("logical_pos", -1);
    m_scene->addItem(m_ptrI);

    m_ptrJ = new PointerBlock("j", QColor(50, 150, 220));
    m_ptrJ->setShaftLength(kShaftJ);
    m_ptrJ->setDirection(PointerBlock::Up);
    m_ptrJ->setPos(m_startX + kCellW / 2.0, kArrayY + kCellH + 2.0);
    m_ptrJ->setOpacity(0);
    m_ptrJ->setProperty("logical_pos", -2);
    m_scene->addItem(m_ptrJ);
}

std::vector<AnimFrame> QuickSortModule::runAlgorithm() {
    m_frames.clear();
    int n = m_data.size();
    for (int i = 0; i < n; ++i) m_data[i] = liveValue("a", i, m_data[i]);
    std::vector<int> arr = m_data;
    m_compareCount = 0;
    m_swapCount = 0;

    m_frames.push_back({ActionType::QS_RESET, -1, 0, 0, 0, {}, "初始化序列",
                        QString("对 %1 个元素做快速排序").arg(n)});
    quickSort(arr, 0, n - 1, 1);
    m_frames.push_back({ActionType::QS_DONE, -1, 0, m_compareCount, m_swapCount, {},
                        QString("排序完成"), QString("")});

    return m_frames;
}

void QuickSortModule::quickSort(std::vector<int>& arr, int l, int r, int depth) {
    if (l > r) return;

    m_frames.push_back({ActionType::QS_PUSH, l, r, depth, 0, {},
                        QString("进入第 %1 层：处理区间 [%2, %3]").arg(depth).arg(l + 1).arg(r + 1),
                        QString("quickSort(a, %1, %2)").arg(l + 1).arg(r + 1)});

    if (l == r) {
        m_frames.push_back({ActionType::QS_LOCK, l, l, arr[l], 1, {},
                            QString("区间只剩 1 个元素，基准就地锁定在位置 %1").arg(l + 1),
                            QString("a[%1] 天然有序，直接锁定").arg(l + 1)});
        m_frames.push_back({ActionType::QS_POP, l, r, depth, 0, {},
                            QString("返回上一层"), QString("")});
        return;
    }

    const int pivot = arr[l];
    m_frames.push_back({ActionType::QS_PIVOT, l, l, pivot, 0, {},
                        QString("取区间首元素 a[%1]=%2 作为基准值").arg(l + 1).arg(pivot),
                        QString("pivot = a[%1] = %2").arg(l + 1).arg(pivot)});

    int i = l, j = r;
    m_frames.push_back({ActionType::QS_CURSOR, 0, i, 0, 0, {},
                        QString("左游标 i 指向 %1").arg(i + 1), QString("i = %1").arg(i + 1)});
    m_frames.push_back({ActionType::QS_CURSOR, 1, j, 0, 0, {},
                        QString("右游标 j 指向 %1").arg(j + 1), QString("j = %1").arg(j + 1)});

    while (i < j) {
        int run = 0;
        const int jStart = j;
        while (i < j && arr[j] >= pivot) {
            run++;
            j--;
        }
        if (run > 0) {
            const bool batch = run >= kBatchThreshold;
            const int last = j;
            m_frames.push_back({ActionType::QS_CMP_J, jStart, last, arr[jStart], run, {},
                                batch ? QString("a[%1..%2] 都 >= pivot，j 连续左移 %3 格")
                                        : QString("a[%1]=%2 >= pivot，j 左移").arg(jStart + 1).arg(arr[jStart]),
                                batch ? QString("连续跳过 %1 格").arg(run) : QString("")});
            if (batch) {
                m_frames.push_back({ActionType::QS_CURSOR, 1, last, 0, 0, {},
                                    QString("j 停在 %1").arg(last + 1), QString("j = %1").arg(last + 1)});
            }
            m_compareCount += run;
        }
        if (i < j) {
            m_frames.push_back({ActionType::QS_CMP_J, j, j, arr[j], 1, {},
                                QString("a[%1]=%2 < pivot，j 停下").arg(j + 1).arg(arr[j]),
                                QString("")});
            m_compareCount += 1;
        }

        run = 0;
        const int iStart = i;
        while (i < j && arr[i] <= pivot) {
            run++;
            i++;
        }
        if (run > 0) {
            const bool batch = run >= kBatchThreshold;
            const int last = i;
            m_frames.push_back({ActionType::QS_CMP_I, iStart, last, arr[iStart], run, {},
                                batch ? QString("a[%1..%2] 都 <= pivot，i 连续右移 %3 格")
                                        : QString("a[%1]=%2 <= pivot，i 右移").arg(iStart + 1).arg(arr[iStart]),
                                batch ? QString("连续跳过 %1 格").arg(run) : QString("")});
            if (batch) {
                m_frames.push_back({ActionType::QS_CURSOR, 0, last, 0, 0, {},
                                    QString("i 停在 %1").arg(last + 1), QString("i = %1").arg(last + 1)});
            }
            m_compareCount += run;
        }
        if (i < j) {
            m_frames.push_back({ActionType::QS_CMP_I, i, i, arr[i], 1, {},
                                QString("a[%1]=%2 > pivot，i 停下").arg(i + 1).arg(arr[i]),
                                QString("")});
            m_compareCount += 1;
            m_frames.push_back({ActionType::QS_SWAP, i, j, arr[i], arr[j], {},
                                QString("跨界互换：交换 a[%1] 与 a[%2]").arg(i + 1).arg(j + 1),
                                QString("swap(a[%1], a[%2])").arg(i + 1).arg(j + 1)});
            std::swap(arr[i], arr[j]);
            m_swapCount += 1;
        }
    }

    m_frames.push_back({ActionType::QS_MEET, i, i, arr[i], 0, {},
                        QString("i 与 j 在位置 %1 相遇").arg(i + 1),
                        QString("i == j == %1").arg(i + 1)});

    if (l != i) {
        const int oldMidValue = arr[i];
        m_frames.push_back({ActionType::QS_PIVOT_SWAP, i, l, pivot, oldMidValue, {},
                            QString("swap(a[%1], a[%2])：基准值 %3 飞向相遇格，原值 %4 飞回原位")
                                .arg(l + 1).arg(i + 1).arg(pivot).arg(oldMidValue),
                            QString("swap(a[%1], a[%2])").arg(l + 1).arg(i + 1)});
        std::swap(arr[l], arr[i]);
        m_swapCount += 1;
    }

    m_frames.push_back({ActionType::QS_LOCK, i, i, arr[i], 0, {},
                        QString("基准值 %1 已永久锁定在位置 %2").arg(arr[i]).arg(i + 1),
                        QString("a[%1] 位置确定").arg(i + 1)});

    quickSort(arr, l, i - 1, depth + 1);
    quickSort(arr, i + 1, r, depth + 1);

    m_frames.push_back({ActionType::QS_POP, l, r, depth, 0, {},
                        QString("返回上一层"), QString("")});
}

void QuickSortModule::rebuildRibbon(const std::vector<std::pair<int, int>>& stack, int topIndex) {
    clearRibbon();
    double x = 300.0;
    for (size_t idx = 0; idx < stack.size(); ++idx) {
        const bool isTop = (static_cast<int>(idx) == topIndex);
        const int l = stack[idx].first;
        const int r = stack[idx].second;
        const int len = r - l + 1;
        QPointer<QuickSortRibbonCapsule> cap(new QuickSortRibbonCapsule(
            QString("[%1..%2]").arg(l + 1).arg(r + 1),
            isTop ? qRibbonTop() : qRibbonParent(),
            isTop ? qRibbonTop().darker(140) : QColor(198, 205, 219),
            len));
        cap->setPos(x, kRibbonY);
        m_scene->addItem(cap.data());
        m_capsules.push_back(cap);
        x += kRibbonBaseW + len * kRibbonPerCell + kRibbonGap;
    }
}

void QuickSortModule::clearRibbon() {
    for (auto& cap : m_capsules) {
        if (cap.isNull()) continue;
        if (cap->scene()) cap->scene()->removeItem(cap.data());
        delete cap.data();
    }
    m_capsules.clear();
}

std::vector<QuickSortRibbonCapsule*> QuickSortModule::ribbonCapsules() const {
    std::vector<QuickSortRibbonCapsule*> out;
    out.reserve(m_capsules.size());
    for (const auto& cap : m_capsules) {
        if (!cap.isNull()) out.push_back(cap.data());
    }
    return out;
}

void QuickSortModule::placeBadge(int index, bool visible) {
    if (!m_badge) return;
    m_badge->setVisible(visible);
    if (!visible || index < 0) return;
    m_badge->setPos(cellCenterX(index) - m_badge->badgeWidth() / 2.0,
                    kArrayY - kBadgeGapY - kBadgeH);
}

void QuickSortModule::moveBadgeTo(int index, int duration) {
    if (!m_badge || index < 0) return;
    const QPointF target(cellCenterX(index) - m_badge->badgeWidth() / 2.0,
                         kArrayY - kBadgeGapY - kBadgeH);
    if (!m_animated) {
        m_badge->setPos(target);
        return;
    }
    QPointer<QuickSortPivotBadge> safe = m_badge;
    QPropertyAnimation* anim = new QPropertyAnimation(m_badge.data(), "pos");
    anim->setDuration(duration);
    anim->setStartValue(m_badge->pos());
    anim->setEndValue(target);
    anim->setEasingCurve(QEasingCurve::InOutQuad);
    QObject::connect(anim, &QPropertyAnimation::finished, [this, safe]() {
        if (!safe) return;
        safe->setVisible(true);
    });
    anim->start(QAbstractAnimation::DeleteWhenStopped);
}

void QuickSortModule::fadeBadge(int duration) {
    if (!m_badge) return;
    if (!m_animated) {
        m_badge->setVisible(false);
        m_badge->setOpacity(1.0);
        return;
    }
    QPointer<QuickSortPivotBadge> safe = m_badge;
    QPropertyAnimation* anim = new QPropertyAnimation(m_badge.data(), "opacity");
    anim->setDuration(duration);
    anim->setStartValue(m_badge->opacity());
    anim->setEndValue(0.0);
    anim->setEasingCurve(QEasingCurve::InOutQuad);
    QObject::connect(anim, &QPropertyAnimation::finished, [this, safe]() {
        if (!safe) return;
        safe->setVisible(false);
        safe->setOpacity(1.0);
    });
    anim->start(QAbstractAnimation::DeleteWhenStopped);
}

void QuickSortModule::movePointerTo(int which, int index, int duration) {
    PointerBlock* ptr = (which == 0) ? m_ptrI : m_ptrJ;
    if (!ptr || index < 0) return;
    if (ptr->opacity() < 1.0) ptr->setOpacity(1.0);
    ptr->setProperty("logical_pos", index);
    const QPointF target(m_startX + index * kCellW + kCellW / 2.0, kArrayY + kCellH + 2.0);
    playPointerMove(ptr, target, duration, QEasingCurve::InOutQuad);
}

void QuickSortModule::setLockMark(int index, bool on) {
    auto it = m_blocks.find(index);
    if (it == m_blocks.end()) return;
    ArrayBlock* cell = it->second;
    cell->setProperty("qs_locked", on);
    cell->update();
}

void QuickSortModule::paintCell(int index, const QColor& color, bool withLock) {
    auto it = m_blocks.find(index);
    if (it == m_blocks.end()) return;
    it->second->color = color;
    it->second->update();
    if (withLock) setLockMark(index, true);
}

void QuickSortModule::applyFrameEnd(int index) {
    auto it = m_blocks.find(index);
    if (it == m_blocks.end()) return;
    it->second->update();
}

void QuickSortModule::renderFrame(const AnimFrame& frame) {
    if (!m_mathText) return;
    setScriptText(m_mathText, frame.mathText.isEmpty() ? frame.explanation : frame.mathText);

    if (frame.type == ActionType::QS_RESET) {
        for (auto& p : m_blocks) {
            p.second->color = qIdle();
            p.second->setOpacity(1.0);
            p.second->value = m_data[p.first];
            p.second->showValue = true;
            p.second->setProperty("qs_locked", false);
            p.second->update();
        }
        clearRibbon();
        m_ribbonStack.clear();
        m_locked.clear();
        if (m_badge) { m_badge->setVisible(false); m_badge->setOpacity(1.0); }
        if (m_ptrI) { m_ptrI->setOpacity(0); m_ptrI->setProperty("logical_pos", -1); }
        if (m_ptrJ) { m_ptrJ->setOpacity(0); m_ptrJ->setProperty("logical_pos", -2); }
        if (m_conclusionText) setStatusText(m_conclusionText, "");
        return;
    }

    if (frame.type == ActionType::QS_PUSH) {
        m_ribbonStack.push_back({frame.u, frame.v});
        rebuildRibbon(m_ribbonStack, static_cast<int>(m_ribbonStack.size()) - 1);
        return;
    }

    if (frame.type == ActionType::QS_PIVOT) {
        if (m_badge) {
            m_badge->setText(QString("pivot = %1").arg(frame.val1));
            m_badge->setFill(qPivot());
            m_badge->setOpacity(1.0);
        }
        placeBadge(frame.u, true);
        paintCell(frame.u, qFocus(), false);
        return;
    }

    if (frame.type == ActionType::QS_CURSOR) {
        movePointerTo(frame.u, frame.v, 380);
        return;
    }

    if (frame.type == ActionType::QS_CMP_J || frame.type == ActionType::QS_CMP_I) {
        const int idx = frame.u;
        const int run = frame.val2;
        const bool isJ = (frame.type == ActionType::QS_CMP_J);
        if (run >= kBatchThreshold) {
            const int step = isJ ? -1 : 1;
            const int last = frame.v;
            const int total = qMin(run * kBatchStepMs, kBatchMaxMs);
            const int perStep = qMax(1, total / run);
            paintCell(idx, qFocus(), false);
            if (isJ) movePointerTo(1, last, total);
            else movePointerTo(0, last, total);
            if (m_animated) {
                for (int k = 1; k < run; ++k) {
                    const int cell = idx + step * k;
                    QTimer::singleShot(perStep * k, [this, cell]() {
                        paintCell(cell, qFocus(), false);
                    });
                }
            } else {
                for (int k = 1; k < run; ++k) {
                    paintCell(idx + step * k, qFocus(), false);
                }
            }
        } else {
            paintCell(idx, qFocus(), false);
            if (isJ) movePointerTo(1, idx, 380);
            else movePointerTo(0, idx, 380);
        }
        return;
    }

    if (frame.type == ActionType::QS_SWAP) {
        ArrayBlock* b1 = m_blocks.count(frame.u) ? m_blocks[frame.u] : nullptr;
        ArrayBlock* b2 = m_blocks.count(frame.v) ? m_blocks[frame.v] : nullptr;
        if (!b1 || !b2) return;
        std::swap(b1->value, b2->value);
        b1->showValue = true;
        b2->showValue = true;
        b1->update();
        b2->update();
        playSwapAnim(b1, b2, frame.val1, frame.val2);
        paintCell(frame.u, qFocus(), false);
        paintCell(frame.v, qFocus(), false);
        return;
    }

    if (frame.type == ActionType::QS_MEET) {
        paintCell(frame.u, qFocus(), false);
        movePointerTo(0, frame.u, 300);
        movePointerTo(1, frame.u, 300);
        return;
    }

    if (frame.type == ActionType::QS_PIVOT_SWAP) {
        const int mid = frame.u;
        const int origin = frame.v;
        ArrayBlock* midCell = m_blocks.count(mid) ? m_blocks[mid] : nullptr;
        ArrayBlock* originCell = m_blocks.count(origin) ? m_blocks[origin] : nullptr;
        if (!midCell || !originCell) return;

        const int pivotValue = frame.val1;
        const int oldValue = frame.val2;

        paintCell(mid, qFocus(), false);
        paintCell(origin, qIdle(), false);

        if (!m_animated) {
            midCell->value = pivotValue;
            midCell->customValue.clear();
            midCell->showValue = true;
            originCell->value = oldValue;
            originCell->customValue.clear();
            originCell->showValue = true;
            midCell->update();
            originCell->update();
            moveBadgeTo(mid, 380);
            return;
        }

        const QPointF pivotFrom = originCell->centerPos();
        const QPointF pivotTo = midCell->centerPos();
        const QPointF oldFrom = midCell->centerPos();
        const QPointF oldTo = originCell->centerPos();

        midCell->showValue = false;
        originCell->showValue = false;
        midCell->update();
        originCell->update();

        playValueArcFlight(pivotFrom, pivotTo, pivotValue, qFocus(), 460);
        playValueArcFlight(oldFrom, oldTo, oldValue, qMuted(), 460);

        QPointer<ArrayBlock> midSafe = midCell;
        QPointer<ArrayBlock> originSafe = originCell;
        QTimer::singleShot(460, this, [this, midSafe, originSafe, pivotValue, oldValue]() {
            if (!midSafe || !originSafe) return;
            midSafe->value = pivotValue;
            midSafe->customValue.clear();
            midSafe->showValue = true;
            midSafe->update();
            originSafe->value = oldValue;
            originSafe->customValue.clear();
            originSafe->showValue = true;
            originSafe->update();
        });

        moveBadgeTo(mid, 380);
        return;
    }

    if (frame.type == ActionType::QS_LOCK) {
        const int idx = frame.u;
        const bool baseCase = (frame.val2 == 1);
        paintCell(idx, qLocked(), true);
        if (std::find(m_locked.begin(), m_locked.end(), idx) == m_locked.end()) {
            m_locked.push_back(idx);
        }
        playCellLanding(m_blocks.count(idx) ? m_blocks[idx] : nullptr, qLocked(), 420);
        if (baseCase) {
            if (m_badge) m_badge->setVisible(false);
            return;
        }
        if (m_animated) {
            QTimer::singleShot(50, [this]() { fadeBadge(220); });
        } else {
            fadeBadge(220);
        }
        return;
    }

    if (frame.type == ActionType::QS_POP) {
        if (!m_ribbonStack.empty()) m_ribbonStack.pop_back();
        rebuildRibbon(m_ribbonStack, static_cast<int>(m_ribbonStack.size()) - 1);
        return;
    }

    if (frame.type == ActionType::QS_DONE) {
        for (auto& p : m_blocks) {
            p.second->color = qLocked();
            p.second->setOpacity(1.0);
            p.second->setProperty("qs_locked", true);
            p.second->update();
        }
        clearRibbon();
        m_ribbonStack.clear();
        if (m_badge) { m_badge->setVisible(false); m_badge->setOpacity(1.0); }
        if (m_ptrI) { m_ptrI->setOpacity(0); m_ptrI->setProperty("logical_pos", -1); }
        if (m_ptrJ) { m_ptrJ->setOpacity(0); m_ptrJ->setProperty("logical_pos", -2); }
        if (m_conclusionText) {
            setStatusText(m_conclusionText,
                          QString("排序完成 · 共比较 %1 次 · 交换 %2 次").arg(frame.val1).arg(frame.val2));
        }
        return;
    }
}

void QuickSortModule::reset() {
    m_blocks.clear(); m_frames.clear(); m_data.clear();
    m_ptrI = nullptr; m_ptrJ = nullptr; m_pivotBlock = nullptr; m_badge = nullptr;
    clearRibbon();
    m_ribbonStack.clear();
    m_locked.clear();
    m_mathText = nullptr;
    m_conclusionText = nullptr;
}

void QuickSortModule::releaseSceneItems() {
    clearRibbon();
    m_blocks.clear();
    m_ptrI = nullptr;
    m_ptrJ = nullptr;
    m_pivotBlock = nullptr;
    m_badge = nullptr;
    m_mathText = nullptr;
    m_conclusionText = nullptr;
}
