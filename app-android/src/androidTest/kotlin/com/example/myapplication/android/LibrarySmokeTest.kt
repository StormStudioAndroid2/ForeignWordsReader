package com.example.myapplication.android

import android.content.Intent
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.uiautomator.By
import androidx.test.uiautomator.UiDevice
import androidx.test.uiautomator.Until
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class LibrarySmokeTest {
    @Test
    fun libraryShowsTitleAndImportAction() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val context = instrumentation.targetContext
        val intent = Intent(context, MainActivity::class.java).apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            putExtra(MainActivity.EXTRA_UI_TEST_SHOW_LIBRARY, true)
        }
        val activity = instrumentation.startActivitySync(intent)
        try {
            val device = UiDevice.getInstance(instrumentation)
            assertTrue(
                "Library title was not shown",
                device.wait(Until.hasObject(By.text("Foreign Words Reader")), 15_000),
            )
            val importButton = device.wait(
                Until.findObject(By.text("Open new book")),
                15_000,
            )
            assertTrue("Import action was not shown", importButton != null)
            assertTrue("Import action is disabled", importButton.isEnabled)
        } finally {
            activity.finish()
        }
    }
}
