package org.example.saucenao

import android.view.View
import android.widget.Button
import android.widget.RadioButton
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [27])
class MainActivityTest {
    @Test
    fun launchHasNoSelectedImageAndRequiresAnExplicitSearchAction() {
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        val activity = controller.get()
        val matches = ArrayList<View>()
        activity.window.decorView.findViewsWithText(matches, "Search SauceNAO", View.FIND_VIEWS_WITH_TEXT)
        val searchButton = matches.filterIsInstance<Button>().single { it.text.toString() == "Search SauceNAO" }

        val statusViews = ArrayList<View>()
        activity.window.decorView.findViewsWithText(
            statusViews,
            "Choose an image to begin. Nothing is uploaded until you tap Search SauceNAO.",
            View.FIND_VIEWS_WITH_TEXT,
        )

        assertFalse(searchButton.isEnabled)
        assertTrue(statusViews.isNotEmpty())
        controller.pause().stop().destroy()
    }

    @Test
    fun selectingOneAlternativeDoesNotStartSearch() {
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        val activity = controller.get()
        val traceOptions = ArrayList<View>()
        activity.window.decorView.findViewsWithText(traceOptions, "trace.moe", View.FIND_VIEWS_WITH_TEXT)
        val traceOption = traceOptions.filterIsInstance<RadioButton>().single()
        traceOption.performClick()

        val searchButtons = ArrayList<View>()
        activity.window.decorView.findViewsWithText(searchButtons, "Search trace.moe", View.FIND_VIEWS_WITH_TEXT)
        val searchButton = searchButtons.filterIsInstance<Button>().single()
        val statusViews = ArrayList<View>()
        activity.window.decorView.findViewsWithText(
            statusViews,
            "trace.moe selected. Choose an image; nothing is sent until you tap Search.",
            View.FIND_VIEWS_WITH_TEXT,
        )

        assertFalse(searchButton.isEnabled)
        assertTrue(statusViews.isNotEmpty())
        controller.pause().stop().destroy()
    }
}
