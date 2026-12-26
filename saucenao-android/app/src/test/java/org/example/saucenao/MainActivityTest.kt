package org.example.saucenao

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.view.View
import android.widget.Button
import android.widget.RadioButton
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [28])
class MainActivityTest {
    @Test
    fun restoredImagesRequireAContentDocumentUri() {
        assertTrue(MainActivity.isRestorableImageUri(Uri.parse("content://media/images/1")))
        assertFalse(MainActivity.isRestorableImageUri(Uri.parse("file:///tmp/private.jpg")))
        assertFalse(MainActivity.isRestorableImageUri(Uri.parse("content:///missing-authority")))
        assertFalse(MainActivity.isRestorableImageUri(Uri.parse("https://example.com/image.jpg")))
    }

    @Test
    fun aReadGrantIsOnlyHonouredForTheUriItWasTakenFor() {
        val granted = listOf(Uri.parse("content://media/images/1"))
        assertTrue(MainActivity.hasReadGrant(granted, Uri.parse("content://media/images/1")))
        assertFalse(MainActivity.hasReadGrant(granted, Uri.parse("content://media/images/2")))
        assertFalse(MainActivity.hasReadGrant(emptyList(), Uri.parse("content://media/images/1")))
    }

    @Test
    fun aRestoredImageWithoutAPersistedGrantIsNotLoaded() {
        val bundle = Bundle().apply {
            putString(MainActivity.STATE_SELECTED_URI, "content://media/images/1")
        }
        // Robolectric.buildActivity only takes an Intent; the saved state is
        // handed over through setup(Bundle), which is the restore path.
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup(bundle)
        val activity = controller.get()

        val statusViews = ArrayList<View>()
        activity.window.decorView.findViewsWithText(
            statusViews,
            "The saved image permission is no longer available. Choose the image again.",
            View.FIND_VIEWS_WITH_TEXT,
        )
        assertTrue(
            "a restored URI without a persisted grant must say so",
            statusViews.isNotEmpty(),
        )

        val placeholders = ArrayList<View>()
        activity.window.decorView.findViewsWithText(
            placeholders,
            "No image selected",
            View.FIND_VIEWS_WITH_TEXT,
        )
        assertTrue("no image may be loaded from an ungranted URI", placeholders.isNotEmpty())
        controller.pause().stop().destroy()
    }

    @Test
    fun theSelectedProviderSurvivesARecreate() {
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        val activity = controller.get()
        val traceOption = activity.findViewById<RadioButton>(SearchProvider.TRACE_MOE.radioId)
        traceOption.performClick()
        assertTrue(traceOption.isChecked)

        val bundle = Bundle()
        controller.pause().stop().saveInstanceState(bundle).destroy()

        val restored = Robolectric.buildActivity(MainActivity::class.java).setup(bundle)
        val restoredActivity = restored.get()
        val restoredOption =
            restoredActivity.findViewById<RadioButton>(SearchProvider.TRACE_MOE.radioId)
        assertTrue("the chosen provider must survive a configuration change", restoredOption.isChecked)
        assertFalse(
            restoredActivity.findViewById<RadioButton>(SearchProvider.SAUCENAO.radioId).isChecked,
        )
        restored.pause().stop().destroy()
    }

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
        val googleViews = ArrayList<View>()
        activity.window.decorView.findViewsWithText(googleViews, "Search Google Lens", View.FIND_VIEWS_WITH_TEXT)
        assertFalse(googleViews.filterIsInstance<Button>().single().isEnabled)
        assertTrue(statusViews.isNotEmpty())
        controller.pause().stop().destroy()
    }

    @Test
    fun sharingRequiresAnImageAndVpnButtonOpensSystemSettings() {
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        val activity = controller.get()
        val shareViews = ArrayList<View>()
        activity.window.decorView.findViewsWithText(shareViews, "Share original image for Google Lens", View.FIND_VIEWS_WITH_TEXT)
        assertFalse(shareViews.filterIsInstance<Button>().single().isEnabled)
        val vpnViews = ArrayList<View>()
        activity.window.decorView.findViewsWithText(vpnViews, "Open VPN settings", View.FIND_VIEWS_WITH_TEXT)
        vpnViews.filterIsInstance<Button>().single().performClick()
        val started: Intent = Shadows.shadowOf(activity).nextStartedActivity
        assertEquals(Settings.ACTION_VPN_SETTINGS, started.action)
        controller.pause().stop().destroy()
    }

    @Test
    fun safeSearchSettingsOpensInAppGooglePage() {
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        val activity = controller.get()
        val views = ArrayList<View>()
        activity.window.decorView.findViewsWithText(views, "Google SafeSearch settings", View.FIND_VIEWS_WITH_TEXT)
        views.filterIsInstance<Button>().single().performClick()
        val intent = Shadows.shadowOf(activity).nextStartedActivity
        assertEquals(GoogleLensActivity::class.java.name, intent.component?.className)
        assertEquals(GoogleLensActivity.SAFE_SEARCH_URL, intent.getStringExtra(GoogleLensActivity.EXTRA_URL))
        controller.pause().stop().destroy()
    }

    @Test
    fun selectingOneAlternativeDoesNotStartSearch() {
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        val activity = controller.get()
        // The radio button's label is "<service> — <description>", so it is
        // looked up by id rather than by its exact text.
        val traceOption = activity.findViewById<RadioButton>(SearchProvider.TRACE_MOE.radioId)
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
