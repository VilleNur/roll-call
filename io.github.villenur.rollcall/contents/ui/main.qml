import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.components as C
import org.kde.kirigami as K
import "logic.js" as Logic

PlasmoidItem {
    id: root
    readonly property var cfg: Plasmoid.configuration
    readonly property int waiting: Logic.rowsIn(Backend.rows, ["waiting"]).length
    readonly property bool inTray: !!(Plasmoid.containmentDisplayHints & PlasmaCore.Types.ContainmentDrawsPlasmoidHeading)
    // Opened with `updates.py open`. It has settings of its own there, so they can't be changed, and a frame that needs some room.
    readonly property bool inWindow: Qt.application.name === "plasmawindowed"
    readonly property int edge: inWindow ? K.Units.largeSpacing : 0
    readonly property bool upright: Plasmoid.formFactor === PlasmaCore.Types.Vertical
    property bool historyOpen: false

    // That window checks only when asked: it doesn't know what the widget on the panel is set to.
    function wish() { Backend.wish(Plasmoid.id, inWindow ? 0 : cfg.everyHours, cfg.notify) }
    Component.onCompleted: wish()
    Component.onDestruction: Backend.wish(Plasmoid.id, -1, false)
    Connections {
        target: root.cfg
        function onEveryHoursChanged() { root.wish(); Backend.tick() }
        function onNotifyChanged() { root.wish() }
    }

    Plasmoid.icon: "system-software-update"
    // In the tray, "Shown when relevant" hides it while there is nothing to do.
    Plasmoid.status: waiting > 0 || Backend.restart.length ? PlasmaCore.Types.ActiveStatus : PlasmaCore.Types.PassiveStatus
    Plasmoid.contextualActions: [
        PlasmaCore.Action { text: "Check now"; icon.name: "view-refresh"; enabled: !Backend.busy; onTriggered: Backend.check(true) },
        PlasmaCore.Action { text: "History"; icon.name: "view-history"; onTriggered: { root.showHistory(true); root.expanded = true } }
    ]
    hideOnWindowDeactivate: !cfg.pin
    toolTipMainText: cfg.showTooltip ? "Roll Call" : ""
    toolTipSubText: cfg.showTooltip ? Logic.hover(Backend.rows, Backend.errors, Backend.now, Backend.checked, Backend.offline, Backend.restart) : ""
    toolTipTextFormat: Text.PlainText

    function showHistory(on) {
        historyOpen = on
        if (on) Backend.ask(["history"])
    }
    onExpandedChanged: if (root.expanded) Backend.show(); else historyOpen = false

    compactRepresentation: MouseArea {
        id: panel
        Layout.minimumWidth: root.upright ? 0 : height
        Layout.minimumHeight: root.upright ? width : 0
        acceptedButtons: Qt.LeftButton | Qt.MiddleButton
        hoverEnabled: true
        Accessible.name: "Roll Call, " + Logic.plural(root.waiting, "update", "updates")
        onClicked: mouse => mouse.button === Qt.MiddleButton ? Backend.check(true) : root.expanded = !root.expanded
        K.Icon {
            id: icon
            anchors.centerIn: parent
            width: Math.min(parent.width, parent.height, K.Units.iconSizes.large); height: width
            source: "system-software-update-symbolic"
            active: panel.containsMouse
            opacity: Backend.busy ? 0.5 : 1
        }
        Rectangle {
            visible: root.waiting > 0
            anchors { right: icon.right; bottom: icon.bottom }
            height: Math.max(12, Math.round(icon.height * 0.5)); width: Math.max(height, number.implicitWidth + height * 0.45)
            radius: height / 2
            color: K.Theme.highlightColor
            C.Label {
                id: number
                anchors.centerIn: parent
                text: root.waiting > 99 ? "99+" : root.waiting
                color: K.Theme.highlightedTextColor
                font.pixelSize: Math.round(parent.height * 0.75); font.bold: true
            }
        }
    }

    fullRepresentation: ColumnLayout {
        id: full
        Layout.minimumWidth: K.Units.gridUnit * 18
        Layout.preferredWidth: K.Units.gridUnit * 22
        Layout.minimumHeight: K.Units.gridUnit * 14
        Layout.preferredHeight: K.Units.gridUnit * 26
        spacing: K.Units.smallSpacing
        readonly property var waitingRows: Logic.rowsIn(Backend.rows, ["waiting"])
        readonly property var failingRows: Logic.rowsIn(Backend.rows, ["failing"])
        readonly property var quietRows: Logic.rowsIn(Backend.rows, ["skipped", "paused", "held"])
        readonly property var freshRows: Logic.rowsIn(Backend.rows, ["fresh"])
        readonly property var ready: waitingRows.filter(r => r.status === "ready" && r.by !== "self")
        property string openRow: ""

        RowLayout {
            spacing: 0
            Layout.leftMargin: root.edge; Layout.rightMargin: root.edge
            Small { visible: root.historyOpen; text: "Back"; icon.name: "go-previous"; onClicked: root.showHistory(false) }
            K.Heading { level: 3; text: root.historyOpen ? "History" : "Roll Call"; visible: root.historyOpen || !root.inTray; Layout.leftMargin: K.Units.smallSpacing }
            C.Label {
                Layout.fillWidth: true
                Layout.leftMargin: K.Units.smallSpacing; Layout.rightMargin: K.Units.smallSpacing
                horizontalAlignment: root.inTray ? Text.AlignLeft : Text.AlignRight
                text: root.historyOpen ? "" : Backend.busy ? "Checking…" : Logic.checkedText(Backend.now, Backend.checked, Backend.offline)
                textFormat: Text.PlainText; elide: Text.ElideRight; font: K.Theme.smallFont; opacity: 0.7
            }
            Small { visible: !root.historyOpen; text: "Check now"; icon.name: "view-refresh"; enabled: !Backend.busy; onClicked: Backend.check(true) }
            Small { visible: !root.historyOpen; text: "History"; icon.name: "view-history"; onClicked: root.showHistory(true) }
            Small { visible: !root.inTray && !root.inWindow; text: "Settings"; icon.name: "configure"; onClicked: Plasmoid.internalAction("configure").trigger() }
            Small { visible: !root.inTray && !root.inWindow; text: "Keep open"; icon.name: "window-pin"; checkable: true; checked: root.cfg.pin; onToggled: root.cfg.pin = checked }
        }
        K.Separator { Layout.fillWidth: true }

        Loader { active: root.historyOpen; visible: active; Layout.fillWidth: true; Layout.fillHeight: true; Layout.leftMargin: root.edge; Layout.rightMargin: root.edge; sourceComponent: HistoryView {} }

        C.ScrollView {
            id: scroll
            visible: !root.historyOpen
            Layout.fillWidth: true; Layout.fillHeight: true
            Layout.leftMargin: root.edge; Layout.rightMargin: root.edge; Layout.bottomMargin: root.edge
            contentWidth: availableWidth
            ColumnLayout {
                width: scroll.availableWidth
                spacing: K.Units.smallSpacing

                Repeater {
                    model: [Backend.windowError, Backend.error].filter(e => e).concat(Backend.errors.map(e => e.name + ": " + e.why))
                    C.Label { required property string modelData; text: modelData; textFormat: Text.PlainText; wrapMode: Text.Wrap; color: K.Theme.negativeTextColor; font: K.Theme.smallFont; Layout.fillWidth: true }
                }

                RowLayout {
                    visible: Backend.restart.length > 0
                    spacing: K.Units.smallSpacing
                    C.Label { text: Logic.restartText(Backend.restart); textFormat: Text.PlainText; wrapMode: Text.Wrap; Layout.fillWidth: true }
                    C.Button {
                        text: Backend.restarting || Backend.later.running ? "Restarting…" : "Restart Plasma"
                        enabled: Backend.windows === 0 && !Backend.restarting && !Backend.later.running
                        onClicked: Backend.restartPlasma()
                    }
                }
                Section {
                    title: Logic.heading(Backend.rows, Backend.errors, Backend.checked, Backend.everyHours > 0)
                    C.Button {
                        visible: full.ready.length > 1
                        text: "Update all"
                        enabled: Backend.windows === 0
                        onClicked: Backend.window(["update"].concat(full.ready.map(r => r.id)))
                    }
                }
                Rows { model: full.waitingRows }
                ColumnLayout {
                    visible: Backend.checked > 0 && !Backend.rows.length && !Backend.errors.length
                    spacing: K.Units.smallSpacing
                    C.Label { text: "Roll Call shows the apps in Upkeep, and apps you add yourself. With Upkeep, turn on “Add the upkeep command” in its settings."; wrapMode: Text.Wrap; Layout.fillWidth: true }
                    C.Button { text: "How to add apps"; icon.name: "internet-services"; onClicked: Qt.openUrlExternally("https://github.com/VilleNur/roll-call#what-it-can-check") }
                }

                Section { visible: full.failingRows.length > 0; title: "Needs a look (" + full.failingRows.length + ")" }
                Rows { model: full.failingRows }

                Section { id: quiet; visible: full.quietRows.length > 0; folds: true; title: "Skipped or paused (" + full.quietRows.length + ")" }
                Rows { model: quiet.open ? full.quietRows : [] }

                Section { id: fresh; visible: full.freshRows.length > 0; folds: true; title: "Up to date (" + full.freshRows.length + ")" }
                Rows { model: fresh.open ? full.freshRows : [] }
            }
        }
        component Rows: Repeater {
            AppRow {
                required property var modelData
                app: modelData
                open: full.openRow === modelData.id
                onToggled: full.openRow = open ? "" : modelData.id
            }
        }
    }
}
