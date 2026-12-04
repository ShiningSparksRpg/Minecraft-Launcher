package ru.sparkylauncher.mobile.runtime

data class LookDelta(val yaw: Float, val pitch: Float)

/** Normalized touch-to-look adapter, independent of the future LWJGL backend. */
object LookInput {
    fun map(dx: Float, dy: Float, width: Float, height: Float, sensitivity: Float = 1f): LookDelta {
        if (!listOf(dx, dy, width, height, sensitivity).all { it.isFinite() } ||
            width <= 0f || height <= 0f || sensitivity <= 0f) return LookDelta(0f, 0f)
        val factor = sensitivity.coerceIn(0.1f, 4f)
        return LookDelta((dx / width * 180f * factor).coerceIn(-180f, 180f),
            (dy / height * 180f * factor).coerceIn(-180f, 180f))
    }
}
