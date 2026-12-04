package ru.sparkylauncher.mobile.runtime

import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class NativeGraphicsTest {
    @Test fun nativeLibraryLoadsAndShaderDraws() {
        val native = NativeBridge.inspect()
        assertTrue(native, native.contains("pointer bits 64"))
        assertTrue(native, native.contains("EGL OK") && native.contains("GLES OK"))
        val report = GraphicsProbe.inspect()
        assertTrue(report, report.contains("пройден (чтение пикселя)"))
        assertTrue(report.replace("\n", " | "), report.contains("JNI shader: OK"))
        // A second context verifies cleanup after the first probe.
        val second = GraphicsProbe.inspect()
        assertTrue(second.replace("\n", " | "), second.contains("JNI shader: OK"))
    }
}
