// SPDX-License-Identifier: GPL-3.0-or-later
// Search with an on-screen keyboard usable with a controller.
import QtQuick
import QtQuick.Layouts
import ".."
import "../components"

FocusScope {
    id: page
    property string pageTitle: qsTr("Search")
    property var hints: [{btn: "A", text: qsTr("Type / Play")}, {btn: "X", text: qsTr("Delete")}, {btn: "B", text: qsTr("Back")}]
    property string query: ""
    // home.gameCount: re-evaluated on every library change (favourites, rescans)
    readonly property var results: { home.gameCount; return home.search(query) }
    focus: true
    Component.onCompleted: keys.forceActiveFocus()

    readonly property var keyRows: ["1234567890", "QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"]

    Keys.onPressed: (e) => {
        if (e.key === Qt.Key_F3 || e.key === Qt.Key_Backspace) { query = query.slice(0, -1); e.accepted = true }
        else if (e.text && e.text.length === 1 && /[\w ]/.test(e.text)) { query += e.text; e.accepted = true }
    }

    ColumnLayout {
        anchors { fill: parent; leftMargin: Theme.margin; rightMargin: Theme.margin; topMargin: Theme.px(10) }
        spacing: Theme.px(24)

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: Theme.px(84)
            radius: height / 2
            color: Theme.surface
            border.color: Theme.accent
            border.width: 2
            RowLayout {
                anchors { fill: parent; leftMargin: Theme.px(30); rightMargin: Theme.px(30) }
                Icon { name: "search"; size: Theme.px(36); color: Theme.accent }
                Text {
                    Layout.fillWidth: true
                    text: page.query === "" ? qsTr("Type a game name…") : page.query
                    color: page.query === "" ? Theme.textDim : Theme.text
                    font { family: Theme.font; pixelSize: Theme.fontLarge }
                }
                Text {
                    text: page.query === "" ? "" : (page.results.length === 1 ? qsTr("1 result") : qsTr("%1 results").arg(page.results.length))
                    color: Theme.textDim
                    font { family: Theme.font; pixelSize: Theme.fontSmall }
                }
            }
        }

        // on-screen keyboard
        FocusScope {
            id: keys
            Layout.alignment: Qt.AlignHCenter
            implicitWidth: kb.implicitWidth
            implicitHeight: kb.implicitHeight
            property int row: 1
            property int col: 0
            readonly property var rows: page.keyRows.concat([" ⌫"])
            function cur() { return rows[row].charAt(Math.min(col, rows[row].length - 1)) }
            Keys.onLeftPressed: col = Math.max(0, Math.min(col, rows[row].length - 1) - 1)
            Keys.onRightPressed: col = Math.min(rows[row].length - 1, col + 1)
            Keys.onUpPressed: row = Math.max(0, row - 1)
            Keys.onDownPressed: (e) => {
                if (row < rows.length - 1) row++
                else if (resultsGrid.count > 0) resultsGrid.forceActiveFocus()
            }
            function press() {
                const c = cur()
                if (c === "⌫") page.query = page.query.slice(0, -1)
                else page.query += (c === " " ? " " : c.toLowerCase())
                sounds.move()
            }
            Keys.onReturnPressed: press()
            Column {
                id: kb
                spacing: Theme.px(10)
                Repeater {
                    model: keys.rows
                    Row {
                        id: krow
                        property int r: index
                        anchors.horizontalCenter: parent.horizontalCenter
                        spacing: Theme.px(10)
                        Repeater {
                            model: modelData.length
                            Rectangle {
                                readonly property string ch: keys.rows[krow.r].charAt(index)
                                readonly property bool sel: keys.activeFocus && keys.row === krow.r && Math.min(keys.col, keys.rows[krow.r].length - 1) === index
                                width: ch === " " ? Theme.px(360) : Theme.px(76)
                                height: Theme.px(68)
                                radius: Theme.radiusSmall
                                color: sel ? Theme.accent : Theme.surface
                                border.color: sel ? Theme.accent : Theme.border
                                scale: sel ? 1.08 : 1
                                Behavior on scale { NumberAnimation { duration: Theme.fast } }
                                Text {
                                    anchors.centerIn: parent
                                    text: parent.ch === " " ? qsTr("space") : parent.ch
                                    color: parent.sel ? "#0b1020" : Theme.text
                                    font { family: Theme.font; pixelSize: Theme.fontBody; weight: Font.Bold }
                                }
                                MouseArea {
                                    anchors.fill: parent
                                    onClicked: { keys.row = krow.r; keys.col = index; keys.forceActiveFocus(); keys.press() }
                                }
                            }
                        }
                    }
                }
            }
        }

        GridView {
            id: resultsGrid
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            cellWidth: Theme.px(290)
            cellHeight: Theme.px(220)
            model: page.results
            keyNavigationEnabled: true
            Keys.onUpPressed: (e) => {
                if (currentIndex < Math.floor(width / cellWidth)) keys.forceActiveFocus()
                else moveCurrentIndexUp()
            }
            // FocusScope: the grid focuses the delegate root, which must hand the
            // focus to the card (GridView.isCurrentItem only exists on the root)
            delegate: FocusScope {
                width: resultsGrid.cellWidth
                height: resultsGrid.cellHeight
                GameCard {
                    anchors.centerIn: parent
                    game: modelData
                    focus: true
                    onActivated: home.launchGame(modelData.path)
                    onFavorite: home.toggleFavorite(modelData.path)
                }
            }
        }
    }
}
