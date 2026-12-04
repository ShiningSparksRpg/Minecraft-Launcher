package ru.sparkylauncher.mobile.runtime

import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import java.security.MessageDigest

class MojangMetadataTest {
    private val url = "https://piston-meta.mojang.com/v1/packages/test/1.21.11.json"
    private val descriptor = """{"id":"1.21.11","javaVersion":{"majorVersion":21,"component":"java-runtime-delta"},"mainClass":"net.minecraft.client.main.Main","downloads":{"client":{"url":"https://piston-data.mojang.com/v1/objects/test/client.jar","sha1":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","size":1000}}}""".toByteArray()
    private fun manifest(hash: String, target: String = url): ByteArray =
        JSONObject().put("versions", org.json.JSONArray().put(JSONObject()
            .put("id","1.21.11").put("url",target).put("sha1",hash))).toString().toByteArray()
    private fun digest(bytes: ByteArray) = MessageDigest.getInstance("SHA-1").digest(bytes)
        .joinToString("") { "%02x".format(it.toInt() and 255) }

    @Test fun resolvesExactVersionAndJavaRequirement() {
        val source = MojangMetadata { if (it == MojangMetadata.MANIFEST) manifest(digest(descriptor)) else descriptor }
        val result = source.resolve("1.21.11")
        assertEquals(21, result.javaMajor)
        assertEquals("java-runtime-delta", result.runtimeComponent)
        assertEquals(1000L, result.clientBytes)
    }

    @Test fun rejectsTamperedMetadata() {
        val source = MojangMetadata { if (it == MojangMetadata.MANIFEST) manifest("0".repeat(40)) else descriptor }
        assertThrows(IllegalArgumentException::class.java) { source.resolve("1.21.11") }
    }

    @Test fun rejectsUntrustedMetadataHostBeforeFetching() {
        var requests = 0
        val source = MojangMetadata {
            requests++
            manifest(digest(descriptor), "https://example.org/version.json")
        }
        assertThrows(IllegalArgumentException::class.java) { source.resolve("1.21.11") }
        assertEquals(1, requests)
    }

    @Test fun rejectsUnknownVersion() {
        val source = MojangMetadata { manifest(digest(descriptor)) }
        assertThrows(IllegalArgumentException::class.java) { source.resolve("1.20.1") }
    }
}
