package dev.alparslan.composeagsl

import android.os.Build

object AgslSupport {
    const val MIN_SDK: Int = Build.VERSION_CODES.TIRAMISU

    fun isRuntimeShaderAvailable(sdkInt: Int = Build.VERSION.SDK_INT): Boolean {
        return sdkInt >= MIN_SDK
    }
}
