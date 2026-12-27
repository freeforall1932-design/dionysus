package org.example.saucenao

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Color
import java.io.ByteArrayInputStream
import java.io.IOException
import java.io.InputStream
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotSame
import org.junit.Assert.assertSame
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [27])
class ImagePipelineTest {
    @Test
    fun centerCropUsesCenteredSquareAndSquareInputIsUnchanged() {
        val source = Bitmap.createBitmap(6, 4, Bitmap.Config.ARGB_8888)
        for (y in 0 until source.height) {
            for (x in 0 until source.width) source.setPixel(x, y, Color.rgb(x * 30, y * 40, 10))
        }

        val crop = ImagePipeline.centerCropSquare(source)
        assertNotSame(source, crop)
        assertEquals(4, crop.width)
        assertEquals(4, crop.height)
        assertEquals(source.getPixel(1, 0), crop.getPixel(0, 0))
        assertEquals(source.getPixel(4, 3), crop.getPixel(3, 3))

        val square = Bitmap.createBitmap(4, 4, Bitmap.Config.ARGB_8888)
        assertSame(square, ImagePipeline.centerCropSquare(square))
        crop.recycle()
        source.recycle()
        square.recycle()
    }

    @Test
    fun bitmapFactorySampleSizeKeepsTheLongEdgeWithinTheWorkingLimit() {
        assertEquals(1, ImagePipeline.sampleSizeForDimensions(1799, 800))
        assertEquals(2, ImagePipeline.sampleSizeForDimensions(3600, 1200))
        assertEquals(4, ImagePipeline.sampleSizeForDimensions(5000, 1200))
        assertThrows(IllegalArgumentException::class.java) {
            ImagePipeline.sampleSizeForDimensions(0, 100)
        }
    }

    @Test
    fun sourceStreamHasAHardByteLimit() {
        val small = "valid source bytes".toByteArray()
        assertEquals(small.toList(), ImagePipeline.readBoundedSource(ByteArrayInputStream(small)).toList())

        assertThrows(ImageTooLargeException::class.java) {
            ImagePipeline.readBoundedSource(GeneratedInputStream(ImagePipeline.MAX_SOURCE_BYTES.toLong() + 1))
        }
    }

    @Test
    fun encodingARecycledBitmapFailsCleanlyInsteadOfCrashing() {
        // The activity can be torn down while the worker thread is still
        // encoding; reading a recycled bitmap would otherwise crash the app.
        val bitmap = Bitmap.createBitmap(8, 8, Bitmap.Config.ARGB_8888)
        bitmap.recycle()
        assertThrows(ImagePreparationException::class.java) {
            ImagePipeline.encodeJpeg(bitmap)
        }
    }

    @Test
    fun rejectsEmptyOrMalformedImageData() {
        assertThrows(UnsupportedImageException::class.java) {
            ImagePipeline.readBoundedSource(ByteArrayInputStream(byteArrayOf()))
        }
        assertThrows(UnsupportedImageException::class.java) {
            ImagePipeline.decodeSource(byteArrayOf(0, 1, 2, 3, 4))
        }
    }

    @Test
    fun jpegPreparationFlattensTransparentPixelsAndRejectsOversizedWorkingBitmap() {
        val transparent = Bitmap.createBitmap(8, 8, Bitmap.Config.ARGB_8888).apply {
            setHasAlpha(true)
            eraseColor(Color.TRANSPARENT)
        }
        transparent.setPixel(4, 4, Color.argb(0, 255, 0, 0))

        val jpeg = ImagePipeline.encodeJpeg(transparent)
        assertTrue(jpeg.isNotEmpty())
        val decoded = BitmapFactory.decodeByteArray(jpeg, 0, jpeg.size)
        val flattened = decoded.getPixel(4, 4)
        val red = Color.red(flattened)
        val green = Color.green(flattened)
        val blue = Color.blue(flattened)
        assertTrue(
            "Transparent pixels should flatten to near-white, got RGB $red, $green, $blue",
            red > 230 && green > 230 && blue > 230,
        )

        val tooWide = Bitmap.createBitmap(ImagePipeline.MAX_EDGE + 1, 1, Bitmap.Config.ARGB_8888)
        assertThrows(IOException::class.java) { ImagePipeline.encodeJpeg(tooWide) }
        decoded.recycle()
        transparent.recycle()
        tooWide.recycle()
    }

    private class GeneratedInputStream(private var remaining: Long) : InputStream() {
        override fun read(): Int {
            if (remaining <= 0) return -1
            remaining--
            return 0x7F
        }

        override fun read(buffer: ByteArray, offset: Int, length: Int): Int {
            if (remaining <= 0) return -1
            val count = minOf(length.toLong(), remaining).toInt()
            buffer.fill(0x7F.toByte(), offset, offset + count)
            remaining -= count
            return count
        }
    }
}
