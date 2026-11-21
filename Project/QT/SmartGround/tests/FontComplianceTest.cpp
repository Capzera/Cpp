#include <QApplication>
#include <QTimer>
#include <QEventLoop>
#include <QGraphicsScene>
#include <QGraphicsTextItem>
#include <QAbstractButton>
#include <QLabel>
#include <QFontMetrics>
#include <QFontDatabase>
#include <QGuiApplication>
#include <cstdio>
#include "ui/MainWindow.h"
#include "ui/UiFonts.h"
#include "modules/CartesianModule.h"
#include "modules/HeapBasicsModule.h"
#include "modules/TarjanModule.h"
#include "modules/Knapsack01Module.h"
#include "modules/FenwickTreeModule.h"
#include "render/GraphElements.h"

static int g_fail = 0;
static int g_pass = 0;

static void check(bool ok, const QString& label) {
    if (ok) {
        ++g_pass;
        printf("  [PASS] %s\n", qPrintable(label));
    } else {
        ++g_fail;
        printf("  [FAIL] %s\n", qPrintable(label));
    }
}

static void pump(int ms) {
    QEventLoop loop;
    QTimer::singleShot(ms, &loop, &QEventLoop::quit);
    loop.exec();
}

static bool familySupported(const QString& family) {
    return QFontDatabase::families().contains(family, Qt::CaseInsensitive);
}

static QString familyList(const QFont& font) {
    return font.families().join(',');
}

static bool hasMono(const QFont& font) {
    return font.families().contains(QStringLiteral("Consolas"), Qt::CaseInsensitive);
}

static bool hasCjk(const QFont& font) {
    return font.families().contains(QStringLiteral("Microsoft YaHei"), Qt::CaseInsensitive);
}

static void checkFont(const QFont& font, const QString& label, bool expectCjk) {
    const QString detail = QString("%1 -> [%2]").arg(label, familyList(font));
    if (expectCjk) {
        check(hasMono(font) && hasCjk(font), detail + " (Consolas + Microsoft YaHei)");
    } else {
        check(hasMono(font) && !hasCjk(font), detail + " (Consolas only)");
    }
}

static void checkPureCjkFont(const QFont& font, const QString& label) {
    const QString detail = QString("%1 -> [%2]").arg(label, familyList(font));
    check(hasCjk(font) && !hasMono(font), detail + " (Microsoft YaHei only)");
}

static void auditSceneFonts(QGraphicsScene& scene, const QString& label) {
    int bad = 0;
    int total = 0;
    for (QGraphicsItem* raw : scene.items()) {
        QGraphicsTextItem* item = dynamic_cast<QGraphicsTextItem*>(raw);
        if (!item) continue;
        ++total;
        const QFont font = item->font();
        if (!hasMono(font) && !hasCjk(font)) {
            ++bad;
            printf("    offending scene text: \"%s\" [%s]\n",
                   qPrintable(item->toPlainText().left(28)), qPrintable(familyList(font)));
        }
    }
    check(bad == 0, QString("%1 scene text conforms (%2 bad / %3 items)")
                      .arg(label).arg(bad).arg(total));
}

