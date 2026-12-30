package dev.alparslan.composeagsl

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class AgslSupportTest {
    @Test
    fun runtimeShaderRequiresApi33() {
        assertFalse(AgslSupport.isRuntimeShaderAvailable(32))
        assertTrue(AgslSupport.isRuntimeShaderAvailable(33))
        assertTrue(AgslSupport.isRuntimeShaderAvailable(36))
    }
}
