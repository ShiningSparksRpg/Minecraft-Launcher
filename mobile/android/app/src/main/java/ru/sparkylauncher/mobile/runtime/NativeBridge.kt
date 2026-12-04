package ru.sparkylauncher.mobile.runtime

/** First compiled Android native bridge. This tests our own JNI library,
 * not OpenJDK or a desktop OpenGL translation layer. */
object NativeBridge {
    private val loaded: Boolean by lazy {
        try {
            System.loadLibrary("sparky_native")
            true
        } catch (_: LinkageError) {
            false
        } catch (_: SecurityException) {
            false
        }
    }

    private external fun probeNative(): String
    private external fun renderNative(): Long

    internal fun renderCurrentDiagnosticContext(): Long =
        if (!loaded) -6L else try { renderNative() } catch (_: LinkageError) { -6L }

    fun inspect(): String {
        if (!loaded) return "JNI: нативная библиотека недоступна."
        return try {
            probeNative()
        } catch (_: LinkageError) {
            "JNI: не удалось вызвать нативный интерфейс."
        }
    }
}
