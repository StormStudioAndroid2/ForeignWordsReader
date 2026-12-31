import SwiftUI
import Translation
import UIKit
import shared

struct ReaderView: View {
    private let component: ReaderComponent

    @StateValue
    private var model: ReaderComponentModel
    @StateValue
    private var searchModel: SearchComponentModel
    @StateValue
    private var wordsModel: WordsComponentModel
    @ObservedObject
    private var readerState: IosReaderState
    @State
    private var overlayVisible = false
    @State
    private var translationText = ""
    @State
    private var translationPresented = false
    @State
    private var simulatorTranslationAlertPresented = false

    init(_ component: ReaderComponent) {
        self.component = component
        _model = StateValue(component.model)
        _searchModel = StateValue(component.search.model)
        _wordsModel = StateValue(component.words.model)
        readerState = (component as? DefaultIosReaderComponent)?.readerState ?? IosReaderState()
    }

    var body: some View {
        ZStack(alignment: .top) {
            content
            if searchModel.isVisible {
                ReaderSearchOverlay(
                    component: component.search,
                    model: searchModel
                )
                .transition(.opacity)
            }
            if wordsModel.isVisible {
                ReaderWordsOverlay(
                    component: component.words,
                    model: wordsModel
                )
                .transition(.opacity)
            }
        }
        .animation(.easeInOut(duration: 0.2), value: searchModel.isVisible)
        .animation(.easeInOut(duration: 0.2), value: wordsModel.isVisible)
        .navigationBarTitle(readerTitle, displayMode: .inline)
        .modifier(
            ReaderTranslationPresentationModifier(
                text: translationText,
                isPresented: $translationPresented
            )
        )
        .alert(
            "Translation unavailable",
            isPresented: $simulatorTranslationAlertPresented
        ) {
            Button("OK", role: .cancel) {}
        } message: {
            Text("Translation is unavailable in the iOS Simulator. Run the app on a physical device to test translation.")
        }
    }

    private var readerTitle: String {
        let trimmedTitle = model.title.trimmingCharacters(in: .whitespacesAndNewlines)
        return trimmedTitle.isEmpty ? "EPUB Reader" : trimmedTitle
    }

    @ViewBuilder
    private var content: some View {
        switch readerState.phase {
        case .loading:
            LoadingReaderView()
        case let .ready(reader):
            ZStack {
                EpubNavigatorContainer(
                    reader: reader,
                    onCenterTap: {
                        overlayVisible.toggle()
                    },
                    onTranslationRequested: { text in
                        presentTranslation(text)
                    }
                )
                .padding([.bottom, .top])
                ReaderChromeOverlay(
                    visible: overlayVisible && !searchModel.isVisible && !wordsModel.isVisible,
                    progress: model.readingProgress,
                    onSearchClicked: {
                        component.search.onOpenRequested()
                    },
                    onWordsClicked: {
                        component.words.onOpenRequested()
                    },
                    onProgressSeeked: { progress in
                        Task {
                            await reader.goToProgress(progress)
                        }
                    }
                )
            }
            .ignoresSafeArea(edges: .bottom)
        case let .error(message):
            ErrorReaderView(
                message: message,
                onBackClicked: component.onBackClicked
            )
        }
    }

    private func presentTranslation(_ text: String) {
        guard !translationPresented, !simulatorTranslationAlertPresented else {
            return
        }

        #if targetEnvironment(simulator)
        simulatorTranslationAlertPresented = true
        #else
        if #available(iOS 17.4, *) {
            translationText = text
            translationPresented = true
        }
        #endif
    }
}

private struct ReaderTranslationPresentationModifier: ViewModifier {
    let text: String
    @Binding var isPresented: Bool

    @ViewBuilder
    func body(content: Content) -> some View {
        if #available(iOS 17.4, *) {
            content.translationPresentation(
                isPresented: $isPresented,
                text: text
            )
        } else {
            content
        }
    }
}

private struct ReaderChromeOverlay: View {
    let visible: Bool
    let progress: Double
    let onSearchClicked: () -> Void
    let onWordsClicked: () -> Void
    let onProgressSeeked: (Double) -> Void

    var body: some View {
        ZStack {
            if visible {
                VStack(spacing: 0) {
                    ReaderTopStripe(
                        onSearchClicked: onSearchClicked,
                        onWordsClicked: onWordsClicked
                    )
                    Spacer()
                    ReaderBottomStripe(
                        progress: progress,
                        onProgressSeeked: onProgressSeeked
                    )
                }
                .transition(.opacity)
            }
        }
        .animation(.easeInOut(duration: 0.2), value: visible)
    }
}

