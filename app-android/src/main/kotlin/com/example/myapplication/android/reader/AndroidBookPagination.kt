package com.example.myapplication.android.reader

import android.util.Size
import android.view.View
import androidx.fragment.app.commit
import androidx.fragment.app.commitNow
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import com.example.myapplication.shared.reader.BookPageMap
import kotlinx.coroutines.Job
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.callbackFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.coroutines.yield
import org.readium.r2.navigator.epub.EpubNavigatorFactory
import org.readium.r2.navigator.epub.EpubNavigatorFragment
import org.readium.r2.navigator.epub.EpubPreferences
import org.readium.r2.navigator.epub.EpubSettings
import org.readium.r2.navigator.preferences.ReadingProgression
import org.readium.r2.shared.ExperimentalReadiumApi
import org.readium.r2.shared.publication.Locator
import org.readium.r2.shared.publication.Publication
import org.readium.r2.shared.publication.epub.EpubLayout
import org.readium.r2.shared.publication.presentation.presentation

internal const val MeasurementNavigatorTag = "readium_epub_measurement"

/** One measurement pass per layout. Only the foreground navigator sets the reading location. */
@OptIn(ExperimentalReadiumApi::class)
internal class AndroidBookPagination(
    private val publication: Publication,
    private val factory: EpubNavigatorFactory,
    private val onChanged: (current: Int, total: Int) -> Unit,
) : EpubNavigatorFragment.PaginationListener {
    private val links = publication.readingOrder
    private val indices = links.indices.groupBy { links[it].url() }
    private var pages = BookPageMap(links.size)
    private var layout: Layout? = null
    private var visible: Page? = null
    private var job: Job? = null

    private data class Layout(val size: Size, val settings: EpubSettings)
    private data class Page(val resource: Int, val index: Int, val count: Int)

    override fun onPageChanged(pageIndex: Int, totalPages: Int, locator: Locator) {
        val resource = indices[locator.href]?.firstOrNull() ?: return
        if (totalPages <= 0) return
        visible = Page(resource, pageIndex, totalPages)
        // The first event can arrive before the host attaches to an already loaded fragment.
        if (layout != null) {
            record(resource, totalPages)
            publish()
        }
    }

    fun attach(reader: EpubNavigatorFragment, containerId: Int) {
        val owner = reader.viewLifecycleOwner
        job = owner.lifecycleScope.launch {
            if (publication.metadata.presentation.layout == EpubLayout.FIXED) {
                // The app uses Readium's default single-page fixed layout. There is
                // one screen per resource and no reflowable pagination callback.
                reader.currentLocator.collect { locator ->
                    val index = indices[locator.href]?.singleOrNull()
                    onChanged(index?.plus(1) ?: 0, links.size)
                }
                return@launch
            }
            owner.repeatOnLifecycle(Lifecycle.State.RESUMED) {
                combine(reader.publicationView.sizes(), reader.settings, ::Layout)
                    .distinctUntilChanged()
                    .collectLatest { next ->
                        if (next != layout) {
                            if (layout != null) visible = null
                            layout = next
                            pages = BookPageMap(links.size)
                            visible?.let { record(it.resource, it.count) }
                            publish()
                        }
                        if (!next.settings.scroll && pages.totalPages == 0) {
                            // Do not start a fragment transaction inside a lifecycle callback.
                            yield()
                            measure(reader, containerId, next.settings)
                            // Retry missing resources once with a fresh WebView.
                            if (pages.totalPages == 0) measure(reader, containerId, next.settings)
                        }
                        if (!next.settings.scroll && visible == null) refreshVisiblePage(reader)
                    }
            }
        }
    }

    fun detach() {
        job?.cancel()
        job = null
        visible = null
    }

    private fun record(resource: Int, count: Int) {
        // Navigating to a repeated href always selects its first occurrence.
        indices[links[resource].url()]?.forEach { pages.record(it, count) }
    }

    private suspend fun refreshVisiblePage(reader: EpubNavigatorFragment) {
        // A resize with unchanged scrollX need not emit a new pagination callback.
        // Mirror Readium's updateCurrentItem() in the visible document's CSS pixels.
        val href = reader.currentLocator.value.href
        val resource = indices[href]?.singleOrNull() ?: return
        val count = pages.pageCount(resource)
        if (count == 0) return
        val index = reader.evaluateJavascript(
            """(() => {
                const root = document.scrollingElement;
                const offset = getComputedStyle(root).direction === "rtl"
                    ? root.scrollWidth - innerWidth + scrollX : scrollX;
                return Math.round(offset / innerWidth);
            })()""",
        )?.toIntOrNull() ?: return
        if (visible != null || reader.currentLocator.value.href != href || index !in 0 until count) return
        visible = Page(resource, index, count)
        publish()
    }

    private fun publish() {
        val page = visible
        val settings = layout?.settings
        // For repeated hrefs Readium 3.1.2 gives the same locator for every
        // occurrence. Count all occurrences but never guess the visible one.
        if (page == null || settings == null || settings.scroll ||
            indices[links[page.resource].url()]?.size != 1
        ) {
            onChanged(0, pages.totalPages)
            return
        }
        // Android WebView reports physical indices from the left even in RTL books.
        val index = page.index.coerceIn(0, page.count - 1)
        val local = if (settings.readingProgression == ReadingProgression.RTL) page.count - index else index + 1
        onChanged(pages.currentPage(page.resource, local), pages.totalPages)
    }

    private suspend fun measure(reader: EpubNavigatorFragment, containerId: Int, settings: EpubSettings) {
        val first = links.indices.firstOrNull { pages.pageCount(it) == 0 } ?: return
        val manager = reader.parentFragmentManager
        if (manager.isStateSaved) return
        val measured = MutableStateFlow<Page?>(null)
        val listener = object : EpubNavigatorFragment.PaginationListener {
            override fun onPageChanged(pageIndex: Int, totalPages: Int, locator: Locator) {
                val resource = indices[locator.href]?.firstOrNull() ?: return
                if (totalPages > 0) measured.value = Page(resource, pageIndex, totalPages)
            }
        }
        // Instantiate directly so the host's FragmentFactory continues to restore the reader.
        // An explicit reading order also skips Readium's blocking position-list
        // lookup on creation. Screen counts still come from the rendered WebView.
        val probe = factory.createFragmentFactory(
            initialLocator = null,
            readingOrder = links.subList(first, links.size),
            initialPreferences = settings.asPreferences(),
            paginationListener = listener,
            configuration = EpubNavigatorFragment.Configuration(shouldApplyInsetsPadding = false),
        ).instantiate(reader.requireContext().classLoader, EpubNavigatorFragment::class.java.name)
            as EpubNavigatorFragment
        manager.commitNow {
            manager.findFragmentByTag(MeasurementNavigatorTag)?.let { remove(it) }
            add(containerId, probe, MeasurementNavigatorTag)
        }
        try {
            for (resource in first..links.lastIndex) {
                if (resource != first) {
                    if (pages.pageCount(resource) > 0) continue
                    if (!probe.go(links[resource], animated = false)) continue
                }
                // Readium can deliver another event for the previous resource during a jump.
                // Leave a gap unknown if a malformed or inaccessible resource never loads.
                val result = withTimeoutOrNull(if (resource == first) 30_000L else 10_000L) {
                    measured.first { it != null && links[it.resource].url() == links[resource].url() }
                } ?: continue
                if (pages.pageCount(resource) == 0) {
                    record(resource, result.count)
                    publish()
                }
            }
        } finally {
            if (!manager.isStateSaved && !manager.isDestroyed && probe.isAdded) {
                if (reader.viewLifecycleOwnerLiveData.value?.lifecycle?.currentState == Lifecycle.State.RESUMED) {
                    manager.commitNow { remove(probe) }
                } else {
                    // A pause may be dispatched from an existing fragment transaction.
                    manager.commit { remove(probe) }
                }
            }
        }
    }
}

private fun View.sizes() = callbackFlow {
    fun report() {
        if (width > 0 && height > 0) trySend(Size(width, height))
    }
    val listener = View.OnLayoutChangeListener { _, _, _, _, _, _, _, _, _ -> report() }
    addOnLayoutChangeListener(listener)
    report()
    awaitClose { removeOnLayoutChangeListener(listener) }
}

@OptIn(ExperimentalReadiumApi::class)
private fun EpubSettings.asPreferences() = EpubPreferences(
    scroll = false,
    columnCount = columnCount,
    fontFamily = fontFamily,
    fontSize = fontSize,
    fontWeight = fontWeight,
    hyphens = hyphens,
    language = language,
    letterSpacing = letterSpacing,
    ligatures = ligatures,
    lineHeight = lineHeight,
    pageMargins = pageMargins,
    paragraphIndent = paragraphIndent,
    paragraphSpacing = paragraphSpacing,
    publisherStyles = publisherStyles,
    readingProgression = readingProgression,
    textAlign = textAlign,
    textNormalization = textNormalization,
    theme = theme,
    typeScale = typeScale,
    verticalText = verticalText,
    wordSpacing = wordSpacing,
)
