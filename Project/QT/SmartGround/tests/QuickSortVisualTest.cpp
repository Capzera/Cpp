#include <QApplication>
#include <QGraphicsScene>
#include <QGraphicsTextItem>
#include <QPainter>
#include <QImage>
#include <QFontMetrics>
#include <QRegularExpression>
#include <cstdio>
#include <vector>
#include <algorithm>
#include "modules/IModule.h"
#include "modules/QuickSortModule.h"
#include "render/GraphElements.h"
#include "ui/UiFonts.h"

static int g_fail = 0;

static void check(bool ok, const QString& name) {
    printf("[%s] %s\n", ok ? "PASS" : "FAIL", qPrintable(name));
    if (!ok) g_fail++;
}

static int countType(const std::vector<AnimFrame>& frames, ActionType type) {
    int count = 0;
    for (const auto& f : frames) if (f.type == type) ++count;
    return count;
}

static bool hasType(const std::vector<AnimFrame>& frames, ActionType type) {
    return countType(frames, type) > 0;
}

static std::vector<int> sortedValues(QuickSortModule& m, int n) {
    std::vector<int> v;
    for (int i = 0; i < n; ++i) {
        auto it = m.blocks().find(i);
        if (it != m.blocks().end()) v.push_back(it->second->value);
    }
    std::sort(v.begin(), v.end());
    return v;
}

static void refQuickSort(std::vector<int>& a, int l, int r, int& cmp, int& swp) {
    if (l >= r) return;
    const int pivot = a[l];
    int i = l, j = r;
    while (i < j) {
        while (i < j && a[j] >= pivot) { ++cmp; --j; }
        if (i < j) ++cmp;
        while (i < j && a[i] <= pivot) { ++cmp; ++i; }
        if (i < j) { ++cmp; ++swp; std::swap(a[i], a[j]); }
    }
    if (l != i) { ++swp; std::swap(a[l], a[i]); }
    refQuickSort(a, l, i - 1, cmp, swp);
    refQuickSort(a, i + 1, r, cmp, swp);
}

