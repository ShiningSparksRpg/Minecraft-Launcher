package ru.sparkylauncher.mobile.runtime

data class KeyTransition(val code: Int, val pressed: Boolean)

/** GLFW-style key transitions. Release only after the final pointer releases. */
class TouchKeys {
    private val pointers = mutableMapOf<Int, Int>()
    fun press(pointer: Int, code: Int): List<KeyTransition> {
        require(pointer >= 0 && code in 32..348)
        if (pointers[pointer] == code) return emptyList()
        val transitions = release(pointer).toMutableList()
        val alreadyPressed = code in pointers.values
        pointers[pointer] = code
        if (!alreadyPressed) transitions.add(KeyTransition(code, true))
        return transitions
    }
    fun release(pointer: Int): List<KeyTransition> {
        val code = pointers.remove(pointer) ?: return emptyList()
        return if (code in pointers.values) emptyList() else listOf(KeyTransition(code, false))
    }
    fun activeCodes(): Set<Int> = pointers.values.toSet()
    fun cancelAll(): List<KeyTransition> {
        val result = pointers.values.toSet().sorted().map { KeyTransition(it, false) }
        pointers.clear()
        return result
    }
}
