import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as K
import org.kde.kcmutils as KCM
import "logic.js" as Logic

KCM.SimpleKCM {
    id: page
    property real cfg_everyHours
    property alias cfg_notify: notify.checked
    property alias cfg_restartPlasma: restartPlasma.checked
    property alias cfg_showTooltip: showTooltip.checked
    component Hint: QQC2.Label { Layout.fillWidth: true; Layout.maximumWidth: K.Units.gridUnit * 22; wrapMode: Text.WordWrap; opacity: 0.75 }
    K.FormLayout {
        QQC2.ComboBox {
            K.FormData.label: "Check for updates:"
            model: Logic.INTERVALS
            textRole: "text"; valueRole: "hours"
            currentIndex: Math.max(0, Logic.intervalIndex(page.cfg_everyHours)) // follows Defaults too
            onActivated: index => page.cfg_everyHours = Logic.INTERVALS[index].hours
        }
        Hint { text: "Check now in the pop-up, or a middle-click on the icon, checks at once." }
        QQC2.CheckBox { id: notify; text: "Notify about new updates"; enabled: page.cfg_everyHours > 0 }
        Item { K.FormData.isSection: true }
        QQC2.CheckBox { id: restartPlasma; text: "Restart Plasma after updating a widget" }
        Hint { text: "When the last update window is closed. The panels go away for a few seconds, and your open apps stay open." }
        Item { K.FormData.isSection: true }
        QQC2.CheckBox { id: showTooltip; text: "Show a summary when the mouse is over the icon" }
    }
}
