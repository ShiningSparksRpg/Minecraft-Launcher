package ru.sparkylauncher.mobile.runtime

import java.io.File

data class MobileBackend(val jvm: JvmDescriptor, val libJvm: File, val bindings: Map<String, File>)
data class RuntimePreparation(val blockers: List<String>) {
    val ready: Boolean get() = blockers.isEmpty()
}

object RuntimeLaunchPlan {
    fun check(client: ClientDescriptor, backend: MobileBackend?, abis: List<String>): RuntimePreparation {
        val blockers = mutableListOf<String>()
        if (backend == null) {
            blockers.add("Android OpenJDK / LWJGL backend is not configured")
        } else {
            if (!JvmReadiness.verify(backend.libJvm, backend.jvm, client.javaMajor, abis))
                blockers.add("Android OpenJDK failed ABI or SHA-256 verification")
            for (name in client.dependencies.requiresMobileBindings)
                if (backend.bindings[name]?.isFile != true) blockers.add("Missing mobile binding: $name")
        }
        // A file existing is not proof of a trusted Android binding.
        blockers.add("JNI bootstrap and desktop OpenGL translation not implemented")
        return RuntimePreparation(blockers)
    }
}
