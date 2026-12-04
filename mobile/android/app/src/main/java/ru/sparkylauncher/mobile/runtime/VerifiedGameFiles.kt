package ru.sparkylauncher.mobile.runtime

import java.io.File
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.URI
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.security.MessageDigest

/** Only an official artifact descriptor may reach the streaming downloader.
 * The caller must enforce account entitlement before invoking client download.
 * No download is triggered automatically by this component. */
data class GameArtifact(val relativePath: String, val url: String, val sha1: String, val bytes: Long)

class VerifiedGameFiles(
    private val open: (String, (InputStream) -> Unit) -> Unit = ::streamOfficial
) {
    fun clientArtifact(version: ClientDescriptor): GameArtifact {
        require(version.id.matches(Regex("[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")))
        return GameArtifact("versions/"+version.id+"/"+version.id+".jar",
            version.clientUrl, version.clientSha1, version.clientBytes)
    }

    /** Writes a verified artifact atomically. Never replaces existing data on failure. */
    @Synchronized
    fun install(root: File, artifact: GameArtifact): File {
        requireOfficialUrl(artifact.url, setOf("piston-data.mojang.com", "launcher.mojang.com",
            "libraries.minecraft.net", "resources.download.minecraft.net", "piston-meta.mojang.com", "launchermeta.mojang.com"))
        require(artifact.bytes in 0..(700L * 1024 * 1024))
        require(artifact.sha1.matches(Regex("[a-fA-F0-9]{40}")))
        val parts = artifact.relativePath.split("/")
        require(parts.isNotEmpty() && parts.all {
            it.matches(Regex("[A-Za-z0-9_.+-]{1,200}")) && it != "." && it != ".."
        })
        require(root.isDirectory && !Files.isSymbolicLink(root.toPath())) { "Private game directory is missing" }
        val base = root.canonicalFile
        var target = base
        for (part in parts) {
            target = File(target, part)
            require(!Files.isSymbolicLink(target.toPath())) { "Symbolic link in game path" }
        }
        require(target.canonicalPath.startsWith(base.path + File.separator))
        val parent = requireNotNull(target.parentFile)
        require(parent.isDirectory || parent.mkdirs()) { "Cannot create game directory" }
        require(!target.exists() || target.isFile) { "Artifact destination is not a file" }
        if (target.isFile && target.length() == artifact.bytes &&
            digest(target.inputStream()) == artifact.sha1.lowercase()) return target
        require(parent.usableSpace >= artifact.bytes + 16L * 1024 * 1024) { "Insufficient disk space" }
        val temporary = File.createTempFile(".sparky-download-", ".part", parent)
        try {
            var total = 0L
            val hash = MessageDigest.getInstance("SHA-1")
            temporary.outputStream().use { output ->
                open(artifact.url) { input ->
                    val buffer = ByteArray(64 * 1024)
                    while (true) {
                        val count = input.read(buffer)
                        if (count < 0) break
                        total += count
                        require(total <= artifact.bytes) { "Artifact exceeds expected size" }
                        hash.update(buffer, 0, count)
                        output.write(buffer, 0, count)
                    }
                }
                output.fd.sync()
            }
            require(total == artifact.bytes && hex(hash.digest()) == artifact.sha1.lowercase()) {
                "Artifact size or SHA-1 mismatch"
            }
            Files.move(temporary.toPath(), target.toPath(), StandardCopyOption.ATOMIC_MOVE,
                StandardCopyOption.REPLACE_EXISTING)
            return target
        } finally {
            temporary.delete()
        }
    }

    private fun digest(input: InputStream): String {
        val hash = MessageDigest.getInstance("SHA-1")
        input.use {
            val buffer = ByteArray(64 * 1024)
            while (true) {
                val n = it.read(buffer)
                if (n < 0) break
                hash.update(buffer, 0, n)
            }
        }
        return hex(hash.digest())
    }
    private fun hex(bytes: ByteArray) = bytes.joinToString("") { "%02x".format(it.toInt() and 255) }
}

private fun streamOfficial(url: String, consume: (InputStream) -> Unit) {
    val connection = URI(url).toURL().openConnection() as HttpURLConnection
    try {
        connection.instanceFollowRedirects = false
        connection.connectTimeout = 10000
        connection.readTimeout = 30000
        require(connection.responseCode == 200) { "Unexpected artifact HTTP status" }
        connection.inputStream.use(consume)
    } finally {
        connection.disconnect()
    }
}
