package com.example.myapplication.android

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.SystemClock
import android.view.InputDevice
import android.view.MotionEvent
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Modifier
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.uiautomator.By
import androidx.test.uiautomator.UiDevice
import androidx.test.uiautomator.Until
import com.arkivanov.decompose.DefaultComponentContext
import com.arkivanov.essenty.lifecycle.LifecycleRegistry
import com.arkivanov.essenty.lifecycle.destroy
import com.arkivanov.essenty.lifecycle.resume
import com.example.myapplication.android.reader.DefaultAndroidReaderComponent
import com.example.myapplication.android.ui.reader.AndroidReaderContent
import com.example.myapplication.android.ui.reader.ReaderChromeOverlay
import java.io.File
import java.util.concurrent.atomic.AtomicReference
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class ReaderProgressTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val context = instrumentation.targetContext
    private val device = UiDevice.getInstance(instrumentation)

    @Test
    fun percentageFollowsTheThumbBeforeSeekingOnRelease() {
        val activity = startActivity()
        val progress = mutableStateOf(0.243)
        val seek = AtomicReference<Float?>()
        try {
            instrumentation.runOnMainSync {
                activity.setContent {
                    Box(Modifier.fillMaxSize()) {
                        ReaderChromeOverlay(
                            visible = true,
                            progress = progress.value,
                            onProgressSeeked = { seek.set(it) },
                            onSearchClicked = {},
                            onWordsClicked = {},
                        )
                    }
                }
            }
            assertPercent("24,3%")
            val bounds = device.findObject(By.clazz("android.widget.SeekBar")).visibleBounds
            val downTime = SystemClock.uptimeMillis()
            fun touch(action: Int, x: Int) {
                val event = MotionEvent.obtain(
                    downTime, SystemClock.uptimeMillis(), action, x.toFloat(), bounds.exactCenterY(), 0,
                )
                try {
                    event.source = InputDevice.SOURCE_TOUCHSCREEN
                    instrumentation.sendPointerSync(event)
                } finally {
                    event.recycle()
                }
            }
            touch(MotionEvent.ACTION_DOWN, bounds.left + bounds.width() / 4)
            try {
                touch(MotionEvent.ACTION_MOVE, bounds.centerX())
                touch(MotionEvent.ACTION_MOVE, bounds.right - 1)
                assertPercent("100,0%")
                assertNull(seek.get())
            } finally {
                touch(MotionEvent.ACTION_UP, bounds.right - 1)
            }
            instrumentation.waitForIdleSync()
            assertEquals(1f, seek.get())
            assertPercent("100,0%")
            instrumentation.runOnMainSync { progress.value = 0.0 }
            assertPercent("0,0%")
        } finally {
            instrumentation.runOnMainSync { activity.finish() }
        }
    }

    @Test
    fun turnsAndSliderSeekUpdateWholeBookProgress() {
        val book = File.createTempFile("progress", ".epub", context.cacheDir)
        val uri = Uri.fromFile(book).toString()
        val preferences = context.getSharedPreferences("readium_reader", Context.MODE_PRIVATE)
        val originalBook = preferences.getString("last_epub_uri", null)
        val activity = startActivity()
        val lifecycle = LifecycleRegistry()
        try {
            writeBook(book)
            instrumentation.runOnMainSync {
                lifecycle.resume()
                val reader = DefaultAndroidReaderComponent(
                    DefaultComponentContext(lifecycle), activity.application, uri, activity::finish,
                )
                activity.setContent { AndroidReaderContent(reader, activity.supportFragmentManager) }
            }
            assertTrue("EPUB did not open", device.wait(Until.hasObject(By.textContains("Section a")), 15_000))
            val y = device.displayHeight / 2
            device.click(device.displayWidth / 2, y)
            assertPercent("0,0%")
            device.click(device.displayWidth * 9 / 10, y)
            assertPercent("33,3%")
            device.click(device.displayWidth * 9 / 10, y)
            assertPercent("66,7%")
            val slider = device.findObject(By.clazz("android.widget.SeekBar")).visibleBounds
            device.click(slider.left + 1, slider.centerY())
            assertPercent("0,0%")
            assertTrue(device.wait(Until.hasObject(By.textContains("Section a")), 5_000))
            device.click(device.displayWidth * 9 / 10, y)
            assertPercent("33,3%")
        } finally {
            instrumentation.runOnMainSync {
                activity.setContent {}
                lifecycle.destroy()
                activity.finish()
            }
            instrumentation.waitForIdleSync()
            preferences.edit().remove("locator:$uri").putString("last_epub_uri", originalBook).commit()
            book.delete()
        }
    }

    private fun startActivity(): MainActivity {
        val intent = Intent(context, MainActivity::class.java).apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            putExtra(MainActivity.EXTRA_UI_TEST_SHOW_LIBRARY, true)
        }
        return instrumentation.startActivitySync(intent) as MainActivity
    }

    private fun assertPercent(expected: String) {
        assertTrue("Expected $expected", device.wait(Until.hasObject(By.text(expected)), 5_000))
    }

    // Three equally sized resources put their starts at 0, 1/3 and 2/3 of the book.
    private fun writeBook(book: File) {
        ZipOutputStream(book.outputStream()).use { zip ->
            fun add(path: String, text: String) {
                zip.putNextEntry(ZipEntry(path))
                zip.write(text.toByteArray())
                zip.closeEntry()
            }
            add("mimetype", "application/epub+zip")
            add("META-INF/container.xml", """
                <container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" version="1.0">
                  <rootfiles><rootfile full-path="package.opf" media-type="application/oebps-package+xml"/></rootfiles>
                </container>
            """.trimIndent())
            add("package.opf", """
                <package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">
                  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
                    <dc:identifier id="id">${book.name}</dc:identifier><dc:title>Progress test</dc:title>
                    <dc:language>en</dc:language>
                  </metadata>
                  <manifest>
                    <item id="a" href="a.xhtml" media-type="application/xhtml+xml"/>
                    <item id="b" href="b.xhtml" media-type="application/xhtml+xml"/>
                    <item id="c" href="c.xhtml" media-type="application/xhtml+xml"/>
                  </manifest>
                  <spine><itemref idref="a"/><itemref idref="b"/><itemref idref="c"/></spine>
                </package>
            """.trimIndent())
            for (file in listOf("a", "b", "c")) {
                add("$file.xhtml", """
                    <html xmlns="http://www.w3.org/1999/xhtml">
                      <head><title>$file</title></head>
                      <body><p>Section $file</p></body>
                    </html>
                """.trimIndent())
            }
        }
    }
}
