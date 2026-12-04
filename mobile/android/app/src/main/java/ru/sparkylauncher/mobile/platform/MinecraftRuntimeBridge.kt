package ru.sparkylauncher.mobile.platform

/** Explicit capability boundary: Android UI does not claim to launch Java
 * Edition until a compatible runtime, renderer and legal distribution path
 * are implemented and tested. */
interface MinecraftRuntimeBridge {
    fun isSupported(): Boolean
    suspend fun launch(profileId: String): RuntimeLaunchResult
}

sealed interface RuntimeLaunchResult {
    data object NotImplemented : RuntimeLaunchResult
    data class Failed(val reason: String) : RuntimeLaunchResult
}
