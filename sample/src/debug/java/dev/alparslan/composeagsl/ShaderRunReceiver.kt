package dev.alparslan.composeagsl

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapShader
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.HardwareRenderer
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.PixelFormat
import android.graphics.RenderNode
import android.graphics.RuntimeShader
import android.graphics.Shader
import android.hardware.HardwareBuffer
import android.media.ImageReader
import android.os.Build
import android.util.Base64
import androidx.annotation.RequiresApi
import java.io.File
import org.json.JSONArray
import org.json.JSONObject

/**
 * Device half of `agsl_run.py`. Compiles AGSL with the real RuntimeShader compiler, renders it
 * offscreen on the GPU, and answers through the broadcast result.
 */
class ShaderRunReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val reply = try {
            val request = JSONObject(decode(checkNotNull(intent.getStringExtra("request")) { "missing request" }))
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                run(context, request)
            } else {
                failure("device", "RuntimeShader needs API 33, this device is API ${Build.VERSION.SDK_INT}")
            }
        } catch (error: Exception) {
            failure("runner", "${error.javaClass.simpleName}: ${error.message}")
        }
        resultData = Base64.encodeToString(reply.toString().toByteArray(), Base64.NO_WRAP)
    }

    @RequiresApi(Build.VERSION_CODES.TIRAMISU)
    private fun run(context: Context, request: JSONObject): JSONObject {
        val width = request.getInt("width")
        val height = request.getInt("height")
        val shader = try {
            RuntimeShader(request.getString("source"))
        } catch (error: IllegalArgumentException) {
            return failure("compile", error.message.orEmpty())
        }
        try {
            bind(shader, request.getJSONArray("uniforms"), width, height)
        } catch (error: IllegalArgumentException) {
            return failure("uniform", error.message.orEmpty())
        }

        val directory = File(context.filesDir, "agsl_run").apply {
            deleteRecursively()
            mkdirs()
        }
        val timeUniform = request.optString("timeUniform")
        val times = request.getJSONArray("times")
        val frames = JSONArray()
        for (index in 0 until times.length()) {
            if (timeUniform.isNotEmpty()) {
                shader.setFloatUniform(timeUniform, times.getDouble(index).toFloat())
            }
            val bitmap = render(shader, width, height)
            val file = File(directory, "$index.png")
            file.outputStream().use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
            frames.put(
                JSONObject()
                    .put("time", times.getDouble(index))
                    .put("file", "files/agsl_run/${file.name}")
                    .put("flat", flatColor(bitmap) ?: JSONObject.NULL),
            )
        }
        return JSONObject().put("ok", true).put("sdk", Build.VERSION.SDK_INT).put("frames", frames)
    }

    @RequiresApi(Build.VERSION_CODES.TIRAMISU)
    private fun bind(shader: RuntimeShader, uniforms: JSONArray, width: Int, height: Int) {
        for (index in 0 until uniforms.length()) {
            val uniform = uniforms.getJSONObject(index)
            val name = uniform.getString("name")
            when (uniform.getString("kind")) {
                "shader" -> shader.setInputShader(name, testCard(width, height))
                "color" -> shader.setColorUniform(name, Color.parseColor(uniform.getString("color")))
                "int" -> shader.setIntUniform(name, uniform.values { getInt(it) }.toIntArray())
                else -> shader.setFloatUniform(name, uniform.values { getDouble(it).toFloat() }.toFloatArray())
            }
        }
    }

    private fun <T> JSONObject.values(read: JSONArray.(Int) -> T): List<T> {
        val array = getJSONArray("values")
        return List(array.length()) { array.read(it) }
    }

    /** RuntimeShader only draws on a hardware canvas, so render through HardwareRenderer. */
    @RequiresApi(Build.VERSION_CODES.TIRAMISU)
    private fun render(shader: RuntimeShader, width: Int, height: Int): Bitmap {
        val usage = HardwareBuffer.USAGE_GPU_SAMPLED_IMAGE or HardwareBuffer.USAGE_GPU_COLOR_OUTPUT
        val reader = ImageReader.newInstance(width, height, PixelFormat.RGBA_8888, 1, usage)
        val node = RenderNode("agsl_run").apply { setPosition(0, 0, width, height) }
        val renderer = HardwareRenderer()
        try {
            node.beginRecording().drawPaint(Paint().apply { this.shader = shader })
            node.endRecording()
            renderer.setSurface(reader.surface)
            renderer.isOpaque = false
            renderer.setContentRoot(node)
            renderer.createRenderRequest().setWaitForPresent(true).syncAndDraw()
            val image = checkNotNull(reader.acquireNextImage()) { "the GPU returned no frame" }
            image.use {
                val buffer = checkNotNull(it.hardwareBuffer) { "the frame has no buffer" }
                buffer.use { hardware ->
                    val wrapped = checkNotNull(Bitmap.wrapHardwareBuffer(hardware, null))
                    return wrapped.copy(Bitmap.Config.ARGB_8888, false)
                }
            }
        } finally {
            renderer.destroy()
            node.discardDisplayList()
            reader.close()
        }
    }

    /** Hex color when every pixel is identical, which nearly always means a broken effect. */
    private fun flatColor(bitmap: Bitmap): String? {
        val pixels = IntArray(bitmap.width * bitmap.height)
        bitmap.getPixels(pixels, 0, bitmap.width, 0, 0, bitmap.width, bitmap.height)
        val first = pixels[0]
        return if (pixels.all { it == first }) String.format("#%08X", first) else null
    }

    /** Stand-in for `uniform shader` inputs: a gradient with a grid and text, so distortion shows. */
    private fun testCard(width: Int, height: Int): Shader {
        val bitmap = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
        val canvas = Canvas(bitmap)
        val paint = Paint(Paint.ANTI_ALIAS_FLAG)
        paint.shader = LinearGradient(
            0f, 0f, width.toFloat(), height.toFloat(),
            intArrayOf(0xFF2E7F9E.toInt(), 0xFFF3A397.toInt(), 0xFFF8EE94.toInt()), null, Shader.TileMode.CLAMP,
        )
        canvas.drawPaint(paint)
        paint.shader = null
        paint.color = 0x80FFFFFF.toInt()
        paint.strokeWidth = 2f
        val step = maxOf(minOf(width, height) / 8f, 8f)
        var at = step
        while (at < maxOf(width, height)) {
            canvas.drawLine(at, 0f, at, height.toFloat(), paint)
            canvas.drawLine(0f, at, width.toFloat(), at, paint)
            at += step
        }
        paint.color = Color.WHITE
        paint.textAlign = Paint.Align.CENTER
        paint.isFakeBoldText = true
        paint.textSize = minOf(width / 5f, height / 3f)
        canvas.drawText("content", width / 2f, height / 2f - (paint.ascent() + paint.descent()) / 2f, paint)
        return BitmapShader(bitmap, Shader.TileMode.CLAMP, Shader.TileMode.CLAMP)
    }

    private fun failure(stage: String, message: String): JSONObject =
        JSONObject().put("ok", false).put("stage", stage).put("message", message).put("sdk", Build.VERSION.SDK_INT)

    private fun decode(text: String): String = String(Base64.decode(text, Base64.NO_WRAP))
}
