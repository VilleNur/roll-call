import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as K
import org.kde.plasma.components as C
import "logic.js" as Logic

// What was updated and when. Made only while it is open.
ListView {
    id: list
    property int opened: -1
    clip: true
    model: Logic.withDays(Backend.history, Backend.now)
    spacing: K.Units.smallSpacing
    C.ScrollBar.vertical: C.ScrollBar {}
    C.Label { anchors.centerIn: parent; visible: list.count === 0; text: "No updates yet"; opacity: 0.7 }
    delegate: ColumnLayout {
        id: entry
        required property var modelData
        required property int index
        readonly property bool more: modelData.lines.length > 0
        function toggle() { list.opened = list.opened === index ? -1 : index }
        width: list.width - K.Units.gridUnit
        spacing: 0
        C.Label { visible: text.length > 0; text: entry.modelData.dayTitle; font.bold: true; textFormat: Text.PlainText; Layout.topMargin: entry.index ? K.Units.smallSpacing : 0 }
        MouseArea {
            Layout.fillWidth: true
            implicitHeight: box.implicitHeight
            enabled: entry.more
            hoverEnabled: true
            cursorShape: entry.more ? Qt.PointingHandCursor : Qt.ArrowCursor
            onClicked: entry.toggle()
            activeFocusOnTab: entry.more
            onActiveFocusChanged: if (activeFocus) list.positionViewAtIndex(entry.index, ListView.Contain)
            Keys.onSpacePressed: entry.toggle()
            Keys.onReturnPressed: entry.toggle()
            Accessible.role: entry.more ? Accessible.Button : Accessible.StaticText
            Accessible.name: entry.modelData.name + ", " + Logic.historyLine(entry.modelData)
            Rectangle { anchors.fill: parent; radius: K.Units.cornerRadius; color: K.Theme.textColor; opacity: entry.more && (parent.containsMouse || parent.activeFocus) ? 0.08 : 0 }
            RowLayout {
                id: box
                width: parent.width
                C.Label { text: Qt.formatTime(new Date(entry.modelData.at * 1000), "HH:mm"); font: K.Theme.smallFont; opacity: 0.7; Layout.alignment: Qt.AlignTop; Layout.topMargin: 2 }
                ColumnLayout {
                    spacing: 0
                    C.Label { text: entry.modelData.name; textFormat: Text.PlainText; elide: Text.ElideRight; Layout.fillWidth: true }
                    C.Label {
                        text: Logic.historyLine(entry.modelData)
                        visible: text.length > 0
                        textFormat: Text.PlainText; wrapMode: Text.Wrap; maximumLineCount: 3; elide: Text.ElideRight
                        font: K.Theme.smallFont; opacity: 0.7
                        Layout.fillWidth: true
                    }
                }
                K.Icon { visible: entry.more; source: list.opened === entry.index ? "arrow-down" : "arrow-right"; Layout.preferredWidth: K.Units.iconSizes.small; Layout.preferredHeight: K.Units.iconSizes.small }
            }
        }
        Loader {
            active: list.opened === entry.index
            visible: active
            Layout.fillWidth: true
            sourceComponent: C.Label { text: entry.modelData.lines.join("\n"); textFormat: Text.PlainText; wrapMode: Text.Wrap; font: K.Theme.smallFont }
        }
    }
}
