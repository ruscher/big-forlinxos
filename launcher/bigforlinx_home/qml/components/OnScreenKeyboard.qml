// SPDX-License-Identifier: GPL-3.0-or-later
// On-screen keyboard for the TV: D-pad moves, A types, B erases, Y shifts,
// X adds a space, START confirms, LB/RB switch fields. A physical keyboard types directly.
// It edits `target.text`; `accepted` fires on OK / Enter. Without a target
// (the controller's keyboard for other programs, padmouse.py) every key is
// a signal instead: typed(c), erased().
import QtQuick
import ".."

FocusScope {
    id: kb
    property Item target: null
    property bool allowSpace: true
    property var charFilter: null     // RegExp a typed character must match
    property bool lowercase: false    // type letters in lowercase (host names)
    property string okLabel: qsTr("OK")
    property bool accents: false      // a layer with á ç ñ...: typing Portuguese in other programs
    property bool showCursor: false   // highlight the key without the focus (a window that never takes it)
    signal accepted()
    signal typed(string c)            // no target: a character to type
    signal erased()                   // no target: erase one character
    signal previousField()
    signal nextField()
    signal cancel()          // B / Esc with an empty field

    property int mode: 0     // 0 lower, 1 upper, 2 symbols, 3 accents
    property int row: 1
    property int col: 0

    readonly property var layouts: [
        ["1234567890", "qwertyuiop", "asdfghjkl-", "zxcvbnm._@"],
        ["1234567890", "QWERTYUIOP", "ASDFGHJKL-", "ZXCVBNM._@"],
        ["1234567890", "!#$%&*()+=", "[]{};:'\"/\\", "?,<>|~^`_@"],
        ["áàâãäéèêëí", "ìîïóòôõöúù", "ûüçñÁÀÂÃÉÊ", "ÍÓÔÕÚÇÑ¿¡€"]
    ]
    // bottom row: special keys
    readonly property var specials: accents ? [
        {id: "shift", label: "⇧", w: 2},
        {id: "sym", label: mode === 2 ? "abc" : "#+=", w: 1},
        {id: "acc", label: mode === 3 ? "abc" : "áç", w: 1},
        {id: "space", label: qsTr("space"), w: 4},
        {id: "back", label: "⌫", w: 2},
        {id: "ok", label: kb.okLabel, w: 2}
    ] : [
        {id: "shift", label: "⇧", w: 2},
        {id: "sym", label: mode === 2 ? "abc" : "#+=", w: 2},
        {id: "space", label: qsTr("space"), w: 4},
        {id: "back", label: "⌫", w: 2},
        {id: "ok", label: kb.okLabel, w: 2}
    ]
    readonly property var rows: {
        const r = layouts[mode].map(s => s.split("").map(c => ({id: "char", label: c, w: 1})))
        r.push(specials)
        return r
    }
    readonly property int unit: Theme.px(72)
    readonly property int keyGap: Theme.px(8)

    implicitWidth: 12 * unit + 11 * keyGap
    implicitHeight: rows.length * unit + (rows.length - 1) * keyGap

    function type(c) {
        if (lowercase) c = c.toLowerCase()
        if (c === " " && !allowSpace) return
        if (charFilter && !charFilter.test(c)) { sounds.back(); return }
        if (target) target.text += c
        else typed(c)
        if (mode === 1) mode = 0          // one-shot shift, like phones
    }
    function erase() {
        if (!target) erased()
        else if (target.text.length > 0) target.text = target.text.slice(0, -1)
        else cancel()
    }
    function press(k) {
        sounds.select()
        switch (k.id) {
        case "char": type(k.label); break
        case "shift": mode = mode === 1 ? 0 : 1; break
        case "sym": mode = mode === 2 ? 0 : 2; break
        case "acc": mode = mode === 3 ? 0 : 3; break
        case "space": type(" "); break
        case "back": erase(); break
        case "ok": accepted(); break
        }
    }
    function clampCol() { col = Math.min(col, rows[row].length - 1) }
    // keep the horizontal position when moving between rows of different widths
    function colAt(r, x) {
        let acc = 0
        for (let i = 0; i < rows[r].length; i++) {
            acc += rows[r][i].w
            if (x < acc) return i
        }
        return rows[r].length - 1
    }
    function xOf(r, c) {
        let acc = 0
        for (let i = 0; i < c; i++) acc += rows[r][i].w
        return acc + rows[r][c].w / 2
    }

    Keys.onPressed: (e) => { e.accepted = handle(e.key, e.text) }
    // one key (Qt.Key_*): the controller's buttons arrive as keys without text
    function handle(key, text) {
        const e = {key: key, text: text || ""}
        switch (e.key) {
        case Qt.Key_Left: col = (col - 1 + rows[row].length) % rows[row].length; sounds.move(); break
        case Qt.Key_Right: col = (col + 1) % rows[row].length; sounds.move(); break
        case Qt.Key_Up: if (row > 0) { const x = xOf(row, col); row--; col = colAt(row, x); sounds.move() } break
        case Qt.Key_Down: if (row < rows.length - 1) { const x = xOf(row, col); row++; col = colAt(row, x); sounds.move() } break
        case Qt.Key_Return: case Qt.Key_Enter:
            // gamepad A arrives as Return without text (KeyForwarder): press
            // the highlighted key; a real Enter key carries "\r": submit
            if (e.text === "") press(rows[row][col])
            else accepted()
            break
        case Qt.Key_Escape: case Qt.Key_Backspace: erase(); break
        case Qt.Key_F2: mode = mode === 0 ? 1 : 0; break          // Y: shift
        case Qt.Key_F3: type(" "); break                         // X: space
        case Qt.Key_Menu: accepted(); break                      // START: OK
        case Qt.Key_PageUp: case Qt.Key_Backtab: previousField(); break
        case Qt.Key_PageDown: case Qt.Key_Tab: nextField(); break
        default:
            if (e.text.length === 1 && e.text >= " " && e.text !== "\x7f") type(e.text)
            else return false
        }
        return true
    }

    Column {
        spacing: kb.keyGap
        Repeater {
            model: kb.rows
            Row {
                id: rowItem
                required property var modelData
                required property int index
                spacing: kb.keyGap
                anchors.horizontalCenter: parent ? parent.horizontalCenter : undefined
                Repeater {
                    model: rowItem.modelData
                    Rectangle {
                        required property var modelData
                        required property int index
                        readonly property bool current: (kb.activeFocus || kb.showCursor) && kb.row === rowItem.index && kb.col === index
                        width: modelData.w * kb.unit + (modelData.w - 1) * kb.keyGap
                        height: kb.unit
                        radius: Theme.radiusSmall
                        color: current ? Theme.accent
                             : (modelData.id === "ok" ? Qt.darker(Theme.accent, 1.6)
                             : (modelData.id === "shift" && kb.mode === 1 ? Qt.darker(Theme.accent, 2.2) : Theme.surface2))
                        border.width: current ? 0 : 1
                        border.color: Theme.border
                        scale: current ? 1.08 : 1
                        Behavior on scale { NumberAnimation { duration: Theme.fast } }
                        Text {
                            anchors.centerIn: parent
                            text: parent.modelData.label
                            color: parent.current ? Theme.bg : Theme.text
                            font.pixelSize: parent.modelData.id === "char" ? Theme.fontLarge : Theme.fontBody
                            font.bold: parent.modelData.id !== "char"
                        }
                        MouseArea {
                            anchors.fill: parent
                            onClicked: { kb.row = rowItem.index; kb.col = parent.index; kb.press(parent.modelData) }
                        }
                    }
                }
            }
        }
    }
}
