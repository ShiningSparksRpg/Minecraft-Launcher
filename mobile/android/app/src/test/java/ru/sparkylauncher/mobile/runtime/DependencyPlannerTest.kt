package ru.sparkylauncher.mobile.runtime

import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import java.security.MessageDigest

class DependencyPlannerTest {
    @Test fun neverInstallsDesktopBindings() {
        val data = JSONObject("""{"libraries":[
          {"name":"com.example:plain:1","downloads":{"artifact":{"path":"com/example/plain/1/plain.jar","url":"https://libraries.minecraft.net/plain.jar","sha1":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","size":12}}},
          {"name":"org.lwjgl:lwjgl:3.3.3","downloads":{}},
          {"name":"org.lwjgl:lwjgl:3.3.3:natives-linux-arm64","downloads":{}},
          {"name":"com.example:conditional:1","rules":[{"action":"allow","os":{"name":"linux"}}]}
        ]}""")
        val plan = DependencyPlanner.fromVersion(data)
        assertEquals(1, plan.jars.size)
        assertEquals(3, plan.requiresMobileBindings.size)
    }
    @Test fun assetIndexDeduplicatesAndRejectsBadHash() {
        val data = """{"objects":{"one":{"hash":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","size":1},"two":{"hash":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","size":1}}}""".toByteArray()
        val hash = MessageDigest.getInstance("SHA-1").digest(data).joinToString("") { "%02x".format(it.toInt() and 255) }
        val index = GameArtifact("assets/indexes/test.json","https://piston-meta.mojang.com/test.json",hash,data.size.toLong())
        assertEquals(1, DependencyPlanner.assets(index,data).size)
        assertThrows(IllegalArgumentException::class.java) { DependencyPlanner.assets(index.copy(sha1="0".repeat(40)), data) }
    }
    @Test fun touchReleaseWaitsForFinalPointer() {
        val keys = TouchKeys()
        assertEquals(listOf(KeyTransition(87,true)), keys.press(1,87))
        assertTrue(keys.press(2,87).isEmpty())
        assertTrue(keys.release(1).isEmpty())
        assertEquals(listOf(KeyTransition(87,false)), keys.release(2))
        keys.press(3,32)
        assertEquals(listOf(KeyTransition(32,false)), keys.cancelAll())
    }
    @Test fun absentNativeBackendBlocksLaunch() {
        val client = ClientDescriptor("1.21.11",21,"java-runtime-delta","Main",
            "https://piston-data.mojang.com/client.jar","a".repeat(40),10)
        assertFalse(RuntimeLaunchPlan.check(client,null,listOf("arm64-v8a")).ready)
    }
}
