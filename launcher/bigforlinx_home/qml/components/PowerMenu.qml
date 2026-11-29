// SPDX-License-Identifier: GPL-3.0-or-later
// Quick menu (START / Menu key): power and session actions.
import QtQuick
import QtQuick.Layouts
import ".."

FocusScope {
    id: menu
    property bool opened: false
    visible: opacity > 0
    opacity: opened ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: Theme.fast } }
    function open() { opened = true; first.forceActiveFocus() }
    function close() { opened = false; if (stack.currentItem) stack.currentItem.forceActiveFocus() }

    Rectangle { anchors.fill: parent; color: Qt.rgba(0, 0, 0, 0.6) }
    MouseArea { anchors.fill: parent; onClicked: menu.close() }

    Rectangle {
        anchors.centerIn: parent
        width: Theme.px(640)
        height: col.implicitHeight + Theme.px(64)
        radius: Theme.radius
        color: Theme.surface
        border.color: Theme.border
        ColumnLayout {
            id: col
            anchors { fill: parent; margins: Theme.px(32) }
            spacing: Theme.px(14)
            Text {
                text: qsTr("Quick menu")
                color: Theme.text
                font { family: Theme.font; pixelSize: Theme.fontTitle; weight: Font.Bold }
            }
            ListRow {
                id: first
                Layout.fillWidth: true
                icon: "desktop"; title: qsTr("Switch to Desktop mode")
                subtitle: qsTr("Window Maker desktop with apps")
                KeyNavigation.down: r2
                onActivated: home.switchSession("desktop")
            }
            ListRow {
                id: r2
                Layout.fillWidth: true
                icon: "refresh"; title: qsTr("Restart")
                KeyNavigation.down: r3
                onActivated: home.power("reboot")
            }
            ListRow {
                id: r3
                Layout.fillWidth: true
                icon: "power"; title: qsTr("Shut down")
                KeyNavigation.down: r4
                onActivated: home.power("poweroff")
            }
            ListRow {
                id: r4
                Layout.fillWidth: true
                icon: "back"; title: qsTr("Close menu")
                onActivated: menu.close()
            }
        }
    }
}
