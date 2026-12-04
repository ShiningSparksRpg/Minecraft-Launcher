package ru.sparkylauncher.mobile.runtime

import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.net.URI
import java.net.HttpURLConnection
import java.security.MessageDigest

data class ClientDescriptor(
    val id: String,
    val javaMajor: Int,
    val runtimeComponent: String,
    val mainClass: String,
    val clientUrl: String,
    val clientSha1: String,
    val clientBytes: Long,
    val dependencies: GameDependencies = GameDependencies(emptyList(), emptyList(), null)
)

/** Resolve only official HTTPS metadata. No game files or executables are downloaded. */
class MojangMetadata(private val fetch: (String) -> ByteArray = ::fetchOfficialMetadata) {
    fun resolve(version: String): ClientDescriptor {
        require(version.matches(Regex("[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")))
        val manifestBytes = fetch(MANIFEST)
        require(manifestBytes.size <= MAX_METADATA_BYTES) { "Manifest too large" }
        val manifest = JSONObject(manifestBytes.toString(Charsets.UTF_8))
        val entries = manifest.getJSONArray("versions")
        val matching = (0 until entries.length()).map { entries.getJSONObject(it) }
            .filter { it.getString("id") == version }
        require(matching.size == 1) { "Version is absent or ambiguous" }
        val entry = matching.single()
        val url = entry.getString("url")
        requireOfficialUrl(url, metadataHosts)
        val hash = validatedSha1(entry.getString("sha1"))
        val bytes = fetch(url)
        require(bytes.size <= MAX_METADATA_BYTES) { "Metadata too large" }
        require(sha1(bytes) == hash) { "Version metadata hash mismatch" }
        val json = JSONObject(bytes.toString(Charsets.UTF_8))
        require(json.getString("id") == version) { "Version metadata ID mismatch" }
        val java = json.optJSONObject("javaVersion")
        val major = java?.getInt("majorVersion") ?: 8
        val component = java?.getString("component") ?: "jre-legacy"
        require(major in 8..99 && component.matches(Regex("[A-Za-z0-9_-]{1,80}")))
        val client = json.getJSONObject("downloads").getJSONObject("client")
        val clientUrl = client.getString("url")
        requireOfficialUrl(clientUrl, setOf("piston-data.mojang.com", "launcher.mojang.com"))
        val size = client.getLong("size")
        require(size in 1..(700L * 1024 * 1024))
        val main = json.getString("mainClass")
        require(main.matches(Regex("[A-Za-z_$][A-Za-z0-9_$.]{0,199}")))
        return ClientDescriptor(version, major, component, main, clientUrl,
            validatedSha1(client.getString("sha1")), size, DependencyPlanner.fromVersion(json))
    }

    companion object {
        const val MANIFEST = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
    }
}

private const val MAX_METADATA_BYTES = 8 * 1024 * 1024
private val metadataHosts = setOf("piston-meta.mojang.com", "launchermeta.mojang.com")
internal fun requireOfficialUrl(url: String, hosts: Set<String>) {
    val uri = URI(url)
    require(uri.scheme == "https" && uri.host in hosts &&
        uri.userInfo == null && uri.fragment == null && (uri.port == -1 || uri.port == 443))
}
private fun validatedSha1(value: String): String {
    require(value.matches(Regex("[0-9a-fA-F]{40}")))
    return value.lowercase()
}
private fun sha1(data: ByteArray): String =
    MessageDigest.getInstance("SHA-1").digest(data).joinToString("") { "%02x".format(it.toInt() and 255) }

private fun fetchOfficialMetadata(url: String): ByteArray {
    requireOfficialUrl(url, metadataHosts)
    val connection = URI(url).toURL().openConnection() as HttpURLConnection
    try {
        connection.instanceFollowRedirects = false
        connection.connectTimeout = 10000
        connection.readTimeout = 15000
        require(connection.responseCode == 200) { "Unexpected metadata HTTP status" }
        require(connection.contentLengthLong <= MAX_METADATA_BYTES)
        val out = ByteArrayOutputStream()
        connection.inputStream.use { input ->
            val buffer = ByteArray(16384)
            while (true) {
                val n = input.read(buffer)
                if (n < 0) break
                require(out.size() + n <= MAX_METADATA_BYTES) { "Metadata too large" }
                out.write(buffer, 0, n)
            }
        }
        return out.toByteArray()
    } finally {
        connection.disconnect()
    }
}
