package ru.sparkylauncher.mobile.runtime

/** Conservative heap suggestion only. Native allocations and ART are separate;
 * this is not a guarantee of available memory or a game performance result. */
object MobileMemoryBudget {
    private const val MIB = 1024L * 1024L

    fun recommend(totalBytes: Long, availableBytes: Long, lowMemory: Boolean): Int? {
        if (lowMemory || totalBytes <= 0L || availableBytes <= 0L || availableBytes > totalBytes) return null
        val total = totalBytes / MIB
        val available = availableBytes / MIB
        val reserve = maxOf(768L, total / 4L)
        val heap = minOf(4096L, total / 2L, available - reserve)
        return if (heap < 1024L) null else (heap / 128L * 128L).toInt()
    }
}
