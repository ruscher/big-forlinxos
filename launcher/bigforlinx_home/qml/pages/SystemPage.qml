// SPDX-License-Identifier: GPL-3.0-or-later
// Live hardware status. Every number comes from /proc or /sys; anything the
// running kernel does not expose is shown as unavailable, never invented.
import QtQuick
import QtQuick.Layouts
import ".."
import "../components"

FocusScope {
    id: page
    property string pageTitle: qsTr("System")
    property var hints: [{btn: "B", text: qsTr("Back")}]
    focus: true
    Component.onCompleted: flick.forceActiveFocus()

    function gib(b) { return (b / 1073741824).toFixed(2) + " GiB" }
    function mib(b) { return Math.round(b / 1048576) + " MiB" }

    component Card: Rectangle {
        default property alias content: inner.data
        property string heading: ""
        Layout.fillWidth: true
        Layout.alignment: Qt.AlignTop
        Layout.preferredHeight: inner.implicitHeight + Theme.px(84)
        radius: Theme.radius
        color: Qt.rgba(Theme.surface.r, Theme.surface.g, Theme.surface.b, Theme.cardOpacity)
        border.color: Theme.border
        Text {
            id: head
            text: parent.heading
            color: Theme.textDim
            anchors { left: parent.left; top: parent.top; margins: Theme.px(24) }
            font { family: Theme.font; pixelSize: Theme.fontSmall; weight: Font.Bold; capitalization: Font.AllUppercase; letterSpacing: Theme.px(1) }
        }
        ColumnLayout {
            id: inner
            anchors { left: parent.left; right: parent.right; top: head.bottom; margins: Theme.px(24); topMargin: Theme.px(12) }
            spacing: Theme.px(10)
        }
    }
    component Bar: Item {
        property real value: 0      // 0..100
        property color tint: Theme.accent
        Layout.fillWidth: true
        implicitHeight: Theme.px(12)
        Rectangle { anchors.fill: parent; radius: height / 2; color: Theme.surface2 }
        Rectangle {
            width: parent.width * Math.max(0, Math.min(100, parent.value)) / 100
            height: parent.height; radius: height / 2
            color: parent.value > 85 ? Theme.danger : (parent.value > 65 ? Theme.warn : parent.tint)
            Behavior on width { NumberAnimation { duration: Theme.normal } }
        }
    }
    component KV: RowLayout {
        property string k: ""
        property string v: ""
        property color vc: Theme.text
        Layout.fillWidth: true
        Text { text: parent.k; color: Theme.textDim; font { family: Theme.font; pixelSize: Theme.fontSmall } }
        Item { Layout.fillWidth: true }
        Text { text: parent.v; color: parent.vc; font { family: Theme.font; pixelSize: Theme.fontSmall; weight: Font.DemiBold } }
    }

    Flickable {
        id: flick
        anchors { fill: parent; leftMargin: Theme.margin; rightMargin: Theme.margin }
        contentHeight: grid.implicitHeight + Theme.px(40)
        clip: true
        focus: true
        Keys.onDownPressed: contentY = Math.min(contentHeight - height, contentY + Theme.px(160))
        Keys.onUpPressed: contentY = Math.max(0, contentY - Theme.px(160))

        GridLayout {
            id: grid
            width: flick.width
            columns: page.width > Theme.px(1500) ? 3 : 2
            columnSpacing: Theme.gap
            rowSpacing: Theme.gap

            Card {
                heading: qsTr("Device")
                KV { k: qsTr("Model"); v: system.model }
                KV { k: qsTr("Kernel"); v: system.kernel }
                KV { k: qsTr("Host name"); v: system.hostname }
                KV { k: qsTr("Uptime"); v: system.uptime }
            }
            Card {
                heading: qsTr("Processor") + " · " + Math.round(system.cpu) + "%"
                Repeater {
                    model: system.cores
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: Theme.px(12)
                        Text {
                            Layout.preferredWidth: Theme.px(150)
                            text: modelData.kind + " #" + modelData.id
                            color: Theme.textDim
                            font { family: Theme.monoFont; pixelSize: Theme.px(17) }
                        }
                        Bar { value: modelData.load; tint: modelData.kind === "A53" ? Theme.accent2 : Theme.accent }
                        Text {
                            Layout.preferredWidth: Theme.px(110)
                            horizontalAlignment: Text.AlignRight
                            text: modelData.mhz ? modelData.mhz + " MHz" : "—"
                            color: Theme.text
                            font { family: Theme.monoFont; pixelSize: Theme.px(17) }
                        }
                    }
                }
            }
            Card {
                heading: qsTr("Memory")
                Bar { value: system.memory.percent }
                KV { k: qsTr("In use"); v: page.mib(system.memory.used) + " / " + page.gib(system.memory.total) }
                KV { k: qsTr("Available"); v: page.mib(system.memory.available) }
                KV { k: system.memory.zram ? qsTr("Compressed swap (zram)") : qsTr("Swap"); v: system.memory.swapTotal > 0 ? page.mib(system.memory.swapUsed) + " / " + page.mib(system.memory.swapTotal) : qsTr("off") }
            }
            Card {
                heading: qsTr("Graphics and video")
                KV {
                    k: qsTr("GPU (Mali-G52)")
                    v: system.gpu.present ? (system.gpu.driver || "?") + " · " + system.gpu.mhz + " / " + system.gpu.maxMhz + " MHz" : qsTr("unavailable")
                    vc: system.gpu.present ? Theme.ok : Theme.warn
                }
                KV {
                    k: qsTr("Video decoder (VPU)")
                    v: !system.vpu.present ? qsTr("unavailable") : (system.vpu.active ? qsTr("decoding now") : qsTr("ready (idle)"))
                    vc: !system.vpu.present ? Theme.warn : (system.vpu.active ? Theme.ok : Theme.text)
                }
            }
            Card {
                heading: qsTr("Temperatures")
                Repeater {
                    model: system.temperatures
                    KV {
                        k: modelData.zone
                        v: modelData.celsius.toFixed(1) + " °C"
                        vc: modelData.celsius >= 80 ? Theme.danger : (modelData.celsius >= 65 ? Theme.warn : Theme.text)
                    }
                }
                Text {
                    visible: system.temperatures.length === 0
                    text: qsTr("No thermal sensors exposed")
                    color: Theme.textDim
                    font { family: Theme.font; pixelSize: Theme.fontSmall }
                }
            }
            Card {
                heading: qsTr("Network")
                Repeater {
                    model: system.network
                    KV {
                        k: modelData.iface
                        v: modelData.address + (modelData.speed ? " · " + (modelData.speed >= 1000 ? modelData.speed / 1000 + " Gbit/s" : modelData.speed + " Mbit/s") : "")
                    }
                }
                Text {
                    visible: system.network.length === 0
                    text: qsTr("Not connected")
                    color: Theme.warn
                    font { family: Theme.font; pixelSize: Theme.fontSmall }
                }
            }
        }
    }
}
