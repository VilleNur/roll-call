import QtQuick.Controls as QQC2
import org.kde.kirigami as K
import org.kde.plasma.components as C
// An icon button with its name in the tooltip.
C.ToolButton {
    display: QQC2.AbstractButton.IconOnly
    QQC2.ToolTip.text: text
    QQC2.ToolTip.visible: hovered
    QQC2.ToolTip.delay: K.Units.toolTipDelay
}
