package ru.sparkylauncher.mobile.runtime

import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.security.MessageDigest
import java.io.File

class RuntimePreparationTest {
    @get:Rule val folder = TemporaryFolder()
    private fun digest(algorithm: String, data: ByteArray) =
        MessageDigest.getInstance(algorithm).digest(data).joinToString("") { "%02x".format(it.toInt() and 255) }

    @Test fun downloadChecksHashAndReusesVerifiedFile() {
        val data = "test artifact".toByteArray()
        var calls = 0
        val files = VerifiedGameFiles { _, consume -> calls++; data.inputStream().use(consume) }
        val artifact = GameArtifact("versions/1.21.11/client.jar",
            "https://piston-data.mojang.com/test.jar", digest("SHA-1", data), data.size.toLong())
        val target = files.install(folder.root, artifact)
        assertArrayEquals(data, target.readBytes())
        assertEquals(target, files.install(folder.root, artifact))
        assertEquals(1, calls)
        val bad = artifact.copy(sha1 = "0".repeat(40))
        assertThrows(IllegalArgumentException::class.java) { files.install(folder.root, bad) }
        assertArrayEquals(data, target.readBytes())
        assertEquals(1, target.parentFile!!.listFiles()!!.size)
    }

    @Test fun rejectsTraversalAndUnexpectedHost() {
        val files = VerifiedGameFiles { _, _ -> fail("Must not fetch invalid descriptor") }
        val artifact = GameArtifact("../client.jar", "https://piston-data.mojang.com/test.jar", "a".repeat(40), 1)
        assertThrows(IllegalArgumentException::class.java) { files.install(folder.root, artifact) }
        assertThrows(IllegalArgumentException::class.java) {
            files.install(folder.root, artifact.copy(relativePath = "client.jar", url = "https://example.org/client.jar"))
        }
    }

    @Test fun checksArm64ElfAndPinnedHash() {
        val bytes = ByteArray(64)
        bytes[0] = 127; bytes[1] = 69; bytes[2] = 76; bytes[3] = 70
        bytes[4] = 2; bytes[5] = 1; bytes[16] = 3; bytes[18] = 183.toByte()
        val file = File(folder.root, "libjvm.so").apply { writeBytes(bytes) }
        val descriptor = JvmDescriptor(21, "arm64-v8a", digest("SHA-256", bytes))
        assertTrue(JvmReadiness.verify(file, descriptor, 21, listOf("arm64-v8a")))
        assertFalse(JvmReadiness.verify(file, descriptor, 17, listOf("arm64-v8a")))
        assertFalse(JvmReadiness.verify(file, descriptor, 21, listOf("x86_64")))
        assertFalse(JvmReadiness.verify(file, descriptor.copy(sha256 = "0".repeat(64)), 21, listOf("arm64-v8a")))
    }

    @Test fun normalizesTouchAndRejectsInvalidInput() {
        assertEquals(LookDelta(18f, -18f), LookInput.map(10f, -10f, 100f, 100f))
        assertEquals(LookDelta(0f, 0f), LookInput.map(Float.NaN, 5f, 100f, 100f))
        assertEquals(LookDelta(180f, -180f), LookInput.map(1000f, -1000f, 100f, 100f))
    }
}
