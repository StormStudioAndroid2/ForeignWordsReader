import ReadiumNavigator
import ReadiumShared
import UIKit
import shared

/// One page map per reader layout. Only the visible navigator can change the
/// reading location. A second navigator measures one resource at a time.
@MainActor
final class IosBookPagination: EPUBNavigatorDelegate {
    private let reader: EPUBNavigatorViewController
    private let configuration: EPUBNavigatorViewController.Configuration
    private let onChange: (Int32, Int32) -> Void
    private let order: [ReadiumShared.Link]
    private let indicesByHref: [String: [Int]]
    private var positionRanges = [Int: ClosedRange<Int>]()
    private var pages: BookPageMap
    private var size = CGSize.zero
    private var active = false
    private var measuring: EPUBNavigatorViewController?
    private var nextIndex = 0
    private var retriedIndex: Int?
    private var navigation: Task<Void, Never>?
    private var timeout: Task<Void, Never>?
    private var lastResult: (Int32, Int32) = (0, 0)

    init(
        reader: EPUBNavigatorViewController,
        configuration: EPUBNavigatorViewController.Configuration,
        onChange: @escaping (Int32, Int32) -> Void
    ) {
        self.reader = reader
        self.configuration = configuration
        self.onChange = onChange
        let publication = reader.publication
        let order = publication.readingOrder
        self.order = order
        indicesByHref = Dictionary(grouping: order.indices) { order[$0].url().normalized.string }
        pages = BookPageMap(resourceCount: Int32(order.count))
        // A spine may reference one document more than once. Only in that case
        // use positions to identify the occurrence, never as screen numbers.
        if indicesByHref.count < order.count {
            Task { [weak self] in
                guard let positions = try? await publication.positionsByReadingOrder().get(),
                      let self else { return }
                for (index, group) in positions.enumerated() {
                    if let first = group.first?.locations.position, let last = group.last?.locations.position {
                        self.positionRanges[index] = first ... last
                    }
                }
                self.visibleViewportChanged(reader.viewport)
            }
        }
    }

    func start(in parent: UIViewController) {
        active = true
        if reader.view.bounds.size != size {
            updateLayout(in: parent)
        } else {
            visibleViewportChanged(reader.viewport)
            if measuring == nil { beginMeasurement(in: parent) }
        }
    }

    func updateLayout(in parent: UIViewController) {
        let newSize = reader.view.bounds.size
        guard active, newSize.width > 0, newSize.height > 0, newSize != size else { return }
        let firstLayout = size == .zero
        endMeasurement()
        size = newSize
        pages = BookPageMap(resourceCount: Int32(order.count))
        publish(0, 0)
        if firstLayout || isFixed { visibleViewportChanged(reader.viewport) }
        beginMeasurement(in: parent)
    }

    func stop() {
        active = false
        endMeasurement()
    }

    private var isFixed: Bool { reader.publication.metadata.layout == .fixed }

    private func visibleIndex(in viewport: EPUBNavigatorViewController.Viewport) -> Int? {
        guard let href = viewport.readingOrder.first,
              let indices = indicesByHref[href.normalized.string] else { return nil }
        if indices.count == 1 { return indices.first }
        guard let position = viewport.positions?.lowerBound else { return nil }
        return indices.first { positionRanges[$0]?.contains(position) == true }
    }

    private func record(_ page: ScreenPage) {
        for index in indicesByHref[page.href.normalized.string] ?? [] {
            pages.record(resourceIndex: Int32(index), pageCount: page.count)
        }
    }

    func visibleViewportChanged(_ viewport: EPUBNavigatorViewController.Viewport?) {
        guard active, let viewport else { return }
        if isFixed {
            if let index = visibleIndex(in: viewport) { publishFixedPage(at: index) }
        } else if !reader.settings.scroll, let page = ScreenPage(viewport) {
            record(page)
            publishVisiblePage()
        }
    }

    private func publishVisiblePage() {
        guard let viewport = reader.viewport, let page = ScreenPage(viewport),
              let index = visibleIndex(in: viewport),
              pages.pageCount(resourceIndex: Int32(index)) == page.count else { return }
        publish(pages.currentPage(resourceIndex: Int32(index), localPage: page.number), pages.totalPages)
    }

    private func publish(_ current: Int32, _ total: Int32) {
        guard (current, total) != lastResult else { return }
        lastResult = (current, total)
        onChange(current, total)
    }

