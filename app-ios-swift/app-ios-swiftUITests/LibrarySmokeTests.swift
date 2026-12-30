import XCTest

final class ReaderPaginationTests: XCTestCase {
    func testTurnsInRestoredBookKeepTheSameTotal() throws {
        let app = XCUIApplication()
        app.launch()
        // The simulator may be clean. This check uses the existing readable EPUB
        // and returns to the same screen without importing a book into the library.
        if app.buttons["Open new book"].waitForExistence(timeout: 2) {
            throw XCTSkip("No EPUB to restore")
        }
        let counter = app.staticTexts["reader.pageCount"]
        func tap(_ x: CGFloat) {
            app.coordinate(withNormalizedOffset: CGVector(dx: x, dy: 0.5)).tap()
        }
        XCTAssertTrue(app.webViews.firstMatch.waitForExistence(timeout: 15))
        tap(0.5)
        let ready = NSPredicate(format: "label MATCHES %@", "[0-9]+/[0-9]+")
        let measured = XCTNSPredicateExpectation(predicate: ready, object: counter)
        guard XCTWaiter.wait(for: [measured], timeout: 180) == .completed else {
            XCTFail("No whole-book count after layout, got \(counter.label)")
            return
        }
        let values = counter.label.split(separator: "/").compactMap { Int($0) }
        let start = values[0]
        let total = values[1]
        guard total >= 5 else { throw XCTSkip("Need at least five screens") }
        let direction = total - start >= start - 1 ? 1 : -1
        let turns = min(40, max(total - start, start - 1))
        let outward = (1...turns).map { start + direction * $0 }
        let returning = (0..<turns).reversed().map { start + direction * $0 }
        var previous = start
        for target in outward + returning {
            let delta = target - previous
            tap(delta > 0 ? 0.9 : 0.1)
            let expected = NSPredicate(format: "label == %@", "\(target)/\(total)")
            let changed = XCTNSPredicateExpectation(predicate: expected, object: counter)
            guard XCTWaiter.wait(for: [changed], timeout: 5) == .completed else {
                XCTFail("From \(previous)/\(total) expected \(target)/\(total), got \(counter.label)")
                return
            }
            previous = target
        }
        XCTAssertEqual(counter.label, "\(start)/\(total)")
    }
}
