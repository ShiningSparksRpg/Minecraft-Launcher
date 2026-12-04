package ru.sparkylauncher.mobile.runtime

import android.opengl.EGL14
import android.opengl.EGLConfig
import android.opengl.EGLExt
import android.opengl.GLES30
import android.os.Build
import java.nio.ByteBuffer
import kotlin.math.abs

/** Create an actual temporary GLES 3 context. This is a hardware probe,
 * not a desktop OpenGL translation layer or a Minecraft renderer. */
object GraphicsProbe {
    fun inspect(): String {
        val abi = Build.SUPPORTED_ABIS.joinToString(", ")
        val display = EGL14.eglGetDisplay(EGL14.EGL_DEFAULT_DISPLAY)
        if (display == EGL14.EGL_NO_DISPLAY) return "ABI: $abi; EGL недоступен."
        var context = EGL14.EGL_NO_CONTEXT
        var surface = EGL14.EGL_NO_SURFACE
        var initialized = false
        try {
            val major = IntArray(1)
            val minor = IntArray(1)
            initialized = EGL14.eglInitialize(display, major, 0, minor, 0)
            if (!initialized) return "ABI: $abi; EGL не инициализируется."
            val config = arrayOfNulls<EGLConfig>(1)
            val count = IntArray(1)
            val attributes = intArrayOf(
                EGL14.EGL_SURFACE_TYPE, EGL14.EGL_PBUFFER_BIT,
                EGL14.EGL_RENDERABLE_TYPE, EGLExt.EGL_OPENGL_ES3_BIT_KHR,
                EGL14.EGL_RED_SIZE, 8, EGL14.EGL_GREEN_SIZE, 8, EGL14.EGL_BLUE_SIZE, 8,
                EGL14.EGL_ALPHA_SIZE, 8,
                EGL14.EGL_NONE
            )
            if (!EGL14.eglChooseConfig(display, attributes, 0, config, 0, 1, count, 0) || count[0] == 0)
                return "ABI: $abi; GLES 3 недоступен."
            val selected = config[0] ?: return "ABI: $abi; EGL-конфигурация отсутствует."
            context = EGL14.eglCreateContext(display, selected, EGL14.EGL_NO_CONTEXT,
                intArrayOf(EGL14.EGL_CONTEXT_CLIENT_VERSION, 3, EGL14.EGL_NONE), 0)
            if (context == EGL14.EGL_NO_CONTEXT) return "ABI: $abi; не создан контекст GLES 3."
            surface = EGL14.eglCreatePbufferSurface(display, selected,
                intArrayOf(EGL14.EGL_WIDTH, 16, EGL14.EGL_HEIGHT, 16, EGL14.EGL_NONE), 0)
            if (surface == EGL14.EGL_NO_SURFACE ||
                !EGL14.eglMakeCurrent(display, surface, surface, context))
                return "ABI: $abi; не создана тестовая поверхность."
            val renderer = GLES30.glGetString(GLES30.GL_RENDERER) ?: "неизвестен"
            val version = GLES30.glGetString(GLES30.GL_VERSION) ?: "неизвестна"
            GLES30.glClearColor(0.41f, 0.75f, 0.92f, 1f)
            GLES30.glClear(GLES30.GL_COLOR_BUFFER_BIT)
            val pixels = ByteBuffer.allocateDirect(4)
            GLES30.glReadPixels(0, 0, 1, 1, GLES30.GL_RGBA, GLES30.GL_UNSIGNED_BYTE, pixels)
            val error = GLES30.glGetError()
            val expected = intArrayOf(105, 191, 235, 255)
            val colorOk = (0..3).all { abs((pixels.get(it).toInt() and 255) - expected[it]) <= 4 }
            val clearOk = error == GLES30.GL_NO_ERROR && colorOk
            val elapsed = if (clearOk) NativeBridge.renderCurrentDiagnosticContext() else -5L
            val clearStatus = if (clearOk) "пройден (чтение пикселя)" else "ошибка графической проверки"
            val shaderStatus = if (elapsed >= 0) "JNI shader: OK (16 тестовых отрисовок, " + elapsed +
                " мкс; не FPS Minecraft)" else "JNI shader: ERROR " + elapsed
            return "ABI: $abi\nGPU: $renderer\n$version\nТест GLES: $clearStatus\n$shaderStatus"
        } finally {
            if (initialized) {
                EGL14.eglMakeCurrent(display, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_CONTEXT)
                if (surface != EGL14.EGL_NO_SURFACE) EGL14.eglDestroySurface(display, surface)
                if (context != EGL14.EGL_NO_CONTEXT) EGL14.eglDestroyContext(display, context)
                EGL14.eglTerminate(display)
                EGL14.eglReleaseThread()
            }
        }
    }
}
