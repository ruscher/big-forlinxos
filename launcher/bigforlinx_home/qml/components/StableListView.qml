// SPDX-License-Identifier: GPL-3.0-or-later
// A ListView for rows rebuilt often from live state (networks found, devices
// connected): the model is replaced only when its content really changes,
// and the focused row stays focused - matched by kind/key/id/title - instead
// of the focus jumping to the first row (where the next A press would act
// on the wrong thing, e.g. turn the Wi-Fi off).
import QtQuick

ListView {
    id: view
    property var rows: []
    function rowKey(r) { return r ? [r.kind, r.key, r.id, r.title].join("|") : "" }
    onRowsChanged: Qt.callLater(sync)
    Component.onCompleted: sync()
    function sync() {
        const fresh = rows || []
        if (model && JSON.stringify(fresh) === JSON.stringify(model)) return
        const idx = currentIndex
        const key = model && idx >= 0 && idx < model.length ? rowKey(model[idx]) : ""
        model = fresh
        let i = fresh.findIndex(r => rowKey(r) === key)
        if (i < 0) i = Math.min(Math.max(idx, 0), fresh.length - 1)
        currentIndex = i
        if (i >= 0) positionViewAtIndex(i, ListView.Contain)
    }
}
