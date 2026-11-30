// SPDX-License-Identifier: GPL-3.0-or-later
// Library: platforms on the left, games of the selected platform on the right.
import QtQuick
import QtQuick.Layouts
import ".."
import "../components"

FocusScope {
    id: page
    property string pageTitle: qsTr("Games")
    property var hints: [{btn: "A", text: qsTr("Play")}, {btn: "Y", text: qsTr("Favorite")},
                         {btn: "X", text: qsTr("Search")}, {btn: "B", text: qsTr("Back")}]
    property var current: platformList.currentIndex >= 0 && platformList.count > 0
                          ? platformList.model[platformList.currentIndex] : null
    // A binding, never assigned: reading home.gameCount (notified on every
    // library change: rescans, play statistics after a game, favourites) makes
    // it re-evaluate; an assignment from a signal handler would break it and
    // freeze the grid on one platform.
    readonly property var currentGames: { home.gameCount; return current ? home.games(current.id) : [] }
    focus: true

    // platforms that have games first, then the rest
    readonly property var sortedPlatforms: {
        const p = home.platforms.map((x, i) => Object.assign({order: i}, x))
        p.sort((a, b) => ((b.count > 0) - (a.count > 0)) || (a.order - b.order))
        return p
    }

    Keys.onPressed: (e) => {
        if (e.key === Qt.Key_F3) { win.open("SearchPage"); e.accepted = true }
    }

    RowLayout {
        anchors { fill: parent; leftMargin: Theme.margin; rightMargin: Theme.margin; topMargin: Theme.px(10) }
        spacing: Theme.px(40)

        // ---- platforms ----
        ListView {
            id: platformList
            Layout.preferredWidth: Theme.px(470)
            Layout.fillHeight: true
            model: page.sortedPlatforms
            spacing: Theme.px(10)
            clip: true
            focus: true
            keyNavigationEnabled: true
            highlightMoveDuration: Theme.fast
            preferredHighlightBegin: height * 0.3
            preferredHighlightEnd: height * 0.7
            highlightRangeMode: ListView.ApplyRange
            KeyNavigation.right: grid.count > 0 ? grid : null
            delegate: ListRow {
                width: platformList.width
                focus: ListView.isCurrentItem
                title: modelData.name
                subtitle: modelData.ready ? modelData.emulators.join(" · ")
                                          : qsTr("Emulator not installed")
                value: modelData.count > 0 ? modelData.count : ""
                valueColor: Theme.accent
                opacity: modelData.count > 0 || ListView.isCurrentItem ? 1 : 0.6
                onActivated: if (grid.count > 0) grid.forceActiveFocus()
                Rectangle {
                    anchors { left: parent.left; top: parent.top; bottom: parent.bottom; margins: Theme.px(14) }
                    width: Theme.px(6); radius: width / 2
                    color: modelData.color === "#1f1f1f" ? Theme.textDim : modelData.color
                }
            }
        }

        // ---- games of the selected platform ----
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: Theme.px(18)

            Text {
                text: page.current ? page.current.name : ""
                color: Theme.text
                font { family: Theme.font; pixelSize: Theme.fontTitle; weight: Font.Black }
            }
            Text {
                visible: page.current !== null
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                color: Theme.textDim
                font { family: Theme.font; pixelSize: Theme.fontSmall }
                text: !page.current ? "" :
                      (page.current.ready ? qsTr("Folder: %1/%2").arg(home.gamesDir).arg(page.current.folder)
                                          : qsTr("Install one of: %1").arg(page.current.packages.join(", ")))
                      + (page.current.expectation === "experimental" ? "  ·  " + qsTr("Experimental on this hardware") : "")
            }

            GridView {
                id: grid
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: count > 0
                clip: true
                cellWidth: Theme.px(290)
                cellHeight: Theme.px(220)
                model: page.currentGames
                keyNavigationEnabled: true
                highlightMoveDuration: Theme.fast
                KeyNavigation.left: platformList
                Keys.onLeftPressed: (e) => {
                    if (currentIndex % Math.max(1, Math.floor(width / cellWidth)) === 0) platformList.forceActiveFocus()
                    else moveCurrentIndexLeft()
                }
                // FocusScope: the grid focuses the delegate root, which must hand the
                // focus to the card (GridView.isCurrentItem only exists on the root)
                delegate: FocusScope {
                    width: grid.cellWidth
                    height: grid.cellHeight
                    GameCard {
                        anchors.centerIn: parent
                        game: modelData
                        focus: true
                        onActivated: home.launchGame(modelData.path)
                        onFavorite: home.toggleFavorite(modelData.path)
                    }
                }
            }

            // empty state for the selected platform
            Item {
                visible: grid.count === 0
                Layout.fillWidth: true
                Layout.fillHeight: true
                Column {
                    anchors.centerIn: parent
                    spacing: Theme.px(16)
                    width: Math.min(parent.width, Theme.px(820))
                    Icon { name: "folder"; size: Theme.px(88); color: Theme.textDim; anchors.horizontalCenter: parent.horizontalCenter }
                    Text {
                        width: parent.width
                        horizontalAlignment: Text.AlignHCenter
                        wrapMode: Text.WordWrap
                        color: Theme.text
                        font { family: Theme.font; pixelSize: Theme.fontLarge; weight: Font.Bold }
                        text: qsTr("No games for this console yet")
                    }
                    Text {
                        width: parent.width
                        horizontalAlignment: Text.AlignHCenter
                        wrapMode: Text.WordWrap
                        color: Theme.textDim
                        font { family: Theme.font; pixelSize: Theme.fontSmall }
                        text: page.current ? qsTr("Copy your own game files (%1) to %2/%3, then choose Rescan in Settings.")
                                             .arg(page.current.id === "arcade" ? ".zip" : qsTr("supported formats"))
                                             .arg(home.gamesDir).arg(page.current.folder) : ""
                    }
                }
            }
        }
    }
}
