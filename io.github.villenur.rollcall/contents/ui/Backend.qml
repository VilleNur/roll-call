pragma Singleton
import QtQml
import org.kde.plasma.plasma5support as P5
import "logic.js" as Logic

// One for all panels. It starts the helper when something is asked, and a timer looks every five minutes whether a check is due.
QtObject {
    id: backend
    property var rows: []
    property var errors: []
    property var history: []
    property bool loaded: false
    property bool offline: false
    property bool busy: false      // checking
    property int windows: 0        // terminal windows open
    property double checked: 0
    property var restart: []       // widgets that Plasma still runs in their old version
    property bool restarting: false
    property double opened: 0      // when the first of the open windows was opened
    property int answer: 0         // the list asked for when the last window was closed
    property double tried: 0
    property double now: Date.now() / 1000
    property string error: ""
    property string windowError: "" // kept until the next window or check
    property var wishes: ({})      // what each widget's settings say
    readonly property real everyHours: Logic.shortest(Object.values(wishes).map(w => w.hours))
    readonly property string helper: decodeURIComponent(Qt.resolvedUrl("../code/updates.py").toString().replace(/^file:\/\//, ""))
    property int seq: 0

    function wish(id, hours, notify) {
        const w = Object.assign({}, wishes)
        if (hours < 0) delete w[id]; else w[id] = { hours: hours, notify: notify }
        wishes = w
    }
    function ask(args) {
        seq += 1
        exec.connectSource("exec python3 -I " + [helper].concat(args).map(Logic.quoted).join(" ") + " #" + args[0] + ":" + seq)
    }
    function show() { now = Date.now() / 1000; ask(["show"]) }
    // Only a check by itself notifies: after a click the list is in front of you.
    function check(byHand) {
        if (busy) return
        busy = true
        windowError = ""
        tried = Date.now() / 1000
        ask(["check"].concat(!byHand && Object.values(wishes).some(w => w.notify) ? ["--notify"] : []))
    }
    function window(args) {
        if (windows === 0) opened = Date.now() / 1000
        windows += 1
        later.stop()
        windowError = ""
        ask(["terminal"].concat(args))
    }
    function restartPlasma() { if (windows === 0 && !restarting) { restarting = true; ask(["restart-plasma"]) } }
    function tick() {
        now = Date.now() / 1000
        if (loaded && Logic.due(now, checked, tried, everyHours)) check(false)
        // It may have been installed elsewhere, such as in a window of its own.
        else if (!busy && (restart.length || Logic.rowsIn(rows, ["waiting"]).length)) show()
    }

    property P5.DataSource exec: P5.DataSource {
        engine: "executable"
        onNewData: (source, data) => {
            disconnectSource(source)
            const [what, number] = source.slice(source.lastIndexOf("#") + 1).split(":")
            const failed = data["exit code"] !== 0
            backend.now = Date.now() / 1000
            if (what === "check") backend.busy = false
            if (what === "restart-plasma") backend.restarting = false
            if (what === "terminal") {
                backend.windows -= 1
                if (failed) backend.windowError = (data.stderr || "").trim().split("\n").pop() || "The update window didn't open."
                backend.show()
                if (backend.windows === 0) backend.answer = backend.seq
                return
            }
            if (failed) {
                backend.error = (data.stderr || "").trim().split("\n").pop() || "The helper program didn't start. Is Python 3 installed?"
                return
            }
            if (what === "open-upkeep") return
            if (what === "restart-plasma") { backend.show(); return } // only in a window of its own: on a panel this ends here
            let d
            try { d = JSON.parse(data.stdout) } catch (e) { backend.error = "The helper's answer could not be read."; return }
            backend.error = ""
            if (what === "history") { backend.history = d; return }
            backend.rows = d.rows; backend.errors = d.errors
            backend.checked = d.checked; backend.offline = d.offline
            backend.restart = d.restart
            backend.loaded = true
            if (Number(number) === backend.answer && backend.windows === 0 && d.autoRestart && d.restart.some(w => w.at >= backend.opened)) later.start()
        }
    }
    // A moment for other widgets to save, such as a note that was just written.
    property Timer later: Timer { interval: 3000; onTriggered: backend.restartPlasma() }
    property Timer clock: Timer { interval: 300000; repeat: true; running: backend.everyHours > 0; onTriggered: backend.tick() }
    // After login the network needs a moment, and other programs come first.
    property Timer first: Timer { interval: 60000; running: true; onTriggered: backend.tick() }
    Component.onCompleted: show()
}
