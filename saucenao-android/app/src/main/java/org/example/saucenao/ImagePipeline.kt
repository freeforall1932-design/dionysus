package org.example.saucenao

import android.content.ContentResolver
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.ImageDecoder
import android.graphics.Paint
import android.net.Uri
import android.os.Build
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.io.InputStream
import java.nio.ByteBuffer
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

/** Decodes a bounded in-memory working copy; the selected source is never copied to app storage. */
internal object ImagePipeline {
    const val MAX_EDGE = 1800
    const val MAX_SOURCE_BYTES = 20 * 1024 * 1024
    const val MAX_JPEG_BYTES = 12 * 1024 * 1024

    fun decodeForPreview(resolver: ContentResolver, uri: Uri): Bitmap {
        val bytes = resolver.openInputStream(uri)?.use(::readBoundedSource)
            ?: throw IOException("The selected image could not be opened.")
        return decodeSource(bytes)
    }

    internal fun readBoundedSource(input: InputStream): ByteArray {
        val output = ByteArrayOutputStream(min(MAX_SOURCE_BYTES, 64 * 1024))
        val buffer = ByteArray(16 * 1024)
        var total = 0
        while (true) {
            if (Thread.currentThread().isInterrupted) throw IOException("Image preparation was cancelled.")
            val count = input.read(buffer)
            if (count < 0) break
            if (total + count > MAX_SOURCE_BYTES) {
                throw ImageTooLargeException("The selected image is over 20 MiB. Choose a smaller image.")
            }
            output.write(buffer, 0, count)
            total += count
        }
        if (total == 0) throw UnsupportedImageException("The selected image is empty.")
        return output.toByteArray()
    }

    internal fun decodeSource(bytes: ByteArray): Bitmap {
        if (bytes.isEmpty()) throw UnsupportedImageException("The selected image is empty.")
        if (bytes.size > MAX_SOURCE_BYTES) {
            throw ImageTooLargeException("The selected image is over 20 MiB. Choose a smaller image.")
        }
        val bitmap = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            decodeWithImageDecoder(bytes)
        } else {
            decodeWithBitmapFactory(bytes)
        }
        if (bitmap.width <= 0 || bitmap.height <= 0) {
            bitmap.recycle()
            throw UnsupportedImageException("The selected image has invalid dimensions.")
        }
        return bitmap
    }

    private fun decodeWithImageDecoder(bytes: ByteArray): Bitmap {
        val source = ImageDecoder.createSource(ByteBuffer.wrap(bytes))
        return ImageDecoder.decodeBitmap(source) { decoder, info, _ ->
            decoder.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
            val width = info.size.width
            val height = info.size.height
            val longest = max(width, height)
            if (longest > MAX_EDGE) {
                val scale = MAX_EDGE.toDouble() / longest.toDouble()
                decoder.setTargetSize(
                    max(1, (width * scale).roundToInt()),
                    max(1, (height * scale).roundToInt()),
                )
            }
        }
    }

    @Suppress("DEPRECATION")
    private fun decodeWithBitmapFactory(bytes: ByteArray): Bitmap {
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeStream(ByteArrayInputStream(bytes), null, bounds)
        if (bounds.outWidth <= 0 || bounds.outHeight <= 0) {
            throw UnsupportedImageException("This file is not a supported image.")
        }

        val options = BitmapFactory.Options().apply {
            inSampleSize = sampleSizeForDimensions(bounds.outWidth, bounds.outHeight)
            inPreferredConfig = Bitmap.Config.ARGB_8888
        }
        return BitmapFactory.decodeStream(ByteArrayInputStream(bytes), null, options)
            ?: throw UnsupportedImageException("This file is not a supported image.")
    }

    internal fun sampleSizeForDimensions(width: Int, height: Int, maxEdge: Int = MAX_EDGE): Int {
        if (width <= 0 || height <= 0 || maxEdge <= 0) {
            throw IllegalArgumentException("Image dimensions must be positive.")
        }
        val longest = max(width, height)
        var sampleSize = 1
        while (longest.toLong() / sampleSize > maxEdge && sampleSize <= Int.MAX_VALUE / 2) {
            sampleSize *= 2
        }
        return sampleSize
    }

    fun centerCropSquare(source: Bitmap): Bitmap {
        val side = min(source.width, source.height)
        if (side == source.width && side == source.height) return source
        val left = (source.width - side) / 2
        val top = (source.height - side) / 2
        return Bitmap.createBitmap(source, left, top, side, side)
    }

    /** Produces a metadata-free, bounded JPEG copy for the explicit SauceNAO request. */
    fun encodeJpeg(bitmap: Bitmap): ByteArray {
        // The activity can be torn down while this runs on the worker thread.
        // Reading a recycled bitmap throws, so report it as a preparation
        // failure instead of crashing the process.
        if (bitmap.isRecycled) {
            throw ImagePreparationException("The selected image is no longer available.")
        }
        if (max(bitmap.width, bitmap.height) > MAX_EDGE) {
            throw IOException("The working image is larger than the app's 1800-pixel limit.")
        }
        val outputBitmap = if (bitmap.hasAlpha()) flattenOnWhite(bitmap) else bitmap
        try {
            val output = LimitedByteArrayOutputStream(MAX_JPEG_BYTES)
            if (!outputBitmap.compress(Bitmap.CompressFormat.JPEG, 88, output)) {
                throw IOException("The selected image could not be prepared for upload.")
            }
            val bytes = output.toByteArray()
            if (bytes.isEmpty()) throw IOException("The prepared image is empty.")
            return bytes
        } finally {
            if (outputBitmap !== bitmap) outputBitmap.recycle()
        }
    }

    private fun flattenOnWhite(source: Bitmap): Bitmap {
        val result = Bitmap.createBitmap(source.width, source.height, Bitmap.Config.ARGB_8888)
        val canvas = Canvas(result)
        canvas.drawColor(Color.WHITE)
        canvas.drawBitmap(source, 0f, 0f, Paint(Paint.FILTER_BITMAP_FLAG))
        return result
    }

    private class LimitedByteArrayOutputStream(private val maxBytes: Int) : ByteArrayOutputStream() {
        override fun write(value: Int) {
            ensureLimit(1)
            super.write(value)
        }

        override fun write(buffer: ByteArray, offset: Int, length: Int) {
            ensureLimit(length)
            super.write(buffer, offset, length)
        }

        private fun ensureLimit(incoming: Int) {
            if (incoming < 0 || count.toLong() + incoming > maxBytes) {
                throw ImageTooLargeException("Prepared JPEG is over 12 MiB. Choose a smaller image or use the square crop.")
            }
        }
    }
}

internal open class ImagePreparationException(message: String) : IOException(message)
internal class ImageTooLargeException(message: String) : ImagePreparationException(message)
internal class UnsupportedImageException(message: String) : ImagePreparationException(message)
