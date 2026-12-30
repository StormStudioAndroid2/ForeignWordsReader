package com.example.myapplication.android.ui.reader

import android.view.View
import android.view.ViewGroup
import android.widget.FrameLayout
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.viewinterop.AndroidView
import androidx.fragment.app.FragmentContainerView
import androidx.fragment.app.FragmentManager
import androidx.fragment.app.commit
import androidx.fragment.app.commitNow
import com.example.myapplication.android.reader.AndroidReaderModel
import com.example.myapplication.android.reader.MeasurementNavigatorTag
import kotlinx.coroutines.delay
import org.readium.r2.navigator.epub.EpubNavigatorFragment
import org.readium.r2.navigator.input.InputListener
import org.readium.r2.navigator.input.TapEvent
import org.readium.r2.navigator.util.DirectionalNavigationAdapter
import org.readium.r2.shared.ExperimentalReadiumApi
import org.readium.r2.shared.publication.Locator
import org.readium.r2.shared.publication.services.locateProgression

private const val NavigatorTag = "readium_epub_navigator"

@OptIn(ExperimentalReadiumApi::class)
@Composable
fun ReadiumNavigatorHost(
    state: AndroidReaderModel.Ready,
    fragmentManager: FragmentManager,
    onLocatorChanged: (String, Double) -> Unit,
    onCenterTap: () -> Unit,
    seekRequest: Pair<Int, Float>?,
    onSeekRequestHandled: () -> Unit,
    onNavigatorAttached: (EpubNavigatorFragment, Int) -> Unit,
    onNavigatorDetached: (EpubNavigatorFragment) -> Unit,
) {
    val context = LocalContext.current
    val measurementContainerId = remember { View.generateViewId() }
    val navigatorContainerId = remember { View.generateViewId() }
    val currentOnLocatorChanged by rememberUpdatedState(onLocatorChanged)
    val currentOnCenterTap by rememberUpdatedState(onCenterTap)
    val currentOnSeekRequestHandled by rememberUpdatedState(onSeekRequestHandled)
    val currentOnNavigatorAttached by rememberUpdatedState(onNavigatorAttached)
    val currentOnNavigatorDetached by rememberUpdatedState(onNavigatorDetached)

    DisposableEffect(state.readerKey) {
        onDispose {
            if (!fragmentManager.isStateSaved) {
                fragmentManager.removeCurrentNavigator()
            }
        }
    }

    LaunchedEffect(state.readerKey) {
        val navigator = fragmentManager.awaitCurrentNavigator()
        currentOnNavigatorAttached(navigator, measurementContainerId)
        val directionalNavigation = DirectionalNavigationAdapter(
            navigator = navigator,
            animatedTransition = true,
        )
        val overlayTapListener = object : InputListener {
            override fun onTap(event: TapEvent): Boolean {
                val width = navigator.publicationView.width.toFloat()
                if (width <= 0f) {
                    return false
                }

                val centerStart = width * 0.25f
                val centerEnd = width * 0.75f
                return if (event.point.x in centerStart..centerEnd) {
                    currentOnCenterTap()
                    true
                } else {
                    false
                }
            }
        }

        navigator.addInputListener(directionalNavigation)
        navigator.addInputListener(overlayTapListener)
        try {
            navigator.currentLocator.collect { locator ->
                currentOnLocatorChanged(
                    locator.toJSON().toString(),
                    locator.readingProgress,
                )
            }
        } finally {
            navigator.removeInputListener(overlayTapListener)
            navigator.removeInputListener(directionalNavigation)
            currentOnNavigatorDetached(navigator)
        }
    }

    LaunchedEffect(state.readerKey, seekRequest) {
        val progress = seekRequest?.second ?: return@LaunchedEffect
        try {
            val navigator = fragmentManager.awaitCurrentNavigator()
            val locator = state.publication.locateProgression(progress.toDouble().coerceIn(0.0, 1.0))
                ?: return@LaunchedEffect
            navigator.go(locator, animated = true)
        } finally {
            currentOnSeekRequestHandled()
        }
    }

    AndroidView(
        modifier = Modifier.fillMaxSize(),
        factory = {
            FrameLayout(context).apply {
                layoutParams = ViewGroup.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.MATCH_PARENT,
                )
                // Readium applies its page padding only when resumed. Keep the
                // measuring view attached at the exact same size as the reader.
                addView(FragmentContainerView(context).apply {
                    id = measurementContainerId
                    alpha = 0f
                    importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS
                    descendantFocusability = ViewGroup.FOCUS_BLOCK_DESCENDANTS
                })
                addView(FragmentContainerView(context).apply { id = navigatorContainerId })
            }
        },
        update = { container ->
            if (
                !fragmentManager.isStateSaved &&
                (container.tag != state.readerKey || fragmentManager.currentNavigator() == null)
            ) {
                container.tag = state.readerKey
                fragmentManager.fragmentFactory = state.fragmentFactory
                fragmentManager.commit {
                    setReorderingAllowed(true)
                    replace(navigatorContainerId, EpubNavigatorFragment::class.java, null, NavigatorTag)
                }
            }
        },
    )
}

private fun FragmentManager.currentNavigator(): EpubNavigatorFragment? =
    findFragmentByTag(NavigatorTag) as? EpubNavigatorFragment

private suspend fun FragmentManager.awaitCurrentNavigator(): EpubNavigatorFragment {
    while (true) {
        currentNavigator()?.let { return it }
        delay(100)
    }
}

fun FragmentManager.removeCurrentNavigator() {
    if (isStateSaved) {
        return
    }
    val reader = findFragmentByTag(NavigatorTag)
    val measurement = findFragmentByTag(MeasurementNavigatorTag)
    if (reader == null && measurement == null) return
    commitNow {
        measurement?.let { remove(it) }
        reader?.let { remove(it) }
    }
}

private val Locator.readingProgress: Double
    get() = (locations.totalProgression ?: locations.progression ?: 0.0).coerceIn(0.0, 1.0)
