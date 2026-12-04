package ru.sparkylauncher.mobile.runtime

import org.json.JSONObject
import java.security.MessageDigest

data class GameDependencies(val jars: List<GameArtifact>, val requiresMobileBindings: List<String>, val assetIndex: GameArtifact?)

object DependencyPlanner {
    private val component = Regex("[A-Za-z0-9_.+-]{1,200}")
    private fun safePath(value: String): String {
        require(value.length <= 512 && value.split("/").all { component.matches(it) && it != "." && it != ".." })
        return value
    }
    private fun descriptor(json: JSONObject, path: String, hosts: Set<String>): GameArtifact {
        val url = json.getString("url")
        requireOfficialUrl(url, hosts)
        val hash = json.getString("sha1").lowercase()
        val bytes = json.getLong("size")
        require(hash.matches(Regex("[a-f0-9]{40}")) && bytes in 1..(700L * 1024 * 1024))
        return GameArtifact(safePath(path), url, hash, bytes)
    }

    /** Only plan portable JARs. Do not equate Android with desktop Linux.
     * Native libraries, LWJGL and conditional rules need reviewed adapters. */
    fun fromVersion(json: JSONObject): GameDependencies {
        val libs = json.optJSONArray("libraries")
        require((libs?.length() ?: 0) <= 10000)
        val jars = linkedMapOf<String, GameArtifact>()
        val blockers = linkedSetOf<String>()
        if (libs != null) for (i in 0 until libs.length()) {
            val lib = libs.getJSONObject(i)
            val name = lib.getString("name")
            val coordinate = name.split(":")
            require(coordinate.size in 3..4 && coordinate.all { component.matches(it) })
            val downloads = lib.optJSONObject("downloads")
            val native = lib.has("natives") || downloads?.has("classifiers") == true || coordinate.size == 4
            val lwjgl = coordinate[0] == "org.lwjgl" || coordinate[0].startsWith("org.lwjgl.")
            val item = downloads?.optJSONObject("artifact")
            if (native || lwjgl || lib.has("rules") || item == null) {
                blockers.add(name)
                continue
            }
            val artifact = descriptor(item, "libraries/" + item.getString("path"), setOf("libraries.minecraft.net"))
            val prior = jars.putIfAbsent(artifact.relativePath, artifact)
            require(prior == null || prior == artifact) { "Conflicting library artifacts" }
        }
        val index = json.optJSONObject("assetIndex")?.let {
            val id = it.getString("id")
            require(component.matches(id) && id != "." && id != "..")
            descriptor(it, "assets/indexes/$id.json", setOf("piston-meta.mojang.com", "launchermeta.mojang.com"))
        }
        return GameDependencies(jars.values.toList(), blockers.toList(), index)
    }

    fun assets(index: GameArtifact, bytes: ByteArray): List<GameArtifact> {
        require(index.relativePath.startsWith("assets/indexes/"))
        require(bytes.size <= 32 * 1024 * 1024 && bytes.size.toLong() == index.bytes)
        val actual = MessageDigest.getInstance("SHA-1").digest(bytes).joinToString("") { "%02x".format(it.toInt() and 255) }
        require(actual == index.sha1.lowercase())
        val objects = JSONObject(bytes.toString(Charsets.UTF_8)).getJSONObject("objects")
        require(objects.length() <= 200000)
        val result = linkedMapOf<String, GameArtifact>()
        for (name in objects.keys()) {
            val item = objects.getJSONObject(name)
            val hash = item.getString("hash").lowercase()
            val size = item.getLong("size")
            require(hash.matches(Regex("[a-f0-9]{40}")) && size in 0..(700L * 1024 * 1024))
            val path = hash.take(2) + "/" + hash
            val artifact = GameArtifact("assets/objects/$path", "https://resources.download.minecraft.net/$path", hash, size)
            val prior = result.putIfAbsent(hash, artifact)
            require(prior == null || prior == artifact)
        }
        return result.values.toList()
    }
}
