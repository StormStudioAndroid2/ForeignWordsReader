import XCTest

final class LibrarySmokeTests: XCTestCase {
    func testLibraryShowsTitleAndImportAction() {
        let app = XCUIApplication()
        app.launchArguments.append("--ui-test-show-library")
        app.launch()

        XCTAssertTrue(app.staticTexts["Foreign Words Reader"].waitForExistence(timeout: 15))
        let importButton = app.buttons["Open new book"]
        XCTAssertTrue(importButton.waitForExistence(timeout: 15))
        XCTAssertTrue(importButton.isEnabled)
    }
}

final class ReaderProgressTests: XCTestCase {
    private func openRestoredBook(_ app: XCUIApplication) throws {
        app.launch()
        // The simulator may be clean. This check uses the existing readable EPUB
        // and returns to the same screen without importing a book into the library.
        if app.buttons["Open new book"].waitForExistence(timeout: 2) {
            throw XCTSkip("No EPUB to restore")
        }
        showControls(app)
    }

    private func showControls(_ app: XCUIApplication) {
        XCTAssertTrue(app.webViews.firstMatch.waitForExistence(timeout: 15))
        app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
        XCTAssertTrue(app.sliders.firstMatch.waitForExistence(timeout: 5))
    }

    private func background(_ app: XCUIApplication) {
        XCUIDevice.shared.press(.home)
        // Give the reader's didEnterBackground observer time to flush the last locator.
        XCTAssertTrue(app.wait(for: .runningBackground, timeout: 5) || app.state == .runningBackgroundSuspended)
    }

    private func percent(_ label: String) throws -> Double {
        XCTAssertNotNil(label.range(of: #"^(?:0|[1-9][0-9]?|100),[0-9]%$"#, options: .regularExpression))
        let value = try XCTUnwrap(Double(label.dropLast().replacingOccurrences(of: ",", with: ".")))
        XCTAssertTrue((0...100).contains(value))
        return value
    }

    func testProgressUpdatesAndRestoresAfterPageTurns() throws {
        let app = XCUIApplication()
        try openRestoredBook(app)
        let progress = app.staticTexts["reader.progress"]
        XCTAssertTrue(progress.waitForExistence(timeout: 5))
        XCTAssertTrue(app.sliders.firstMatch.isEnabled)
        let original = progress.label
        let start = try percent(original)
        let forward = start < 50
        func turn(forward: Bool) {
            app.coordinate(withNormalizedOffset: CGVector(dx: forward ? 0.9 : 0.1, dy: 0.5)).tap()
        }
        func waitForLabel(_ predicate: NSPredicate) -> Bool {
            let expectation = XCTNSPredicateExpectation(predicate: predicate, object: progress)
            return XCTWaiter.wait(for: [expectation], timeout: 3) == .completed
        }

        // Adjacent screens can have the same rounded percentage on a long book.
        var turns = 0
        defer {
            for _ in 0..<turns {
                turn(forward: !forward)
            }
            XCTAssertTrue(waitForLabel(NSPredicate(format: "label == %@", original)))
            background(app)
        }
        for _ in 0..<4 {
            turn(forward: forward)
            turns += 1
            if waitForLabel(NSPredicate(format: "label != %@", original)) { break }
        }
        let changed = progress.label
        let moved = try percent(changed)
        XCTAssertTrue(forward ? moved > start : moved < start)

        background(app)
        app.terminate()
        app.launch()
        showControls(app)
        XCTAssertTrue(waitForLabel(NSPredicate(format: "label == %@", changed)))
    }
}
