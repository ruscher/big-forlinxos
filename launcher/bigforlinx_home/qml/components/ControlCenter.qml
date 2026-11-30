// SPDX-License-Identifier: GPL-3.0-or-later
// Control center (START / Menu key): live status (controllers, network,
// temperature, processor, memory), volume, and the power and session actions
// of the former quick menu. A panel slides in from the right; closing it
// gives the focus back to the page that had it. Every value is read from the
// system (SystemMonitor, gamepads, PipeWire); nothing is simulated.
import QtQuick
import QtQuick.Layouts
import ".."

FocusScope {
    id: menu
    property bool opened: false
    property Item returnFocus: null
    visible: scrim.opacity > 0
    function open() {
        returnFocus = win.activeFocusItem
        home.refreshVolume()
        opened = true
        first.forceActiveFocus()
        sounds.select()
    }
    function close() {
        if (!opened) return
        opened = false
        if (returnFocus && returnFocus.visible) returnFocus.forceActiveFocus()
        else if (stack.currentItem) stack.currentItem.forceActiveFocus()
    }
    Keys.onEscapePressed: close()

    Rectangle {
        id: scrim
        anchors.fill: parent
        color: Qt.rgba(0, 0, 0, 0.55)
        opacity: menu.opened ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.mMenu } }
        MouseArea { anchors.fill: parent; enabled: menu.opened; onClicked: menu.close() }
    }

    Rectangle {
        id: panel
        width: Math.min(parent.width * 0.42, Theme.px(760))
        anchors { top: parent.top; bottom: parent.bottom }
        x: menu.opened ? parent.width - width : parent.width + Theme.px(20)
        Behavior on x { NumberAnimation { duration: Theme.mMenu; easing.type: Theme.easeOut } }
        color: Theme.surface
        border.color: Theme.border
        MouseArea { anchors.fill: parent }          // clicks on the panel do not close it

        ColumnLayout {
            anchors { fill: parent; margins: Theme.px(40) }
            spacing: Theme.px(18)

            RowLayout {
                Layout.fillWidth: true
                Text {
                    Layout.fillWidth: true
                    text: qsTr("Control center")
                    color: Theme.text
                    font { family: Theme.font; pixelSize: Theme.fontTitle; weight: Font.Black }
                }
                Text {
                    id: clock
                    color: Theme.textDim
                    font { family: Theme.font; pixelSize: Theme.fontLarge }
                    function tick() { text = Qt.formatTime(new Date(), settings.clock24h ? "HH:mm" : "h:mm AP") }
                    Component.onCompleted: tick()
                    Timer { interval: 10000; repeat: true; running: menu.opened; onTriggered: clock.tick() }
                }
            }

            // ---- live status ----
            GridLayout {
                Layout.fillWidth: true
                columns: 2
                columnSpacing: Theme.px(14); rowSpacing: Theme.px(14)
                Stat {
                    icon: "pad"; label: qsTr("Controllers")
                    value: gamepads.names.length > 0 ? gamepads.names.length + "" : qsTr("None")
                    detail: gamepads.names.length > 0 ? gamepads.names.join(", ") : qsTr("Plug in a USB controller")
                    tone: gamepads.names.length > 0 ? Theme.ok : Theme.warn
                }
                Stat {
                    icon: "ethernet"; label: qsTr("Network")
                    readonly property var net: system.network.filter(n => !n.iface.startsWith("lo"))
                    value: net.length > 0 ? net[0].address : qsTr("Offline")
                    detail: net.length > 0 ? net[0].iface + (net[0].speed > 0 ? " · " + net[0].speed + " Mbit/s" : "") : ""
                    tone: net.length > 0 ? Theme.ok : Theme.warn
                }
                Stat {
                    icon: "temp"; label: qsTr("Temperature")
                    value: system.maxTemperature > 0 ? Math.round(system.maxTemperature) + " °C" : "—"
                    tone: system.maxTemperature >= 80 ? Theme.danger : (system.maxTemperature >= 70 ? Theme.warn : Theme.ok)
                    detail: system.maxTemperature >= 80 ? qsTr("Hot: check the ventilation") : ""
                }
                Stat {
                    icon: "chart"; label: qsTr("Processor · memory")
                    value: Math.round(system.cpu) + "% · " + Math.round(system.memory.percent || 0) + "%"
                    tone: Theme.accent
                    detail: Math.round((system.memory.available || 0) / 1024) + " MiB " + qsTr("free")
                }
            }

            // ---- volume and actions ----
            ListRow {
                id: first
                Layout.fillWidth: true
                icon: "media"; title: qsTr("Volume")
                value: home.volume >= 0 ? home.volume + "%" : qsTr("No audio output")
                subtitle: home.volume >= 0 ? qsTr("Left / right to adjust") : ""
                KeyNavigation.down: r1
                onStepLeft: home.setVolume(home.volume - 5)
                onStepRight: home.setVolume(home.volume + 5)
                onActivated: home.setVolume(home.volume + 5)
            }
            ListRow {
                id: r1
                Layout.fillWidth: true
                icon: "desktop"; title: qsTr("Switch to Desktop mode")
                subtitle: qsTr("Window Maker desktop with apps")
                KeyNavigation.up: first; KeyNavigation.down: r2
                onActivated: home.switchSession("desktop")
            }
            ListRow {
                id: r2
                Layout.fillWidth: true
                icon: "refresh"; title: qsTr("Restart")
                KeyNavigation.up: r1; KeyNavigation.down: r3
                onActivated: home.power("reboot")
            }
            ListRow {
                id: r3
                Layout.fillWidth: true
                icon: "power"; title: qsTr("Shut down")
                KeyNavigation.up: r2; KeyNavigation.down: r4
                onActivated: home.power("poweroff")
            }
            ListRow {
                id: r4
                Layout.fillWidth: true
                icon: "back"; title: qsTr("Close menu")
                KeyNavigation.up: r3
                onActivated: menu.close()
            }
            Item { Layout.fillHeight: true }
        }
    }

    component Stat: Rectangle {
        id: stat
        property string icon: ""
        property string label: ""
        property string value: ""
        property string detail: ""
        property color tone: Theme.accent
        Layout.fillWidth: true
        Layout.preferredHeight: Theme.px(132)
        radius: Theme.radiusSmall
        color: Theme.surface2
        border.color: Theme.border
        ColumnLayout {
            anchors { fill: parent; margins: Theme.px(18) }
            spacing: Theme.px(4)
            RowLayout {
                spacing: Theme.px(10)
                Icon { name: stat.icon; size: Theme.px(26); color: stat.tone }
                Text {
                    text: stat.label
                    color: Theme.textDim
                    font { family: Theme.font; pixelSize: Theme.fontSmall; weight: Font.Bold }
                }
            }
            Text {
                Layout.fillWidth: true
                text: stat.value
                color: Theme.text
                elide: Text.ElideRight
                font { family: Theme.font; pixelSize: Theme.fontLarge; weight: Font.Bold }
            }
            Text {
                Layout.fillWidth: true
                text: stat.detail
                visible: text !== ""
                color: Theme.textDim
                elide: Text.ElideRight
                font { family: Theme.font; pixelSize: Theme.fontSmall }
            }
        }
    }
}
