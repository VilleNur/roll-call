import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as K
import org.kde.plasma.components as C
// A title over a group of rows. With `folds` a click shows or hides them.
MouseArea {
    id: section
    property string title: ""
    property bool folds: false
    property bool open: !folds
    default property alias extra: side.data
    Layout.fillWidth: true
    implicitHeight: line.implicitHeight + K.Units.smallSpacing
    enabled: folds
    cursorShape: folds ? Qt.PointingHandCursor : Qt.ArrowCursor
    onClicked: open = !open
    Accessible.role: folds ? Accessible.Button : Accessible.Heading
    Accessible.name: title
    activeFocusOnTab: folds
    Keys.onSpacePressed: if (folds) open = !open
    Keys.onReturnPressed: if (folds) open = !open
    RowLayout {
        id: line
        width: parent.width
        anchors.verticalCenter: parent.verticalCenter
        spacing: K.Units.smallSpacing
        K.Icon {
            visible: section.folds
            source: section.open ? "arrow-down" : "arrow-right"
            Layout.preferredWidth: K.Units.iconSizes.small; Layout.preferredHeight: K.Units.iconSizes.small
        }
        C.Label { text: section.title; font.bold: true; textFormat: Text.PlainText; Layout.fillWidth: true; elide: Text.ElideRight; font.underline: section.activeFocus }
        RowLayout { id: side; enabled: true }
    }
}