    private func beginMeasurement(in parent: UIViewController, from start: Int = 0, retry: Bool = false) {
        guard size != .zero, !isFixed, !reader.settings.scroll, pages.totalPages == 0,
              let first = (start..<order.count).first(where: { pages.pageCount(resourceIndex: Int32($0)) == 0 })
        else { return }
        nextIndex = first
        retriedIndex = retry ? first : nil
        // A custom reading order disables the positions service and preloading
        // in Readium 3.8. Both navigators otherwise use identical layout rules.
        guard let counter = try? EPUBNavigatorViewController(
            publication: reader.publication,
            initialLocation: nil,
            readingOrder: Array(order[first...]),
            config: configuration
        ) else { return }
        measuring = counter
        counter.delegate = self
        parent.addChild(counter)
        counter.view.frame = reader.view.frame
        counter.view.isUserInteractionEnabled = false
        counter.view.accessibilityElementsHidden = true
        // WebKit needs a window and animation frames to report its layout.
        parent.view.insertSubview(counter.view, belowSubview: reader.view)
        counter.didMove(toParent: parent)
        awaitMeasurement(first: true)
    }

    private func endMeasurement() {
        navigation?.cancel()
        timeout?.cancel()
        navigation = nil
        timeout = nil
        guard let counter = measuring else { return }
        measuring = nil
        counter.delegate = nil
        counter.willMove(toParent: nil)
        counter.view.removeFromSuperview()
        counter.removeFromParent()
    }

    private func awaitMeasurement(first: Bool) {
        navigation?.cancel()
        timeout?.cancel()
        while nextIndex < order.count, pages.pageCount(resourceIndex: Int32(nextIndex)) > 0 {
            nextIndex += 1
        }
        guard let counter = measuring, nextIndex < order.count else {
            endMeasurement()
            return
        }
        // A cold WebKit process can take longer to start than a normal page turn.
        let seconds: UInt64 = first && retriedIndex == nil ? 30 : 12
        timeout = Task { [weak self] in
            try? await Task.sleep(nanoseconds: seconds * 1_000_000_000)
            guard !Task.isCancelled else { return }
            self?.skipFailedMeasurement()
        }
        guard !first else { return }
        let link = order[nextIndex]
        navigation = Task { [weak self, weak counter] in
            guard !Task.isCancelled, let counter else { return }
            let moved = await counter.go(to: link, options: NavigatorGoOptions(animated: false))
            if !Task.isCancelled, !moved { self?.skipFailedMeasurement() }
        }
    }

    private func skipFailedMeasurement() {
        // Retry once in a fresh navigator. Otherwise one slow resource can
        // leave all following page numbers unavailable for the whole session.
        guard let parent = measuring?.parent else { return }
        let retry = retriedIndex != nextIndex && pages.pageCount(resourceIndex: Int32(nextIndex)) == 0
        endMeasurement()
        beginMeasurement(in: parent, from: retry ? nextIndex : nextIndex + 1, retry: retry)
    }

    func navigator(
        _ navigator: EPUBNavigatorViewController,
        viewportDidChange viewport: EPUBNavigatorViewController.Viewport?
    ) {
        guard navigator === measuring, let viewport, let page = ScreenPage(viewport),
              order[nextIndex].url().isEquivalentTo(page.href) else { return }
        if pages.pageCount(resourceIndex: Int32(nextIndex)) == 0 {
            record(page)
        }
        publishVisiblePage()
        nextIndex += 1
        awaitMeasurement(first: false)
    }

    func navigatorContentInset(_ navigator: VisualNavigator) -> UIEdgeInsets? { .zero }

    func navigator(_ navigator: Navigator, presentError error: NavigatorError) {
        NSLog("Readium pagination error: \(error)")
    }

    private func publishFixedPage(at index: Int) {
        // Mirror Readium's EPUBSpread grouping for fixed-layout publications.
        let settings = reader.settings
        let pairs = settings.spread == .always || (settings.spread == .auto && size.width > size.height)
        guard pairs else {
            publish(Int32(index + 1), Int32(order.count))
            return
        }
        let direction = reader.publication.metadata.readingProgression
        let rtl = direction == .rtl || direction == .btt
        var start = 0
        var current: Int32 = 0
        var total: Int32 = 0
        while start < order.count {
            total += 1
            if start <= index { current = total }
            var first = order[start].properties.page
            if start == 0 {
                if let offset = settings.offsetFirstPage { first = offset ? .center : nil }
                else if first == nil { first = .center }
            }
            let second = start + 1 < order.count ? order[start + 1].properties.page : .center
            let pair = (first == nil || first == (rtl ? .right : .left))
                && (second == nil || second == (rtl ? .left : .right))
            start += pair ? 2 : 1
        }
        publish(current, total)
    }
}

private struct ScreenPage {
    let href: AnyURL
    let number: Int32
    let count: Int32

    init?(_ viewport: EPUBNavigatorViewController.Viewport) {
        guard let href = viewport.readingOrder.first, let range = viewport.progressions[href] else { return nil }
        // In paginated mode Readium reports scrollX / scrollWidth through
        // (scrollX + innerWidth) / scrollWidth. A zero range is still loading.
        let screens = (1 / (range.upperBound - range.lowerBound)).rounded()
        guard screens >= 1, screens <= Double(Int32.max), range.lowerBound.isFinite else { return nil }
        self.href = href
        count = Int32(screens)
        number = Int32(min(screens, (range.lowerBound * screens).rounded() + 1))
    }
}
