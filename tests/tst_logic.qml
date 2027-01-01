import QtQuick
import QtTest
import "../io.github.villenur.rollcall/contents/ui/logic.js" as Logic
TestCase {
    name: "Logic"
    function row(o) { return Object.assign({ id: "upkeep:a", name: "App", installed: "1.0", latest: "1.1", state: "waiting", status: "ready", size: 0, published: "", running: false }, o) }
    function test_due() {
        verify(!Logic.due(1e6, 0, 0, 0), "only when asked")
        verify(Logic.due(1e6, 0, 0, 6), "never checked")
        verify(!Logic.due(1e6, 1e6 - 6 * 3600 + 151, 0, 6))
        verify(Logic.due(1e6, 1e6 - 6 * 3600, 0, 6))
        verify(!Logic.due(1e6, 0, 1e6 - 100, 6), "just tried without a network")
        verify(Logic.due(1e6, 0, 1e6 - 300, 6))
        verify(Logic.due(1e6, 2e6, 2e6, 6), "the clock was wrong")
        // Turns come every 300 s, and an answer a few seconds after its turn.
        for (const i of Logic.INTERVALS.filter(i => i.hours > 0)) {
            const turns = i.hours * 12
            verify(!Logic.due(300 * (turns - 1), 5, 0, i.hours), i.text + ", too early")
            verify(Logic.due(300 * turns, 5, 0, i.hours), i.text)
        }
    }
    function test_restartText() {
        compare(Logic.restartText([{ name: "Clock" }]), "Clock was updated. Restart Plasma to use the new version.")
        compare(Logic.restartText([{ name: "Clock" }, { name: "Note" }]), "2 widgets were updated. Restart Plasma to use the new versions.")
        compare(Logic.hover([], [], 100, 90, false, [{ name: "Clock" }]).split("\n")[1], Logic.restartText([{ name: "Clock" }]))
    }
    function test_intervalIndex() {
        for (const i of Logic.INTERVALS) compare(Logic.INTERVALS[Logic.intervalIndex(Number(i.hours.toFixed(4)))].text, i.text)
        compare(Logic.intervalIndex(5), -1)
    }
    function test_shortest() { compare(Logic.shortest([0, 24, 6]), 6); compare(Logic.shortest([0]), 0); compare(Logic.shortest([]), 0) }
    function test_quoted() { compare(Logic.quoted("a'; rm b"), "'a'\\''; rm b'") }
    function test_texts() {
        compare(Logic.ago(59), "just now"); compare(Logic.ago(61), "1 min ago"); compare(Logic.ago(86400), "1 day ago"); compare(Logic.ago(200000), "2 days ago")
        compare(Logic.size(89160184), "89 MB"); compare(Logic.size(78192), "78 kB"); compare(Logic.size(0), "")
        compare(Logic.checkedText(1000, 0, false), "Not checked yet"); compare(Logic.checkedText(1000, 0, true), "No network")
        compare(Logic.checkedText(1000, 400, true), "No network, checked 10 min ago")
        compare(Logic.summary(row({ size: 89160184, published: "1970-01-01T00:00:00Z".replace("1970", "2026") }), Date.parse("2026-01-01T02:00:00Z") / 1000), "1.0 → 1.1 · 89 MB · released 2 h ago")
        compare(Logic.summary(row({ state: "fresh", latest: "1.0" }), 0), "1.0")
        compare(Logic.summary(row({ state: "skipped" }), 0), "1.0 → 1.1 · this version is skipped")
        compare(Logic.summary(row({ installed: "", status: "manual" }), 0), "1.1 · updated by hand")
    }
    function test_hover() {
        compare(Logic.hover([row({ state: "fresh" })], [], 100, 90, false, []), "All apps are up to date\nChecked just now")
        compare(Logic.hover([], [], 100, 0, false, []), "Not checked yet")
        compare(Logic.hover([row({ state: "failing" })], [], 100, 90, false, []), "No updates waiting\n1 app needs a look\nChecked just now")
        compare(Logic.hover([row({}), row({ state: "failing" }), row({ state: "failing" })], [], 100, 90, false, []).split("\n")[1], "2 apps need a look")
        compare(Logic.hover([row({}), row({ state: "skipped" })], [], 100, 90, false, []), "App 1.1\nChecked just now")
        compare(Logic.hover([1, 2, 3, 4, 5, 6, 7, 8].map(() => row({})), [], 100, 90, false, []).split("\n")[6], "and 2 more")
    }
    function test_heading() {
        const fresh = row({ state: "fresh" })
        compare(Logic.heading([row({}), fresh], [], 9), "Waiting (1)")
        compare(Logic.heading([fresh], [], 9), "All apps are up to date")
        compare(Logic.heading([fresh, row({ state: "failing" })], [], 9), "No updates waiting")
        compare(Logic.heading([fresh, row({ state: "skipped" })], [], 9), "No updates waiting")
        compare(Logic.heading([], [], 9), "No apps to check yet")
        compare(Logic.heading([], [{ name: "Upkeep", why: "x" }], 9), "The check didn't work")
        compare(Logic.heading([fresh], [{ name: "Upkeep", why: "x" }], 9), "No updates waiting", "Upkeep's apps are not known")
        compare(Logic.heading([], [], 0, false), "Press Check now to begin")
        compare(Logic.heading([], [], 0, true), "The first check starts soon")
    }
    function test_history() {
        const now = new Date(2026, 3, 12, 10).getTime() / 1000
        const d = Logic.withDays([{ at: now - 60 }, { at: now - 120 }, { at: now - 11 * 3600 }, { at: now - 40 * 86400 }], now).map(a => a.dayTitle)
        compare(d[0], "Today"); compare(d[1], ""); compare(d[2], "Yesterday"); compare(d[3], "3 Mar 2026")
        compare(Logic.historyLine({ from: "1", to: "2", result: "updated", detail: "" }), "1 → 2")
        compare(Logic.historyLine({ from: "2", to: "1", result: "restored", detail: "" }), "2 → 1 · went back")
        compare(Logic.historyLine({ from: "", to: "", result: "updated", detail: "3 updated" }), "3 updated")
    }
}
