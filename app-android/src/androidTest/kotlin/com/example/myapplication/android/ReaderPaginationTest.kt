package com.example.myapplication.android

import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.activity.compose.setContent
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
import java.io.File
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class ReaderPaginationTest {
    private val sections = mapOf("a" to 12, "b" to 1, "c" to 18)

    @Test
    fun successiveTurnsKeepTheWholeBookTotalAcrossResourceBoundaries() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val context = instrumentation.targetContext
        val book = File.createTempFile("screens", ".epub", context.cacheDir)
        writeBook(book)
        val uri = Uri.fromFile(book).toString()
        val preferences = context.getSharedPreferences("readium_reader", Context.MODE_PRIVATE)
        val originalBook = preferences.getString("last_epub_uri", null)
        val intent = Intent(context, MainActivity::class.java).apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            putExtra(MainActivity.EXTRA_UI_TEST_SHOW_LIBRARY, true)
        }
        val activity = instrumentation.startActivitySync(intent) as MainActivity
        val lifecycle = LifecycleRegistry()
        try {
            instrumentation.runOnMainSync {
                lifecycle.resume()
                val reader = DefaultAndroidReaderComponent(
                    DefaultComponentContext(lifecycle), activity.application, uri, activity::finish,
                )
                activity.setContent { AndroidReaderContent(reader, activity.supportFragmentManager) }
            }
            val device = UiDevice.getInstance(instrumentation)
            val y = device.displayHeight / 2
            assertTrue("EPUB did not open", device.wait(Until.hasObject(By.text("Screen test")), 15_000))
            assertTrue("First resource did not render", device.wait(Until.hasObject(By.textContains("Screen a1")), 15_000))
            device.click(device.displayWidth / 2, y)
            val total = sections.values.sum()
            val counter = device.wait(Until.findObject(By.text("1/$total")), 30_000)
                ?: throw AssertionError("Expected 1/$total after layout")
            for ((previous, page) in ((1..total) + (total - 1 downTo 1)).zipWithNext()) {
                device.click(device.displayWidth * (if (page > previous) 9 else 1) / 10, y)
                // Refresh the text of the same Compose node on each turn.
                val expected = "$page/$total"
                if (!counter.wait(Until.textEquals(expected), 5_000)) {
                    throw AssertionError("From $previous/$total expected $expected, got ${counter.text}")
                }
            }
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

    // Multiple screens within a single Readium position, then a one-screen section.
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
                    <dc:identifier id="id">screen-test</dc:identifier><dc:title>Screen test</dc:title>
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
            for ((file, count) in sections) {
                val paragraphs = (1..count).joinToString("") { "<p>Screen $file$it</p>" }
                add("$file.xhtml", """
                    <html xmlns="http://www.w3.org/1999/xhtml">
                      <head><title>$file</title><style>p + p { break-before: column !important }</style></head>
                      <body>$paragraphs</body>
                    </html>
                """.trimIndent())
            }
        }
    }
}
