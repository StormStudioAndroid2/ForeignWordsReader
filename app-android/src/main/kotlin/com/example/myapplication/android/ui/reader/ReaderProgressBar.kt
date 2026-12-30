package com.example.myapplication.android.ui.reader

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.material.Icon
import androidx.compose.material.MaterialTheme
import androidx.compose.material.Slider
import androidx.compose.material.Surface
import androidx.compose.material.Text
import androidx.compose.material.TextButton
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.List
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Settings
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp

@Composable
fun BoxScope.ReaderChromeOverlay(
    visible: Boolean,
    progress: Float,
    currentPage: Int,
    totalPages: Int,
    onProgressSeeked: (Float) -> Unit,
    onSearchClicked: () -> Unit,
    onWordsClicked: () -> Unit,
) {
    AnimatedVisibility(
        visible = visible,
        modifier = Modifier.align(Alignment.TopCenter),
        enter = fadeIn() + slideInVertically { -it },
        exit = fadeOut() + slideOutVertically { -it },
    ) {
        ReaderTopStripe(
            onSearchClicked = onSearchClicked,
            onWordsClicked = onWordsClicked,
        )
    }

    AnimatedVisibility(
        visible = visible,
        modifier = Modifier.align(Alignment.BottomCenter),
        enter = fadeIn() + slideInVertically { it },
        exit = fadeOut() + slideOutVertically { it },
    ) {
        ReaderBottomStripe(
            progress = progress,
            currentPage = currentPage,
            totalPages = totalPages,
            onProgressSeeked = onProgressSeeked,
        )
    }
}

@Composable
private fun ReaderTopStripe(
    onSearchClicked: () -> Unit,
    onWordsClicked: () -> Unit,
) {
    Surface(
        color = MaterialTheme.colors.surface.copy(alpha = 0.94f),
        elevation = 8.dp,
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .height(72.dp)
                .padding(horizontal = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceEvenly,
        ) {
            TextButton(
                modifier = Modifier.weight(1f),
                contentPadding = PaddingValues(horizontal = 4.dp),
                onClick = onSearchClicked,
            ) {
                Icon(
                    imageVector = Icons.Filled.Search,
                    contentDescription = null,
                )
                Spacer(modifier = Modifier.width(4.dp))
                Text(
                    text = "Search",
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            TextButton(
                modifier = Modifier.weight(1f),
                contentPadding = PaddingValues(horizontal = 4.dp),
                onClick = onWordsClicked,
            ) {
                Text(
                    text = "Words",
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            TextButton(
                modifier = Modifier.weight(1f),
                contentPadding = PaddingValues(horizontal = 4.dp),
                enabled = false,
                onClick = {},
            ) {
                Icon(
                    imageVector = Icons.AutoMirrored.Filled.List,
                    contentDescription = null,
                )
                Spacer(modifier = Modifier.width(4.dp))
                Text(
                    text = "Contents",
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            TextButton(
                modifier = Modifier.weight(1f),
                contentPadding = PaddingValues(horizontal = 4.dp),
                enabled = false,
                onClick = {},
            ) {
                Icon(
                    imageVector = Icons.Filled.Settings,
                    contentDescription = null,
                )
                Spacer(modifier = Modifier.width(4.dp))
                Text(
                    text = "Settings",
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
        }
    }
}

@Composable
private fun ReaderBottomStripe(
    progress: Float,
    currentPage: Int,
    totalPages: Int,
    onProgressSeeked: (Float) -> Unit,
) {
    var sliderProgress by remember { mutableStateOf(progress.coerceIn(0f, 1f)) }
    var isDragging by remember { mutableStateOf(false) }
    val pageLabel = when {
        currentPage <= 0 -> "…"
        totalPages <= 0 -> "$currentPage/…"
        else -> "$currentPage/$totalPages"
    }

    LaunchedEffect(progress) {
        if (!isDragging) {
            sliderProgress = progress.coerceIn(0f, 1f)
        }
    }

    Surface(
        color = MaterialTheme.colors.surface.copy(alpha = 0.94f),
        elevation = 8.dp,
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .height(88.dp)
                .padding(horizontal = 16.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.Center,
        ) {
            Text(
                text = pageLabel,
                style = MaterialTheme.typography.body2,
            )
            Slider(
                value = sliderProgress,
                onValueChange = { value ->
                    isDragging = true
                    sliderProgress = value.coerceIn(0f, 1f)
                },
                onValueChangeFinished = {
                    isDragging = false
                    onProgressSeeked(sliderProgress.coerceIn(0f, 1f))
                },
            )
        }
    }
}