private struct ReaderTopStripe: View {
    let onSearchClicked: () -> Void
    let onWordsClicked: () -> Void

    var body: some View {
        HStack(spacing: 0) {
            ReaderChromeAction(
                title: "Search",
                systemImage: "magnifyingglass",
                isEnabled: true,
                action: onSearchClicked
            )
            ReaderChromeAction(
                title: "Words",
                systemImage: "textformat",
                isEnabled: true,
                action: onWordsClicked
            )
            ReaderChromeAction(
                title: "Contents",
                systemImage: "list.bullet",
                isEnabled: false,
                action: {}
            )
            ReaderChromeAction(
                title: "Settings",
                systemImage: "gearshape",
                isEnabled: false,
                action: {}
            )
        }
        .padding(.horizontal, 8)
        .frame(maxWidth: .infinity)
        .frame(height: 72)
        .background(Color(.systemBackground).opacity(0.94))
        .shadow(radius: 4, y: 2)
    }
}

private struct ReaderChromeAction: View {
    let title: String
    let systemImage: String
    let isEnabled: Bool
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            VStack(spacing: 4) {
                Image(systemName: systemImage)
                    .font(.system(size: 17, weight: .semibold))
                Text(title)
                    .font(.caption2.weight(.semibold))
                    .lineLimit(1)
                    .minimumScaleFactor(0.8)
            }
            .foregroundColor(isEnabled ? .accentColor : .secondary)
            .frame(maxWidth: .infinity)
            .frame(height: 56)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .disabled(!isEnabled)
        .opacity(isEnabled ? 1 : 0.45)
        .frame(maxWidth: .infinity)
    }
}

private struct ReaderBottomStripe: View {
    let progress: Double
    let onProgressSeeked: (Double) -> Void
    @State
    private var sliderProgress = 0.0
    @State
    private var isDragging = false

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(verbatim: ReaderProgress.shared.format(progress: sliderProgress))
                .font(.subheadline)
                .monospacedDigit()
                .accessibilityIdentifier("reader.progress")
            Slider(
                value: Binding(
                    get: { sliderProgress },
                    set: { value in
                        isDragging = true
                        sliderProgress = value.clampedProgress
                    }
                ),
                in: 0...1,
                onEditingChanged: { editing in
                    isDragging = editing
                    if !editing {
                        onProgressSeeked(sliderProgress.clampedProgress)
                    }
                }
            )
        }
            .padding(.horizontal, 16)
            .padding(.vertical, 10)
            .frame(maxWidth: .infinity)
            .frame(height: 88)
            .background(Color(.systemBackground).opacity(0.94))
            .shadow(radius: 4, y: -2)
            .onAppear {
                sliderProgress = progress.clampedProgress
            }
            .onChange(of: progress) { newProgress in
                if !isDragging {
                    sliderProgress = newProgress.clampedProgress
                }
            }
    }
}

