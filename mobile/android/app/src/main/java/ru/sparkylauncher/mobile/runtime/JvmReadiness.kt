package ru.sparkylauncher.mobile.runtime

import java.io.File
import java.security.MessageDigest

/** A pinned descriptor comes from the future reviewed Android OpenJDK package,
 * not from an untrusted runtime directory. A successful check is not execution. */
data class JvmDescriptor(val major: Int, val abi: String, val sha256: String)

object JvmReadiness {
    fun verify(libJvm: File, expected: JvmDescriptor, requiredMajor: Int, supportedAbis: List<String>): Boolean {
        if (expected.major != requiredMajor || expected.abi != "arm64-v8a" ||
            expected.abi !in supportedAbis || !expected.sha256.matches(Regex("[0-9a-f]{64}")) ||
            !libJvm.isFile || libJvm.length() !in 64L..(300L * 1024 * 1024)) return false
        return try {
            val hash = MessageDigest.getInstance("SHA-256")
            libJvm.inputStream().use { input ->
                val header = ByteArray(64)
                var read = 0
                while (read < header.size) {
                    val n = input.read(header, read, header.size - read)
                    if (n < 0) return false
                    read += n
                }
                // ELF64 little-endian, shared object, EM_AARCH64 (183).
                if (header[0].toInt() != 0x7f || header[1] != 69.toByte() ||
                    header[2] != 76.toByte() || header[3] != 70.toByte() ||
                    header[4] != 2.toByte() || header[5] != 1.toByte() ||
                    header[16] != 3.toByte() || header[17] != 0.toByte() ||
                    (header[18].toInt() and 255) != 183 || header[19] != 0.toByte()) return false
                hash.update(header)
                val buffer = ByteArray(64 * 1024)
                while (true) {
                    val n = input.read(buffer)
                    if (n < 0) break
                    hash.update(buffer, 0, n)
                }
                hash.digest().joinToString("") { "%02x".format(it.toInt() and 255) } == expected.sha256
            }
        } catch (_: java.io.IOException) { false }
    }
}