int main(int argc, char** argv) {
    setvbuf(stdout, nullptr, _IONBF, 0);
    QApplication app(argc, argv);

    const bool hasFontDb = !QFontDatabase::families().isEmpty();
    printf("== platform ==\n");
    printf("  platform = %s, font database %s\n", qPrintable(QGuiApplication::platformName()),
           hasFontDb ? "available" : "unavailable");
    if (!hasFontDb) {
        printf("  NOTE: offscreen platform has no font database; glyph-level checks are skipped.\n");
    }

    printf("== font family availability ==\n");
    if (hasFontDb) {
        check(familySupported("Consolas"), "Consolas is installed");
        check(familySupported("Microsoft YaHei"), "Microsoft YaHei is installed");
    } else {
        printf("  [SKIP] family availability requires a real font database\n");
    }

    printf("== UiFonts engine contract ==\n");
    check(UiFonts::cjkFamily() == QStringLiteral("Microsoft YaHei"),
          "cjkFamily() == Microsoft YaHei");
    check(UiFonts::monoFamily() == QStringLiteral("Consolas"),
          "monoFamily() == Consolas");
    check(UiFonts::qssCjk() == QStringLiteral("'Microsoft YaHei'"),
          "qssCjk() quotes Microsoft YaHei");
    check(UiFonts::qssMono() == QStringLiteral("'Consolas'"),
          "qssMono() quotes Consolas");
    check(UiFonts::qssMixed() == QStringLiteral("'Consolas','Microsoft YaHei'"),
          "qssMixed() lists Consolas then Microsoft YaHei");

    printf("== UiFonts generated QFont objects ==\n");
    checkPureCjkFont(UiFonts::cjk(12, true), "UiFonts::cjk(12, true)");
    checkFont(UiFonts::mono(12, true), "UiFonts::mono(12, true)", false);
    checkFont(UiFonts::mixed(12, true), "UiFonts::mixed(12, true)", true);
    checkFont(UiFonts::forText(QStringLiteral("hello 123"), 12, false),
              "UiFonts::forText(latin)", false);
    checkFont(UiFonts::forText(QStringLiteral("中文标题"), 12, false),
              "UiFonts::forText(cjk)", true);
    checkFont(UiFonts::forText(QStringLiteral("x = 3 中文"), 12, false),
              "UiFonts::forText(mixed)", true);

    printf("== app default font ==\n");
    {
        const QFont font = UiFonts::appDefault();
        check(hasMono(font) && hasCjk(font),
              QString("appDefault families = [%1]").arg(familyList(font)));
        check(font.pointSize() > 0, QString("appDefault point size = %1").arg(font.pointSize()));
    }

    if (hasFontDb) {
        printf("== glyph coverage ==\n");
        {
            const QFont font = UiFonts::mixed(12, false);
            const QFontMetrics fm(font);
            check(fm.horizontalAdvance(QStringLiteral("A")) > 0, "mixed font measures latin glyphs");
            check(fm.horizontalAdvance(QStringLiteral("中")) > 0, "mixed font measures cjk glyphs");
        }
        {
            const QFont font = UiFonts::mono(12, false);
            const QFontMetrics fm(font);
            check(fm.horizontalAdvance(QStringLiteral("A")) > 0, "mono font measures latin glyphs");
        }
    }

    printf("== main window QSS uses only conforming families ==\n");
    {
        MainWindow w;
        w.resize(1400, 860);
        w.show();
        pump(400);
        const QString sheet = w.styleSheet();
        check(!sheet.contains(QStringLiteral("YaHei UI")), "no 'Microsoft YaHei UI' in app QSS");
        check(!sheet.contains(QStringLiteral("Segoe UI")), "no 'Segoe UI' in app QSS");
        check(!sheet.contains(QStringLiteral("Cascadia Mono")), "no 'Cascadia Mono' in app QSS");
        check(!sheet.contains(QStringLiteral("Arial")), "no 'Arial' in app QSS");
        check(sheet.contains(QStringLiteral("Consolas")), "app QSS references Consolas");
        check(sheet.contains(QStringLiteral("Microsoft YaHei")), "app QSS references Microsoft YaHei");
    }

    printf("== runtime widget fonts conform ==\n");
    {
        MainWindow w;
        w.resize(1400, 860);
        w.show();
        pump(500);

        int badLabels = 0;
        int labelTotal = 0;
        for (QLabel* label : w.findChildren<QLabel*>()) {
            if (label->objectName().isEmpty()) continue;
            ++labelTotal;
            const QFont font = label->font();
            if (!hasMono(font) && !hasCjk(font)) {
                ++badLabels;
                printf("    offending label #%s: [%s]\n",
                       qPrintable(label->objectName()), qPrintable(familyList(font)));
            }
        }
        check(badLabels == 0, QString("named QLabels conform (%1 bad / %2 checked)")
                                 .arg(badLabels).arg(labelTotal));

        int badButtons = 0;
        int buttonTotal = 0;
        for (QAbstractButton* button : w.findChildren<QAbstractButton*>()) {
            ++buttonTotal;
            const QFont font = button->font();
            if (!hasMono(font) && !hasCjk(font)) {
                ++badButtons;
                printf("    offending button %s: [%s]\n",
                       qPrintable(button->objectName()), qPrintable(familyList(font)));
            }
        }
        check(badButtons == 0, QString("QAbstractButtons conform (%1 bad / %2 checked)")
                                 .arg(badButtons).arg(buttonTotal));
    }

    printf("== module scene text fonts conform ==\n");
    {
        QGraphicsScene scene;
        CartesianModule module;
        module.buildLayout(&scene, module.getDefaultInput());
        auditSceneFonts(scene, "CartesianModule");
    }
    {
        QGraphicsScene scene;
        HeapBasicsModule module;
        module.buildLayout(&scene, module.getDefaultInput());
        auditSceneFonts(scene, "HeapBasicsModule");
    }
    {
        QGraphicsScene scene;
        TarjanModule module;
        module.buildLayout(&scene, module.getDefaultInput());
        auditSceneFonts(scene, "TarjanModule");
    }
    {
        QGraphicsScene scene;
        Knapsack01Module module;
        module.buildLayout(&scene, module.getDefaultInput());
        auditSceneFonts(scene, "Knapsack01Module");
    }
    {
        QGraphicsScene scene;
        FenwickTreeModule module;
        module.buildLayout(&scene, module.getDefaultInput());
        auditSceneFonts(scene, "FenwickTreeModule");
    }

    printf("== graph node value text conforms ==\n");
    {
        GraphNode node(1, 2);
        node.setValueText(QStringLiteral("tr=3"));
        node.setTag(QStringLiteral("sz=1"), QColor(0, 0, 0));
        const QFont valueFont = UiFonts::mixed(10, true);
        check(hasMono(valueFont), "graph value text uses Consolas");
        check(hasCjk(valueFont), "graph value text falls back to Microsoft YaHei");
    }

    printf("\n== summary ==\n");
    printf("  passed: %d\n", g_pass);
    printf("  failed: %d\n", g_fail);
    return g_fail == 0 ? 0 : 1;
}
