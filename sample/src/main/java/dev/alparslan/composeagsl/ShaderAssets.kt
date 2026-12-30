package dev.alparslan.composeagsl

import android.content.res.AssetManager

object ShaderAssets {
    fun read(assets: AssetManager, name: String): String {
        return assets.open("shaders/$name").bufferedReader().use { reader ->
            reader.readText()
        }
    }
}
