// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Layouts
import ".."
import "../components"

FocusScope {
    id: page
    property string pageTitle: qsTr("Media")
    property var hints: [{btn: "A", text: qsTr("Play")}, {btn: "LB/RB", text: qsTr("Videos / Music")}, {btn: "B", text: qsTr("Back")}]
    property string kind: "video"
    property var files: home.mediaFiles(kind)
    focus: true
    Component.onCompleted: list.forceActiveFocus()
    onKindChanged: files = home.mediaFiles(kind)

    Keys.onPressed: (e) => {
        if (e.key === Qt.Key_PageUp || e.key === Qt.Key_PageDown) {
            kind = kind === "video" ? "music" : "video"; e.accepted = true
        }
    }

    function fmtSize(b) {
        return b > 1073741824 ? (b / 1073741824).toFixed(1) + " GB" : Math.round(b / 1048576) + " MB"
    }

    ColumnLayout {
        anchors { fill: parent; leftMargin: Theme.margin; rightMargin: Theme.margin; topMargin: Theme.px(10) }
        spacing: Theme.px(20)

        Row {
            spacing: Theme.px(16)
            Repeater {
                model: [{id: "video", label: qsTr("Videos")}, {id: "music", label: qsTr("Music")}]
                Rectangle {
                    width: tabText.implicitWidth + Theme.px(56)
                    height: Theme.px(60)
                    radius: height / 2
                    color: page.kind === modelData.id ? Theme.accent : "transparent"
                    border.color: page.kind === modelData.id ? Theme.accent : Theme.border
                    Text {
                        id: tabText
                        anchors.centerIn: parent
                        text: modelData.label
                        color: page.kind === modelData.id ? "#0b1020" : Theme.text
                        font { family: Theme.font; pixelSize: Theme.fontBody; weight: Font.Bold }
                    }
                    MouseArea { anchors.fill: parent; onClicked: page.kind = modelData.id }
                }
            }
        }

        ListView {
            id: list
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: count > 0
            clip: true
            spacing: Theme.px(10)
            model: page.files
            keyNavigationEnabled: true
            highlightMoveDuration: Theme.fast
            preferredHighlightBegin: height * 0.3
            preferredHighlightEnd: height * 0.7
            highlightRangeMode: ListView.ApplyRange
            delegate: ListRow {
                width: list.width
                focus: ListView.isCurrentItem
                icon: page.kind === "video" ? "media" : "play"
                title: modelData.title
                subtitle: modelData.folder + " · " + page.fmtSize(modelData.size)
                onActivated: home.playMedia(modelData.path)
            }
        }
        Column {
            visible: list.count === 0
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: Theme.px(14)
            Item { width: 1; height: Theme.px(60) }
            Icon { name: "folder"; size: Theme.px(88); color: Theme.textDim; anchors.horizontalCenter: parent.horizontalCenter }
            Text {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                text: page.kind === "video" ? qsTr("No videos found") : qsTr("No music found")
                color: Theme.text
                font { family: Theme.font; pixelSize: Theme.fontLarge; weight: Font.Bold }
            }
            Text {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                text: page.kind === "video" ? qsTr("Put files in ~/Vídeos or plug in a USB drive. H.264, HEVC and VP9 are decoded in hardware when supported.")
                                            : qsTr("Put files in ~/Músicas or plug in a USB drive.")
                color: Theme.textDim
                font { family: Theme.font; pixelSize: Theme.fontSmall }
            }
        }
    }
}
