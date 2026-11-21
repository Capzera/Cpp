#include <QApplication>
#include "ui/MainWindow.h"
#include "ui/UiFonts.h"

int main(int argc, char *argv[]) {
    QApplication a(argc, argv);
    a.setStyle("Fusion");
    a.setFont(UiFonts::appDefault(a.font()));
    QCoreApplication::setOrganizationName("SmartGround");
    QCoreApplication::setApplicationName("SmartGround");

    MainWindow w;
    w.show();

    return a.exec();
}