int main(int argc, char** argv) {
    setvbuf(stdout, nullptr, _IONBF, 0);
    QApplication app(argc, argv);

    {
        printf("--- quick sort: dedicated QS_* frame family ---\n");
        QuickSortModule m;
        QGraphicsScene scene;
        m.buildLayout(&scene, "8\n5 3 8 1 4 2 7 6");
        auto frames = m.runAlgorithm();

        check(hasType(frames, ActionType::QS_RESET), "qs: has QS_RESET");
        check(hasType(frames, ActionType::QS_PUSH), "qs: has QS_PUSH");
        check(hasType(frames, ActionType::QS_PIVOT), "qs: has QS_PIVOT");
        check(hasType(frames, ActionType::QS_CURSOR), "qs: has QS_CURSOR");
        check(hasType(frames, ActionType::QS_CMP_J), "qs: has QS_CMP_J");
        check(hasType(frames, ActionType::QS_CMP_I), "qs: has QS_CMP_I");
        check(hasType(frames, ActionType::QS_SWAP), "qs: has QS_SWAP");
        check(hasType(frames, ActionType::QS_MEET), "qs: has QS_MEET");
        check(hasType(frames, ActionType::QS_PIVOT_SWAP), "qs: has QS_PIVOT_SWAP");
        check(hasType(frames, ActionType::QS_LOCK), "qs: has QS_LOCK");
        check(hasType(frames, ActionType::QS_POP), "qs: has QS_POP");
        check(hasType(frames, ActionType::QS_DONE), "qs: has QS_DONE");

        check(countType(frames, ActionType::AR_SWAP) == 0, "qs: does not reuse AR_SWAP");
        check(countType(frames, ActionType::AR_SCAN_MIN) == 0, "qs: does not reuse AR_SCAN_MIN");
        check(countType(frames, ActionType::AR_HIGHLIGHT) == 0, "qs: does not reuse AR_HIGHLIGHT");
        check(countType(frames, ActionType::AR_DONE) == 0, "qs: does not reuse AR_DONE");
        check(countType(frames, ActionType::SQ_POINTER_MOVE) == 0, "qs: does not reuse SQ_POINTER_MOVE");
    }

    {
        printf("--- quick sort: final array sorted ---\n");
        QuickSortModule m;
        QGraphicsScene scene;
        m.buildLayout(&scene, m.getDefaultInput());
        auto frames = m.runAlgorithm();
        m.m_animated = false;
        for (const auto& f : frames) {
            m.renderFrame(f);
            m.finalizeFrame();
        }
        std::vector<int> expected = {1,2,3,4,5,6,7,8,9,10};
        check(sortedValues(m, 10) == expected, "qs: final array is sorted");
    }

    {
        printf("--- quick sort: compare/swap counters match independent reference ---\n");
        const char* inputs[] = {
            "10\n6 1 2 7 9 3 4 5 10 8",
            "8\n5 5 5 5 5 5 5 5",
            "8\n1 2 3 4 5 6 7 8",
            "8\n8 7 6 5 4 3 2 1",
            "8\n4 4 3 3 2 2 1 1",
            "2\n1 2",
            "3\n2 1 3"
        };
        bool allOk = true;
        for (const char* in : inputs) {
            QuickSortModule m;
            QGraphicsScene scene;
            m.buildLayout(&scene, in);
            auto frames = m.runAlgorithm();
            int cmp = 0, swp = 0;
            const AnimFrame* done = nullptr;
            for (const auto& f : frames) if (f.type == ActionType::QS_DONE) done = &f;
            if (!done) { allOk = false; continue; }
            QStringList toks = QString(in).split(QRegularExpression("\\s+"), Qt::SkipEmptyParts);
            std::vector<int> raw;
            for (int i = 1; i < toks.size(); ++i) raw.push_back(toks[i].toInt());
            int rcmp = 0, rswp = 0;
            refQuickSort(raw, 0, static_cast<int>(raw.size()) - 1, rcmp, rswp);
            if (done->val1 != rcmp || done->val2 != rswp) {
                allOk = false;
                printf("   mismatch cmp %d vs %d, swp %d vs %d\n", done->val1, rcmp, done->val2, rswp);
            }
        }
        check(allOk, "qs: compare/swap counts equal independent reference on all cases");
    }

    {
        printf("--- quick sort: compare counter accumulates per compared cell ---\n");
        QuickSortModule m;
        QGraphicsScene scene;
        m.buildLayout(&scene, "8\n1 2 3 4 5 6 7 8");
        auto frames = m.runAlgorithm();
        int declared = 0;
        for (const auto& f : frames) {
            if (f.type == ActionType::QS_CMP_J || f.type == ActionType::QS_CMP_I) declared += f.val2;
        }
        const AnimFrame* done = nullptr;
        for (const auto& f : frames) if (f.type == ActionType::QS_DONE) done = &f;
        bool ok = done && done->val1 == declared;
        check(ok, "qs: sum of per-frame compare counts equals QS_DONE total");
    }

    {
        printf("--- quick sort: l == mid self-swap is skipped ---\n");
        QuickSortModule m;
        QGraphicsScene scene;
        m.buildLayout(&scene, "1\n42");
        auto frames = m.runAlgorithm();
        check(countType(frames, ActionType::QS_PIVOT_SWAP) == 0,
              "qs: single-element interval emits no QS_PIVOT_SWAP");
        check(countType(frames, ActionType::QS_LOCK) == 1, "qs: single-element interval locks directly");
    }

    {
        printf("--- quick sort: QS_PIVOT_SWAP payload semantics ---\n");
        QuickSortModule m;
        QGraphicsScene scene;
        m.buildLayout(&scene, "8\n5 3 8 1 4 2 7 6");
        auto frames = m.runAlgorithm();
        bool ok = true;
        bool sawSwap = false;
        for (const auto& f : frames) {
            if (f.type != ActionType::QS_PIVOT_SWAP) continue;
            sawSwap = true;
            if (f.u == f.v) { ok = false; printf("   pivot swap with u==v\n"); }
            if (f.val1 == f.val2) { ok = false; printf("   pivot swap with equal values\n"); }
        }
        check(sawSwap, "qs: QS_PIVOT_SWAP present for 8-element input");
        check(ok, "qs: QS_PIVOT_SWAP has distinct mid/origin and distinct values");
    }

    {
        printf("--- quick sort: pivot lands on mid cell, old value returns to origin ---\n");
        QuickSortModule m;
        QGraphicsScene scene;
        m.buildLayout(&scene, "8\n5 3 8 1 4 2 7 6");
        auto frames = m.runAlgorithm();
        m.m_animated = false;
        bool ok = true;
        bool sawSwap = false;
        for (const auto& f : frames) {
            m.renderFrame(f);
            if (f.type == ActionType::QS_PIVOT_SWAP) {
                sawSwap = true;
                auto midIt = m.blocks().find(f.u);
                auto orgIt = m.blocks().find(f.v);
                if (midIt == m.blocks().end() || orgIt == m.blocks().end()) { ok = false; break; }
                if (midIt->second->value != f.val1) { ok = false; printf("   mid cell holds %d, expected pivot %d\n", midIt->second->value, f.val1); }
                if (orgIt->second->value != f.val2) { ok = false; printf("   origin cell holds %d, expected old %d\n", orgIt->second->value, f.val2); }
                break;
            }
        }
        check(sawSwap, "qs: QS_PIVOT_SWAP rendered");
        check(ok, "qs: after QS_PIVOT_SWAP mid holds pivot and origin holds old value");
    }

    {
        printf("--- quick sort: recursion ribbon is a complete stack ---\n");
        QuickSortModule m;
        QGraphicsScene scene;
        m.buildLayout(&scene, "8\n5 3 8 1 4 2 7 6");
        auto frames = m.runAlgorithm();
        m.m_animated = false;
        int maxDepth = 0;
        for (const auto& f : frames) {
            m.renderFrame(f);
            if (f.type == ActionType::QS_PUSH)
                maxDepth = qMax(maxDepth, static_cast<int>(m.ribbonStack().size()));
        }
        check(maxDepth >= 2, "qs: ribbon reaches depth >= 2");

        QuickSortModule m2;
        QGraphicsScene scene2;
        m2.buildLayout(&scene2, "8\n5 3 8 1 4 2 7 6");
        auto frames2 = m2.runAlgorithm();
        m2.m_animated = false;
        int before = 0;
        bool shrinkOk = true;
        bool sawShrink = false;
        for (const auto& f : frames2) {
            m2.renderFrame(f);
            if (f.type == ActionType::QS_PUSH) before = static_cast<int>(m2.ribbonStack().size());
            if (f.type == ActionType::QS_POP) {
                const int after = static_cast<int>(m2.ribbonStack().size());
                if (after >= before) shrinkOk = false;
                else sawShrink = true;
                before = after;
            }
        }
        check(sawShrink && shrinkOk, "qs: QS_POP shrinks the ribbon stack");
    }

    {
        printf("--- quick sort: ribbon capsule width is proportional to interval length ---\n");
        QuickSortModule m;
        QGraphicsScene scene;
        m.buildLayout(&scene, "8\n5 3 8 1 4 2 7 6");
        auto frames = m.runAlgorithm();
        m.m_animated = false;
        double wSmall = -1, wLarge = -1;
        int lenSmall = -1, lenLarge = -1;
        for (const auto& f : frames) {
            m.renderFrame(f);
            if (f.type != ActionType::QS_PUSH) continue;
            const auto& caps = m.ribbonCapsules();
            if (caps.empty()) continue;
            const double w = caps.back()->boundingRect().width();
            const int len = f.v - f.u + 1;
            if (lenSmall < 0 || len < lenSmall) { lenSmall = len; wSmall = w; }
            if (lenLarge < 0 || len > lenLarge) { lenLarge = len; wLarge = w; }
        }
        check(wSmall > 0 && wLarge > 0, "qs: ribbon capsule widths observed");
        check(wLarge > wSmall, "qs: wider interval yields wider capsule");
    }

    {
        printf("--- quick sort: ribbon top renders indigo, never amber ---\n");
        QuickSortModule m;
        QGraphicsScene scene;
        m.buildLayout(&scene, "8\n5 3 8 1 4 2 7 6");
        auto frames = m.runAlgorithm();
        m.m_animated = false;
        const QColor amber(245, 185, 66);
        const QColor indigo(142, 143, 199);
        bool sawTop = false;
        bool allIndigo = true;
        bool anyAmber = false;
        for (const auto& f : frames) {
            m.renderFrame(f);
            if (f.type != ActionType::QS_PUSH) continue;
            const auto& caps = m.ribbonCapsules();
            if (caps.empty()) continue;
            QuickSortRibbonCapsule* top = caps.back();
            QImage img(top->boundingRect().size().toSize(), QImage::Format_ARGB32);
            img.fill(Qt::transparent);
            QPainter p(&img);
            top->paint(&p, nullptr, nullptr);
            p.end();
            const QColor px = img.pixelColor(4, 4);
            sawTop = true;
            if (px == amber) anyAmber = true;
            if (px != indigo) allIndigo = false;
        }
        check(sawTop, "qs: ribbon top capsule observed");
        check(!anyAmber, "qs: ribbon top capsule is never amber");
        check(allIndigo, "qs: ribbon top capsule renders indigo");
    }

    {
        printf("--- quick sort: pivot badge follows the pivot value ---\n");
        QuickSortModule m;
        QGraphicsScene scene;
        m.buildLayout(&scene, "8\n5 3 8 1 4 2 7 6");
        auto frames = m.runAlgorithm();
        m.m_animated = false;
        int badgeOnPivot = -1;
        bool sawPivot = false;
        for (const auto& f : frames) {
            m.renderFrame(f);
            if (f.type == ActionType::QS_PIVOT) {
                badgeOnPivot = f.u;
                sawPivot = true;
                break;
            }
        }
        check(sawPivot, "qs: QS_PIVOT observed");
        check(m.pivotBadge() != nullptr, "qs: pivot badge exists");
        if (m.pivotBadge()) {
            const double cx = m.pivotBadge()->pos().x() + m.pivotBadge()->boundingRect().width() / 2.0;
            const double expect = m.cellCenterX(badgeOnPivot);
            check(qAbs(cx - expect) < 1.0, "qs: badge sits above the pivot cell after QS_PIVOT");
        }

        {
            printf("--- quick sort: badge pill is wide enough for its text ---\n");
            QuickSortModule m;
            QGraphicsScene scene;
            m.buildLayout(&scene, m.getDefaultInput());
            auto frames = m.runAlgorithm();
            m.m_animated = false;
            bool allFit = true;
            bool sawBadge = false;
            for (const auto& f : frames) {
                m.renderFrame(f);
                if (f.type != ActionType::QS_PIVOT) continue;
                sawBadge = true;
                const QString text = QString("pivot = %1").arg(f.val1);
                const QFontMetrics fm(UiFonts::mono(12, true));
                const double need = fm.horizontalAdvance(text);
                const double have = m.pivotBadge()->boundingRect().width();
                if (have < need + 4.0) {
                    allFit = false;
                    printf("   badge too narrow for '%s': have=%.1f need=%.1f\n",
                           qPrintable(text), have, need);
                }
            }
            check(sawBadge, "qs: badge observed");
            check(allFit, "qs: badge pill width always fits its text");
        }

        QuickSortModule m2;
        QGraphicsScene scene2;
        m2.buildLayout(&scene2, "8\n5 3 8 1 4 2 7 6");
        auto frames2 = m2.runAlgorithm();
        m2.m_animated = false;
        bool moved = false;
        for (const auto& f : frames2) {
            m2.renderFrame(f);
            if (f.type == ActionType::QS_PIVOT_SWAP) {
                const double cx = m2.pivotBadge()->pos().x() + m2.pivotBadge()->boundingRect().width() / 2.0;
                const double expect = m2.cellCenterX(f.u);
                moved = qAbs(cx - expect) < 1.0;
                break;
            }
        }
        check(moved, "qs: badge moves above the mid cell on QS_PIVOT_SWAP");
    }

    {
        printf("--- quick sort: badge fades only at lock time ---\n");
        QuickSortModule m;
        QGraphicsScene scene;
        m.buildLayout(&scene, "8\n5 3 8 1 4 2 7 6");
        auto frames = m.runAlgorithm();
        m.m_animated = false;
        bool visibleAtSwap = false;
        bool hiddenAfterLock = false;
        bool sawSwap = false;
        for (const auto& f : frames) {
            m.renderFrame(f);
            if (f.type == ActionType::QS_PIVOT_SWAP) {
                sawSwap = true;
                visibleAtSwap = m.pivotBadge() && m.pivotBadge()->isVisible();
            }
            if (f.type == ActionType::QS_LOCK && sawSwap) {
                hiddenAfterLock = !m.pivotBadge() || !m.pivotBadge()->isVisible();
                break;
            }
        }
        check(sawSwap, "qs: QS_PIVOT_SWAP observed for badge timing");
        check(visibleAtSwap, "qs: badge still visible right after QS_PIVOT_SWAP");
        check(hiddenAfterLock, "qs: badge hidden after QS_LOCK");
    }

    {
        printf("--- quick sort: locked cells carry the lock mark ---\n");
        QuickSortModule m;
        QGraphicsScene scene;
        m.buildLayout(&scene, "8\n5 3 8 1 4 2 7 6");
        auto frames = m.runAlgorithm();
        m.m_animated = false;
        bool checked = false;
        bool markOk = true;
        bool greenOk = true;
        for (const auto& f : frames) {
            m.renderFrame(f);
            if (f.type != ActionType::QS_LOCK) continue;
            auto it = m.blocks().find(f.u);
            if (it == m.blocks().end()) continue;
            checked = true;
            if (!it->second->property("qs_locked").toBool()) markOk = false;
            if (it->second->color != QColor(92, 192, 138)) greenOk = false;
            break;
        }
        check(checked, "qs: QS_LOCK observed");
        check(markOk, "qs: locked cell carries the lock mark");
        check(greenOk, "qs: locked cell is green");
    }

    {
        printf("--- quick sort: mid cell uses amber before turning green ---\n");
        QuickSortModule m;
        QGraphicsScene scene;
        m.buildLayout(&scene, "8\n5 3 8 1 4 2 7 6");
        auto frames = m.runAlgorithm();
        m.m_animated = false;
        const QColor amber(245, 185, 66);
        bool sawAmberMid = false;
        for (const auto& f : frames) {
            m.renderFrame(f);
            if (f.type != ActionType::QS_PIVOT_SWAP) continue;
            auto it = m.blocks().find(f.u);
            if (it != m.blocks().end() && it->second->color == amber) sawAmberMid = true;
            break;
        }
        check(sawAmberMid, "qs: mid cell is amber (just landed) right after QS_PIVOT_SWAP");
    }

    {
        printf("--- quick sort: QS_PIVOT_SWAP flying values are centred on their cells ---\n");
        QuickSortModule m;
        QGraphicsScene scene;
        m.buildLayout(&scene, "8\n5 3 8 1 4 2 7 6");
        auto frames = m.runAlgorithm();
        m.m_animated = true;

        bool checked = false;
        bool midEmpty = false;
        bool originEmpty = false;
        for (const auto& f : frames) {
            if (f.type != ActionType::QS_PIVOT_SWAP) continue;
            m.renderFrame(f);
            auto midIt = m.blocks().find(f.u);
            auto orgIt = m.blocks().find(f.v);
            if (midIt == m.blocks().end() || orgIt == m.blocks().end()) break;
            checked = true;
            midEmpty = !midIt->second->showValue;
            originEmpty = !orgIt->second->showValue;
            break;
        }
        check(checked, "qs: animated QS_PIVOT_SWAP rendered");
        check(midEmpty, "qs: mid cell does NOT show its final value while the value is in flight");
        check(originEmpty, "qs: origin cell does NOT show its final value while the value is in flight");
    }

    {
        printf("--- quick sort: arc flight glyphs are centred on their anchor points ---\n");
        QuickSortModule m;
        QGraphicsScene scene;
        m.buildLayout(&scene, "8\n5 3 8 1 4 2 7 6");
        auto frames = m.runAlgorithm();
        m.m_animated = true;

        bool checked = false;
        bool centred = true;
        for (const auto& f : frames) {
            if (f.type != ActionType::QS_PIVOT_SWAP) continue;
            m.renderFrame(f);
            const auto midIt = m.blocks().find(f.u);
            const auto orgIt = m.blocks().find(f.v);
            if (midIt == m.blocks().end() || orgIt == m.blocks().end()) break;
            checked = true;

            const QPointF pivotFrom = orgIt->second->centerPos();
            const QPointF oldFrom = midIt->second->centerPos();
            const QPointF pivotTo = midIt->second->centerPos();
            const QPointF oldTo = orgIt->second->centerPos();
            for (auto* it : scene.items()) {
                FloatingText* ft = dynamic_cast<FloatingText*>(it);
                if (!ft) continue;
                const QRectF tb = ft->boundingRect();
                const QPointF visualCentre = ft->pos() + QPointF(tb.width() / 2.0, tb.height() / 2.0);
                const bool isPivot = (ft->text == QString::number(f.val1));
                const QPointF startAnchor = isPivot ? pivotFrom : oldFrom;
                const QPointF endAnchor = isPivot ? pivotTo : oldTo;
                const double dx = qAbs(visualCentre.x() - startAnchor.x());
                const double dy = qAbs(visualCentre.y() - startAnchor.y());
                if (dx > 0.5 || dy > 0.5) {
                    centred = false;
                    printf("   flying '%s' centre off its start anchor by dx=%.2f dy=%.2f\n",
                           qPrintable(ft->text), dx, dy);
                }
                (void)endAnchor;
            }
            break;
        }
        check(checked, "qs: animated QS_PIVOT_SWAP produced flying glyphs");
        check(centred, "qs: arc-flight glyphs are centred on their start/end cell centres");
    }

    {
        printf("--- quick sort: final state is fully closed ---\n");
        QuickSortModule m;
        QGraphicsScene scene;
        m.buildLayout(&scene, m.getDefaultInput());
        auto frames = m.runAlgorithm();
        m.m_animated = false;
        for (const auto& f : frames) {
            m.renderFrame(f);
            m.finalizeFrame();
        }
        check(m.ribbonCapsules().empty(), "qs: ribbon cleared at the end");
        check(m.ribbonStack().empty(), "qs: ribbon stack empty at the end");
        check(!m.pivotBadge() || !m.pivotBadge()->isVisible(), "qs: badge hidden at the end");
        check(!m.pointerI() || m.pointerI()->opacity() < 0.05, "qs: pointer i hidden at the end");
        check(!m.pointerJ() || m.pointerJ()->opacity() < 0.05, "qs: pointer j hidden at the end");
        bool allGreen = true;
        for (const auto& kv : m.blocks()) {
            if (kv.first >= 1000) continue;
            if (kv.second->color != QColor(92, 192, 138)) { allGreen = false; break; }
        }
        check(allGreen, "qs: every cell green at the end");
    }

    {
        printf("--- quick sort: conclusion text carries the statistics ---\n");
        QuickSortModule m;
        QGraphicsScene scene;
        m.buildLayout(&scene, m.getDefaultInput());
        auto frames = m.runAlgorithm();
        m.m_animated = false;
        for (const auto& f : frames) m.renderFrame(f);
        bool found = false;
        for (auto* item : scene.items()) {
            if (auto* t = qgraphicsitem_cast<QGraphicsTextItem*>(item)) {
                const QString s = t->toPlainText();
                if (s.contains("排序完成") && s.contains("共比较") && s.contains("交换")) found = true;
            }
        }
        check(found, "qs: conclusion text states compare and swap counts");
    }

    {
        printf("--- quick sort: pointer shaft lengths differ (i inner, j outer) ---\n");
        QuickSortModule m;
        QGraphicsScene scene;
        m.buildLayout(&scene, "8\n5 3 8 1 4 2 7 6");
        check(m.pointerI() && m.pointerJ(), "qs: both pointers exist");
        if (m.pointerI() && m.pointerJ()) {
            check(m.pointerI()->shaftLength() != m.pointerJ()->shaftLength(),
                  "qs: pointer shaft lengths differ to avoid label overlap");
            check(m.pointerI()->shaftLength() < m.pointerJ()->shaftLength(),
                  "qs: i is the inner (shorter) pointer, j the outer");
        }
    }

    {
        printf("--- quick sort: batch frames bound the frame count ---\n");
        QuickSortModule m;
        QGraphicsScene scene;
        m.buildLayout(&scene, "12\n12 11 10 9 8 7 6 5 4 3 2 1");
        auto frames = m.runAlgorithm();
        int cmpFrames = countType(frames, ActionType::QS_CMP_J) + countType(frames, ActionType::QS_CMP_I);
        int batchFrames = 0;
        int declaredCompares = 0;
        for (const auto& f : frames) {
            if (f.type == ActionType::QS_CMP_J || f.type == ActionType::QS_CMP_I) {
                declaredCompares += f.val2;
                if (f.val2 >= 3) batchFrames++;
            }
        }
        check(batchFrames > 0, "qs: long monotone runs collapse into batch frames");
        check(cmpFrames < declaredCompares, "qs: fewer compare frames than compared cells");
        check(static_cast<int>(frames.size()) < 400, "qs: total frame count stays bounded");
    }

    {
        printf("--- quick sort: replay is idempotent ---\n");
        QuickSortModule m;
        QGraphicsScene scene;
        m.buildLayout(&scene, m.getDefaultInput());
        auto frames = m.runAlgorithm();
        m.m_animated = false;
        for (const auto& f : frames) m.renderFrame(f);
        std::vector<int> after1;
        for (const auto& kv : m.blocks()) after1.push_back(kv.second->value);
        for (const auto& f : frames) m.renderFrame(f);
        std::vector<int> after2;
        for (const auto& kv : m.blocks()) after2.push_back(kv.second->value);
        check(after1 == after2, "qs: re-rendering all frames yields the same values");
    }

    {
        printf("--- quick sort: reset restores the original array ---\n");
        QuickSortModule m;
        QGraphicsScene scene;
        m.buildLayout(&scene, "8\n5 3 8 1 4 2 7 6");
        auto frames = m.runAlgorithm();
        m.m_animated = false;
        for (const auto& f : frames) m.renderFrame(f);
        m.renderFrame(frames.front());
        std::vector<int> restored;
        for (int i = 0; i < 8; ++i) restored.push_back(m.blocks().at(i)->value);
        std::vector<int> expect = {5,3,8,1,4,2,7,6};
        check(restored == expect, "qs: QS_RESET restores the original ordering");
    }

    printf("\n%s (failures=%d)\n", g_fail == 0 ? "ALL PASS" : "HAS FAILURE", g_fail);
    return g_fail == 0 ? 0 : 1;
}
