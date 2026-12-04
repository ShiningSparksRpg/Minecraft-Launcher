package ru.sparkylauncher.mobile.runtime

import java.io.File

data class InstallProgress(val completed: Int, val total: Int, val verifiedBytes: Long)

/** Bounded, resumable preparation of already-authorized artifacts. The caller
 * must have confirmed game ownership; this is deliberately not wired to UI.
 * Completed files are retained and verified again on a subsequent invocation. */
class ArtifactInstallPlan(private val downloader: VerifiedGameFiles) {
    fun install(
        root: File,
        artifacts: List<GameArtifact>,
        isCancelled: () -> Boolean = { false },
        onProgress: (InstallProgress) -> Unit = {}
    ): InstallProgress {
        require(artifacts.size <= 200000)
        val unique = linkedMapOf<String, GameArtifact>()
        for (artifact in artifacts) {
            require(artifact.bytes in 0..(700L * 1024 * 1024))
            val old = unique.putIfAbsent(artifact.relativePath, artifact)
            require(old == null || old == artifact) { "Conflicting artifact path" }
        }
        val totalBytes = unique.values.sumOf { it.bytes }
        require(totalBytes <= 16L * 1024 * 1024 * 1024) { "Game plan exceeds storage budget" }
        var state = InstallProgress(0, unique.size, 0)
        onProgress(state)
        for (artifact in unique.values) {
            if (isCancelled()) throw java.util.concurrent.CancellationException("Game file preparation cancelled")
            downloader.install(root, artifact)
            state = InstallProgress(state.completed + 1, state.total, state.verifiedBytes + artifact.bytes)
            onProgress(state)
        }
        return state
    }
}