private struct LoadingReaderView: View {
    var body: some View {
        VStack(spacing: 16) {
            ProgressView()
            Text("Opening EPUB...")
                .foregroundColor(.secondary)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

private struct ErrorReaderView: View {
    let message: String
    let onBackClicked: () -> Void

    var body: some View {
        VStack(spacing: 16) {
            Text(message)
                .multilineTextAlignment(.center)
            Button("Back to library", action: onBackClicked)
                .buttonStyle(.borderedProminent)
        }
        .padding(24)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

private struct EpubNavigatorContainer: UIViewControllerRepresentable {
    let reader: IosEpubReaderViewController
    let onCenterTap: () -> Void
    let onTranslationRequested: (String) -> Void

    func makeUIViewController(context: Context) -> IosEpubReaderViewController {
        reader.onCenterTap = onCenterTap
        reader.onTranslationRequested = onTranslationRequested
        return reader
    }

    func updateUIViewController(_ uiViewController: IosEpubReaderViewController, context: Context) {
        uiViewController.onCenterTap = onCenterTap
        uiViewController.onTranslationRequested = onTranslationRequested
    }

    static func dismantleUIViewController(
        _ uiViewController: IosEpubReaderViewController,
        coordinator: Void
    ) {
        uiViewController.onCenterTap = {}
        uiViewController.onTranslationRequested = { _ in }
    }
}

private struct ReaderSearchOverlay: View {
    let component: SearchComponent
    let model: SearchComponentModel

    var body: some View {
        GeometryReader { geometry in
            ZStack(alignment: .top) {
                Color.black.opacity(0.35)
                    .ignoresSafeArea()
                    .onTapGesture {
                        component.onDismissRequested()
                    }

                VStack(spacing: 14) {
                    HStack {
                        Text("Search in book")
                            .font(.headline)
                        Spacer()
                        Button {
                            component.onDismissRequested()
                        } label: {
                            Image(systemName: "xmark")
                                .font(.system(size: 17, weight: .semibold))
                                .foregroundColor(.accentColor)
                                .frame(width: 44, height: 44)
                                .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel("Close search")
                    }

                    HStack(spacing: 8) {
                        TextField(
                            "Word or phrase",
                            text: Binding(
                                get: { model.query },
                                set: { component.onQueryChanged(query: $0) }
                            )
                        )
                        .textFieldStyle(.plain)
                        .font(.body)
                        .padding(.horizontal, 12)
                        .frame(height: 44)
                        .background(
                            RoundedRectangle(cornerRadius: 8)
                                .fill(Color(.secondarySystemBackground))
                        )
                        .overlay(
                            RoundedRectangle(cornerRadius: 8)
                                .stroke(Color(.separator), lineWidth: 0.5)
                        )

                        Button("Search") {
                            component.onSearchSubmitted()
                        }
                        .buttonStyle(.borderedProminent)
                        .font(.body.weight(.semibold))
                        .frame(height: 44)
                        .controlSize(.regular)
                    }

                    HStack {
                        Text(summaryText)
                            .font(.subheadline)
                            .foregroundColor(summaryColor)
                        Spacer()
                        if !model.query.isEmpty || !model.results.isEmpty {
                            Button("Clear") {
                                component.onClearQueryClicked()
                            }
                        }
                    }

                    switch model.status {
                    case .idle:
                        ReaderSearchEmptyState(message: "Search opens matching passages with context.")
                    case .loading:
                        Spacer()
                        ProgressView()
                        Spacer()
                    case .empty:
                        ReaderSearchEmptyState(message: "No matches found for \"\(model.query)\".")
                    case .error:
                        ReaderSearchEmptyState(message: model.errorMessage ?? "Search failed.")
                    case .results:
                        List {
                            ForEach(model.results, id: \.id) { item in
                                ReaderSearchResultRow(
                                    item: item,
                                    isSelected: item.locatorJson == model.selectedLocatorJson
                                ) {
                                    component.onResultClicked(locatorJson: item.locatorJson)
                                }
                                .listRowInsets(EdgeInsets(top: 8, leading: 0, bottom: 8, trailing: 0))
                                .listRowBackground(Color.clear)
                                .onAppear {
                                    if item.id == model.results.last?.id, model.canLoadMore, !model.isLoadingMore {
                                        component.onLoadNextPage()
                                    }
                                }
                            }

                            if model.isLoadingMore {
                                HStack {
                                    Spacer()
                                    ProgressView()
                                    Spacer()
                                }
                                .listRowBackground(Color.clear)
                            }
                        }
                        .listStyle(.plain)
                    default:
                        ReaderSearchEmptyState(message: "Search is unavailable.")
                    }
                }
                .padding(16)
                .frame(maxWidth: .infinity)
                .frame(height: geometry.size.height * 0.82)
                .background(Color(.systemBackground))
                .overlay(alignment: .bottom) {
                    Divider()
                }
            }
        }
        .ignoresSafeArea(edges: .bottom)
    }

    private var summaryText: String {
        switch model.status {
        case .idle:
            return "Enter a word or phrase."
        case .loading:
            return "Searching..."
        case .results:
            return "\(model.results.count) results loaded"
        case .empty:
            return "No matches found."
        case .error:
            return model.errorMessage ?? "Search failed."
        default:
            return ""
        }
    }

    private var summaryColor: Color {
        model.status == .error ? .red : .secondary
    }
}

private struct ReaderSearchResultRow: View {
    let item: ReaderSearchResultItem
    let isSelected: Bool
    let onTap: () -> Void

    var body: some View {
        Button(action: onTap) {
            VStack(alignment: .leading, spacing: 8) {
                Text(item.title)
                    .font(.headline)
                    .foregroundColor(.primary)
                    .frame(maxWidth: .infinity, alignment: .leading)

                (
                    Text(item.before)
                        .foregroundColor(.primary)
                    + Text(item.highlight)
                        .foregroundColor(.primary)
                        .fontWeight(.bold)
                    + Text(item.after)
                        .foregroundColor(.primary)
                )
                .font(.body)
                .frame(maxWidth: .infinity, alignment: .leading)

                Text(searchProgressLabel(item))
                    .font(.caption)
                    .foregroundColor(.secondary)
                    .frame(maxWidth: .infinity, alignment: .leading)
            }
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(
                RoundedRectangle(cornerRadius: 12)
                    .fill(isSelected ? Color.accentColor.opacity(0.12) : Color(.secondarySystemBackground))
            )
        }
        .buttonStyle(.plain)
    }
}

private struct ReaderSearchEmptyState: View {
    let message: String

    var body: some View {
        VStack {
            Spacer()
            Text(message)
                .foregroundColor(.secondary)
                .multilineTextAlignment(.center)
            Spacer()
        }
        .frame(maxWidth: .infinity)
    }
}

private struct ReaderWordsOverlay: View {
    let component: WordsComponent
    let model: WordsComponentModel

    var body: some View {
        GeometryReader { geometry in
            ZStack(alignment: .top) {
                Color.black.opacity(0.35)
                    .ignoresSafeArea()
                    .onTapGesture {
                        component.onDismissRequested()
                    }

                VStack(spacing: 14) {
                    HStack {
                        Text("Frequent words")
                            .font(.headline)
                        Spacer()
                        Button {
                            component.onDismissRequested()
                        } label: {
                            Image(systemName: "xmark")
                                .font(.system(size: 17, weight: .semibold))
                                .foregroundColor(.accentColor)
                                .frame(width: 44, height: 44)
                                .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel("Close words")
                    }

                    Text(summaryText)
                        .font(.subheadline)
                        .foregroundColor(summaryColor)
                        .frame(maxWidth: .infinity, alignment: .leading)

                    if model.status == .loaded {
                        Text("Grouped forms from this book. Numbers show how many times each word appears.")
                            .font(.footnote)
                            .foregroundColor(.secondary)
                            .frame(maxWidth: .infinity, alignment: .leading)
                    }

                    switch model.status {
                    case .idle, .loading:
                        Spacer()
                        ProgressView()
                        Spacer()
                    case .empty:
                        ReaderWordsEmptyState(message: "No frequent words are ready for this book yet.")
                    case .error:
                        ReaderWordsEmptyState(message: model.errorMessage ?? "Could not load frequent words.")
                    case .loaded:
                        List {
                            ForEach(model.items, id: \.lemma) { item in
                                ReaderWordRow(item: item)
                                    .listRowInsets(EdgeInsets(top: 8, leading: 0, bottom: 8, trailing: 0))
                                    .listRowBackground(Color.clear)
                            }
                        }
                        .listStyle(.plain)
                    default:
                        ReaderWordsEmptyState(message: "Words are unavailable.")
                    }
                }
                .padding(16)
                .frame(maxWidth: .infinity)
                .frame(height: geometry.size.height * 0.82)
                .background(Color(.systemBackground))
                .overlay(alignment: .bottom) {
                    Divider()
                }
            }
        }
        .ignoresSafeArea(edges: .bottom)
    }

    private var summaryText: String {
        switch model.status {
        case .idle, .loading:
            return "Loading frequent words..."
        case .loaded:
            return "\(model.items.count) frequent words found"
        case .empty:
            return "No frequent words are ready for this book yet."
        case .error:
            return model.errorMessage ?? "Could not load frequent words."
        default:
            return ""
        }
    }

    private var summaryColor: Color {
        model.status == .error ? .red : .secondary
    }
}

private struct ReaderWordRow: View {
    let item: ReaderWordItem

    @State
    private var activeSheet: ReaderWordExternalSheet?

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(alignment: .top, spacing: 12) {
                VStack(alignment: .leading, spacing: 4) {
                    Text(displayWord)
                        .font(.headline)
                        .foregroundColor(.primary)
                        .lineLimit(1)
                        .truncationMode(.tail)

                    if shouldShowBaseForm {
                        Text("Base form: \(lemma)")
                            .font(.caption)
                            .foregroundColor(.secondary)
                            .lineLimit(1)
                            .truncationMode(.tail)
                    }

                    let extraSurfaceWords = Array(normalizedSurfaceWords.dropFirst())
                    if !extraSurfaceWords.isEmpty {
                        Text("Forms: \(extraSurfaceWords.joined(separator: ", "))")
                            .font(.subheadline)
                            .foregroundColor(.secondary)
                            .lineLimit(2)
                            .truncationMode(.tail)
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)

                Text(frequencyLabel(item.totalCount))
                    .font(.subheadline.weight(.semibold))
                    .foregroundColor(.secondary)
                    .multilineTextAlignment(.trailing)
                    .lineLimit(2)
                    .fixedSize(horizontal: true, vertical: false)
                    .accessibilityLabel(frequencyAccessibilityLabel(item.totalCount))
            }

            HStack(spacing: 8) {
                ReaderWordActionButton(
                    title: "Dictionary",
                    systemImage: "book",
                    isEnabled: !actionText.isEmpty
                ) {
                    present(.dictionary(actionText))
                }

                ReaderWordActionButton(
                    title: "Translate",
                    systemImage: "translate",
                    isEnabled: !actionText.isEmpty
                ) {
                    present(.translate(actionText))
                }
            }
            .padding(.top, 1)
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(
            RoundedRectangle(cornerRadius: 8)
                .fill(Color(.secondarySystemBackground))
        )
        .sheet(item: $activeSheet) { sheet in
            switch sheet {
            case .dictionary(let term):
                ReferenceLibrarySheet(term: term)
            case .translate(let text):
                ActivityShareSheet(text: text)
            }
        }
    }

    private var actionText: String {
        let trimmedDisplayWord = item.displayWord.trimmingCharacters(in: .whitespacesAndNewlines)
        if !trimmedDisplayWord.isEmpty {
            return trimmedDisplayWord
        }
        return item.lemma.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    private var displayWord: String {
        actionText
    }

    private var lemma: String {
        item.lemma.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    private var normalizedSurfaceWords: [String] {
        item.surfaceWords
            .map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }
            .filter { !$0.isEmpty }
    }

    private var shouldShowBaseForm: Bool {
        !lemma.isEmpty && lemma.compare(displayWord, options: [.caseInsensitive]) != .orderedSame
    }

    private func present(_ sheet: ReaderWordExternalSheet) {
        guard !actionText.isEmpty else { return }
        activeSheet = sheet
    }
}

private struct ReaderWordActionButton: View {
    let title: String
    let systemImage: String
    let isEnabled: Bool
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 4) {
                Image(systemName: systemImage)
                    .font(.system(size: 15, weight: .regular))
                    .imageScale(.medium)
                Text(title)
                    .font(.footnote.weight(.medium))
            }
            .lineLimit(1)
            .padding(.horizontal, 4)
            .padding(.vertical, 3)
            .frame(minHeight: 30)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .foregroundColor(isEnabled ? .accentColor : .secondary)
        .disabled(!isEnabled)
        .accessibilityLabel(title)
    }
}

private enum ReaderWordExternalSheet: Identifiable {
    case dictionary(String)
    case translate(String)

    var id: String {
        switch self {
        case .dictionary(let term):
            return "dictionary-\(term)"
        case .translate(let text):
            return "translate-\(text)"
        }
    }
}

private struct ReferenceLibrarySheet: UIViewControllerRepresentable {
    let term: String

    func makeUIViewController(context: Context) -> UIReferenceLibraryViewController {
        UIReferenceLibraryViewController(term: term)
    }

    func updateUIViewController(
        _ uiViewController: UIReferenceLibraryViewController,
        context: Context
    ) {
    }
}

private struct ActivityShareSheet: UIViewControllerRepresentable {
    let text: String

    func makeUIViewController(context: Context) -> UIActivityViewController {
        UIActivityViewController(activityItems: [text], applicationActivities: nil)
    }

    func updateUIViewController(
        _ uiViewController: UIActivityViewController,
        context: Context
    ) {
    }
}

private func frequencyLabel(_ count: Int64) -> String {
    "\(count) \(timesWord(count))"
}

private func frequencyAccessibilityLabel(_ count: Int64) -> String {
    "\(count) \(timesWord(count)) in this book"
}

private func timesWord(_ count: Int64) -> String {
    count == 1 ? "time" : "times"
}

private struct ReaderWordsEmptyState: View {
    let message: String

    var body: some View {
        VStack {
            Spacer()
            Text(message)
                .foregroundColor(.secondary)
                .multilineTextAlignment(.center)
            Spacer()
        }
        .frame(maxWidth: .infinity)
    }
}

private func searchProgressLabel(_ item: ReaderSearchResultItem) -> String {
    let percent = min(max(Int(item.progression * 100), 0), 100)
    if item.position > 0 {
        return "Position \(item.position) • \(percent)%"
    } else {
        return "\(percent)%"
    }
}

extension Double {
    var clampedProgress: Double {
        min(max(self, 0), 1)
    }
}
