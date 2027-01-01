import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as K
import org.kde.plasma.components as C
import "logic.js" as Logic

// One app. A click opens what's new and the less common buttons.
ColumnLayout {
    id: row
    required property var app
    property bool open: false
    signal toggled()
    readonly property bool waiting: app.state === "waiting"
    readonly property bool quiet: ["skipped", "paused"].indexOf(app.state) >= 0
    spacing: 0
    Layout.fillWidth: true

    RowLayout {
        Layout.fillWidth: true
        spacing: K.Units.smallSpacing
        MouseArea {
            Layout.fillWidth: true
            implicitHeight: names.implicitHeight + K.Units.smallSpacing * 2
            cursorShape: Qt.PointingHandCursor
            hoverEnabled: true
            onClicked: row.toggled()
            activeFocusOnTab: true
            Keys.onSpacePressed: row.toggled()
            Keys.onReturnPressed: row.toggled()
            Accessible.role: Accessible.Button
            Accessible.name: row.app.name + ", " + Logic.summary(row.app, Backend.now, Qt.locale())
            Rectangle { anchors.fill: parent; radius: K.Units.cornerRadius; color: K.Theme.textColor; opacity: parent.containsMouse || parent.activeFocus ? 0.08 : 0 }
            ColumnLayout {
                id: names
                anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: K.Units.smallSpacing }
                spacing: 0
                C.Label { text: row.app.name; textFormat: Text.PlainText; elide: Text.ElideRight; Layout.fillWidth: true }
                C.Label {
                    text: Logic.summary(row.app, Backend.now, Qt.locale())
                    visible: text.length > 0
                    textFormat: Text.PlainText; elide: Text.ElideRight; opacity: 0.7
                    font: K.Theme.smallFont
                    Layout.fillWidth: true
                }
                C.Label {
                    visible: text.length > 0
                    text: row.app.state === "failing" || row.waiting ? row.app.detail : ""
                    textFormat: Text.PlainText; wrapMode: Text.Wrap; maximumLineCount: row.open ? 8 : 2; elide: Text.ElideRight
                    font: K.Theme.smallFont
                    color: row.app.state === "failing" ? K.Theme.neutralTextColor : K.Theme.textColor
                    Layout.fillWidth: true
                }
            }
        }
        C.Button {
            visible: row.waiting && row.app.status === "ready"
            text: row.app.by === "self" ? "Open Upkeep" : "Update"
            enabled: Backend.windows === 0
            onClicked: row.app.by === "self" ? Backend.ask(["open-upkeep"]) : Backend.window(["update", row.app.id])
        }
        C.Button { visible: row.quiet; text: "Resume"; onClicked: Backend.ask(["resume", row.app.id]) }
    }

    Loader {
        active: row.open
        visible: active
        Layout.fillWidth: true
        Layout.leftMargin: K.Units.smallSpacing
        Layout.bottomMargin: K.Units.smallSpacing
        sourceComponent: ColumnLayout {
            spacing: K.Units.smallSpacing
            C.Label {
                property bool all: false
                id: notes
                Layout.fillWidth: true
                text: row.app.notes || "No notes about this version."
                textFormat: Text.PlainText; wrapMode: Text.Wrap
                font: K.Theme.smallFont
                maximumLineCount: all ? 1000 : 8
                elide: Text.ElideRight
            }
            Flow {
                Layout.fillWidth: true
                spacing: K.Units.smallSpacing
                C.ToolButton { visible: notes.truncated || notes.all; text: notes.all ? "Show less" : "Show all"; onClicked: notes.all = !notes.all }
                C.ToolButton { visible: !!row.app.url; text: "Open page"; icon.name: "internet-services"; onClicked: Qt.openUrlExternally(row.app.url) }
                C.ToolButton { visible: row.waiting; text: "Skip this version"; icon.name: "media-skip-forward"; onClicked: Backend.ask(["skip", row.app.id, row.app.latest]) }
                C.ToolButton { visible: row.waiting || row.app.state === "failing"; text: "Pause for 30 days"; icon.name: "media-playback-pause"; onClicked: Backend.ask(["pause", row.app.id, "30"]) }
                Repeater {
                    model: row.app.back.slice(0, 2)
                    C.ToolButton {
                        required property string modelData
                        text: modelData ? "Go back to " + modelData : "Go back to the previous version"
                        icon.name: "edit-undo"
                        enabled: Backend.windows === 0
                        onClicked: Backend.window(modelData ? ["back", row.app.id, modelData] : ["back", row.app.id])
                    }
                }
            }
        }
    }
}
