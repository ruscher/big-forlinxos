// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Layouts
import ".."

Item {
    id: bar
    property string title: ""
    property bool canGoBack: false
    height: Theme.px(132)

    RowLayout {
        anchors { fill: parent; leftMargin: Theme.margin; rightMargin: Theme.margin }
        spacing: Theme.px(20)

        Image {
            source: "../icons/logo.png"
            sourceSize: Qt.size(Theme.px(144), Theme.px(144))
            Layout.preferredWidth: Theme.px(72)
            Layout.preferredHeight: Theme.px(72)
            smooth: true; mipmap: true
        }
        Column {
            spacing: Theme.px(-2)
            Text {
                text: "BIG FORLINX"
                color: Theme.text
                font { family: Theme.font; pixelSize: Theme.px(30); weight: Font.Black; letterSpacing: Theme.px(3) }
            }
            Text {
                text: bar.title !== "" ? bar.title : "Small hardware. Big possibilities."
                color: Theme.textDim
                font { family: Theme.font; pixelSize: Theme.fontSmall; weight: Font.Medium }
            }
        }
        Item { Layout.fillWidth: true }

        // status chips (real data)
        StatusChip {
            visible: gamepads.names.length > 0
            icon: "pad"
            label: gamepads.names.length > 1 ? gamepads.names.length + "" : ""
        }
        // this console's stream: devices watching, round trip, frames per second
        StatusChip {
            visible: settings.topViewers && (share.running || streamStats.viewers > 0)
            icon: "remote"
            label: streamStats.viewers + ""
        }
        StatusChip {
            visible: settings.topLatency && streamStats.streaming
            icon: "chart"
            // a swinging round trip (the client on a weak Wi-Fi) says so:
            // the stream stutters whatever this console does
            label: streamStats.latency + " ms" + (streamStats.unstable ? " · " + qsTr("unstable network") : "")
            warn: streamStats.latency > 60 || streamStats.unstable
        }
        StatusChip {
            visible: settings.topFps && streamStats.streaming
            icon: "play"
            label: streamStats.fps + " FPS"
            warn: streamStats.fps > 0 && streamStats.fps < 45
        }
        StatusChip {
            icon: system.network.length === 0 ? "ethernet" : (system.network[0].wireless ? "wifi" : "ethernet")
            label: system.network.length === 0 ? qsTr("Offline") : system.network[0].address
            warn: system.network.length === 0
        }
        StatusChip {
            visible: system.maxTemperature > 0
            icon: "temp"
            label: Math.round(system.maxTemperature) + "°C"
            warn: system.maxTemperature >= 75
        }
        Text {
            id: clock
            color: Theme.text
            font { family: Theme.font; pixelSize: Theme.px(40); weight: Font.Light }
            function update() { text = Qt.formatTime(new Date(), settings.clock24h ? "HH:mm" : "h:mm AP") }
            Component.onCompleted: update()
            Timer { interval: 5000; running: true; repeat: true; onTriggered: clock.update() }
        }
    }
}
