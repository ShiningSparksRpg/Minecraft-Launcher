package ru.sparkylauncher.mobile.runtime

import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.security.MessageDigest
import java.util.concurrent.CancellationException

class ArtifactInstallPlanTest {
    @get:Rule val folder = TemporaryFolder()
    private val data = "verified".toByteArray()
    private val hash = MessageDigest.getInstance("SHA-1").digest(data)
        .joinToString("") { "%02x".format(it.toInt() and 255) }
    private fun item(path: String) = GameArtifact(path, "https://piston-data.mojang.com/test.jar", hash, data.size.toLong())

    @Test fun resumesAndDeduplicates() {
        var requests = 0
        val plan = ArtifactInstallPlan(VerifiedGameFiles { _, consume ->
            requests++
            data.inputStream().use(consume)
        })
        val list = listOf(item("versions/a.jar"), item("versions/a.jar"), item("versions/b.jar"))
        var completed = 0
        assertThrows(CancellationException::class.java) {
            plan.install(folder.root, list, { completed >= 1 }) { completed = it.completed }
        }
        assertEquals(1, requests)
        val result = plan.install(folder.root, list)
        assertEquals(InstallProgress(2, 2, data.size.toLong() * 2), result)
        assertEquals(2, requests)
    }

    @Test fun rejectsConflictingPathsBeforeDownload() {
        val plan = ArtifactInstallPlan(VerifiedGameFiles { _, _ -> fail("Must not fetch conflicting files") })
        val file = item("versions/a.jar")
        assertThrows(IllegalArgumentException::class.java) {
            plan.install(folder.root, listOf(file, file.copy(sha1 = "0".repeat(40))))
        }
    }
}
