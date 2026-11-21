#ifndef QUICKSORTMODULE_H
#define QUICKSORTMODULE_H
#include "IModule.h"
#include "render/GraphElements.h"
#include <vector>
#include <map>
#include <QObject>
#include <QPointer>
#include <QGraphicsObject>

class QuickSortRibbonCapsule : public QGraphicsObject {
    Q_OBJECT
public:
    enum { Type = UserType + 40 };
    int type() const override { return Type; }
    QuickSortRibbonCapsule(const QString& text, const QColor& fill, const QColor& edge, int intervalLen);
    void setFill(const QColor& c);
    double intervalWidth() const { return m_w; }
    QRectF boundingRect() const override;
    void paint(QPainter* painter, const QStyleOptionGraphicsItem*, QWidget*) override;
private:
    QString m_text;
    QColor m_fill;
    QColor m_edge;
    double m_w = 68.0;
    double m_h = 34.0;
};

class QuickSortPivotBadge : public QGraphicsObject {
    Q_OBJECT
public:
    enum { Type = UserType + 41 };
    int type() const override { return Type; }
    explicit QuickSortPivotBadge(const QColor& fill);
    void setText(const QString& text);
    void setFill(const QColor& c);
    double badgeWidth() const { return m_w; }
    QRectF boundingRect() const override;
    void paint(QPainter* painter, const QStyleOptionGraphicsItem*, QWidget*) override;
private:
    QString m_text;
    QColor m_fill;
    double m_w = 74.0;
};

class QuickSortModule : public QObject, public IModule {
	Q_OBJECT
public:
	QuickSortModule();
	QString getModuleName() const override;
	QString getDefaultInput() const override;
	void buildLayout(QGraphicsScene* scene, const QString& inputData) override;
	std::vector<AnimFrame> runAlgorithm() override;
    void renderFrame(const AnimFrame& frame) override;
    void reset() override;

    void releaseSceneItems() override;
    QString getInputHint() const override;
    bool supportsLiveEditing() const override { return true; }
    const std::map<int, ArrayBlock*>& blocks() const { return m_blocks; }
    std::vector<QuickSortRibbonCapsule*> ribbonCapsules() const;
    const std::vector<std::pair<int, int>>& ribbonStack() const { return m_ribbonStack; }
    QuickSortPivotBadge* pivotBadge() const { return m_badge.data(); }
    PointerBlock* pointerI() const { return m_ptrI; }
    PointerBlock* pointerJ() const { return m_ptrJ; }
    std::vector<int> lockedIndices() const { return m_locked; }
    double cellCenterX(int index) const { return m_startX + index * kCellW + kCellW / 2.0; }
private:
	void quickSort(std::vector<int>& arr, int l, int r, int depth);

    static constexpr int kArrayY = 300;
    static constexpr int kRibbonY = 124;
    static constexpr int kPointerY = 390;
    static constexpr int kConclusionY = 640;
    static constexpr double kCellW = 60.0;
    static constexpr double kCellH = 40.0;
    static constexpr double kPointerRowX = 700.0;
    static constexpr double kShaftI = 28.0;
    static constexpr double kShaftJ = 44.0;
    static constexpr int kBatchThreshold = 3;
    static constexpr int kBatchStepMs = 200;
    static constexpr int kBatchMaxMs = 900;

    QColor qIdle() const;
    QColor qFocus() const;
    QColor qLocked() const;
    QColor qRibbonTop() const;
    QColor qRibbonParent() const;
    QColor qPivot() const;
    QColor qMuted() const;

    void rebuildRibbon(const std::vector<std::pair<int, int>>& stack, int topIndex);
    void clearRibbon();
    void placeBadge(int index, bool visible);
    void moveBadgeTo(int index, int duration);
    void fadeBadge(int duration);
    void movePointerTo(int which, int index, int duration);
    void setLockMark(int index, bool on);
    void paintCell(int index, const QColor& color, bool withLock);
    void applyFrameEnd(int index);

	std::vector<AnimFrame> m_frames;
	std::map<int, ArrayBlock*> m_blocks;
	QGraphicsTextItem* m_mathText;
	QGraphicsTextItem* m_conclusionText;
	int m_startX;
    std::vector<int> m_data;
	
	PointerBlock* m_ptrI;
	PointerBlock* m_ptrJ;
	ArrayBlock* m_pivotBlock;
    QPointer<QuickSortPivotBadge> m_badge;
    std::vector<QPointer<QuickSortRibbonCapsule>> m_capsules;
    std::vector<std::pair<int, int>> m_ribbonStack;
    std::vector<int> m_locked;
    int m_compareCount = 0;
    int m_swapCount = 0;
};
#endif
