// SPDX-License-Identifier: GPL-3.0-or-later
// Remote Play: stream games from a PC running Sunshine (or GeForce Experience)
// using Moonlight with hardware video decoding.
import QtQuick
import QtQuick.Layouts
import ".."
import "../components"

FocusScope {
    id: page
    property string pageTitle: qsTr("Remote Play")
    property var hints: [{btn: "A", text: qsTr("Select")}, {btn: "B", text: qsTr("Back")}]
    focus: true
    Component.onCompleted: { home.refreshHosts(); first().forceActiveFocus() }
    function first() { return hostList.count > 0 ? hostList : pairRow }

    readonly property var profileNames: ({
        economy: qsTr("Economy"), balanced: qsTr("Balanced"), recommended: qsTr("Recommended"),
        high: qsTr("High quality"), ultra: qsTr("Ultra"), cinema: qsTr("Cinema")
    })
    function profileIndex() {
        for (let i = 0; i < home.streamProfiles.length; i++)
            if (home.streamProfiles[i].id === settings.streamProfile) return i
        return 2
    }
    function cycleProfile(step) {
        const n = home.streamProfiles.length
        settings.set("streamProfile", home.streamProfiles[(profileIndex() + step + n) % n].id)
    }
    function describe(p) {
        return (p.h >= 2160 ? "4K" : p.h + "p") + " · " + p.fps + " FPS · " + (p.kbps / 1000) + " Mbps"
    }

    RowLayout {
        anchors { fill: parent; leftMargin: Theme.margin; rightMargin: Theme.margin; topMargin: Theme.px(10) }
        spacing: Theme.px(48)

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: Theme.px(16)

            SectionTitle { text: qsTr("Computers") }
            ListView {
                id: hostList
                Layout.fillWidth: true
                Layout.preferredHeight: Math.min(contentHeight, Theme.px(460))
                visible: count > 0
                spacing: Theme.px(12)
                clip: true
                model: home.hosts
                keyNavigationEnabled: true
                KeyNavigation.down: pairRow
                KeyNavigation.right: profileRow
                delegate: ListRow {
                    width: hostList.width
                    focus: ListView.isCurrentItem
                    icon: "remote"
                    title: modelData.name
                    subtitle: modelData.address + " · " + (modelData.paired ? qsTr("Paired — start streaming") : qsTr("Not paired"))
                    chevron: true
                    onActivated: modelData.paired ? home.streamHost(modelData.address) : home.openApp("moonlight")
                }
            }
            Text {
                visible: hostList.count === 0
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                color: Theme.textDim
                font { family: Theme.font; pixelSize: Theme.fontBody }
                text: qsTr("No computer paired yet. On your PC, install Sunshine (or use NVIDIA GameStream), connect both to the same network — wired is best — and pair below.")
            }
            ListRow {
                id: pairRow
                Layout.fillWidth: true
                icon: "refresh"
                title: home.appAvailable("remoteplay") ? qsTr("Pair a computer with Big Remote Play") : qsTr("Pair a computer with Moonlight")
                subtitle: qsTr("Find PCs on your network, enter the PIN on the PC")
                chevron: true
                KeyNavigation.down: moonRow
                KeyNavigation.right: profileRow
                onActivated: home.openApp(home.appAvailable("remoteplay") ? "remoteplay" : "moonlight")
            }
            ListRow {
                id: moonRow
                Layout.fillWidth: true
                icon: "play"
                title: qsTr("Open Moonlight")
                subtitle: qsTr("Full Moonlight interface: apps, settings, statistics")
                chevron: true
                KeyNavigation.right: profileRow
                onActivated: home.openApp("moonlight")
            }
            Item { Layout.fillHeight: true }
        }

        // ---- quality profile ----
        ColumnLayout {
            Layout.preferredWidth: Theme.px(640)
            Layout.fillHeight: true
            spacing: Theme.px(16)
            SectionTitle { text: qsTr("Stream quality") }
            ListRow {
                id: profileRow
                Layout.fillWidth: true
                icon: "chart"
                title: page.profileNames[settings.streamProfile] || settings.streamProfile
                subtitle: page.describe(home.streamProfiles[page.profileIndex()]) + " · HEVC"
                value: "◀ ▶"
                KeyNavigation.left: hostList.count > 0 ? hostList : pairRow
                onStepLeft: page.cycleProfile(-1)
                onStepRight: page.cycleProfile(1)
                onActivated: page.cycleProfile(1)
            }
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: tips.implicitHeight + Theme.px(48)
                radius: Theme.radius
                color: Qt.rgba(Theme.surface.r, Theme.surface.g, Theme.surface.b, Theme.cardOpacity)
                border.color: Theme.border
                Column {
                    id: tips
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: Theme.px(24) }
                    spacing: Theme.px(12)
                    Text {
                        text: qsTr("Tips for the best stream")
                        color: Theme.text
                        font { family: Theme.font; pixelSize: Theme.fontBody; weight: Font.Bold }
                    }
                    Repeater {
                        model: [
                            qsTr("Use Ethernet on both ends: Wi-Fi adds latency and jitter."),
                            qsTr("Video is decoded by the RK3576 video engine (HEVC/H.264), not by the CPU."),
                            qsTr("Hold SELECT + START (or HOME) for 1 s to leave the stream."),
                            qsTr("If the picture stutters, choose a lower profile.")
                        ]
                        Text {
                            width: tips.width
                            wrapMode: Text.WordWrap
                            text: "•  " + modelData
                            color: Theme.textDim
                            font { family: Theme.font; pixelSize: Theme.fontSmall }
                        }
                    }
                }
            }
            Item { Layout.fillHeight: true }
        }
    }
}
