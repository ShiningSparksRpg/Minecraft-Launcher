package ru.sparkylauncher.mobile.runtime

import org.junit.Assert.*
import org.junit.Test

class MobileMemoryBudgetTest {
    private val gib = 1024L * 1024 * 1024
    @Test fun reservesSystemAndNativeMemory() {
        assertEquals(2048, MobileMemoryBudget.recommend(8*gib, 4*gib, false))
        assertEquals(4096, MobileMemoryBudget.recommend(16*gib, 12*gib, false))
    }
    @Test fun rejectsLowMemoryAndImpossibleValues() {
        assertNull(MobileMemoryBudget.recommend(8*gib, 4*gib, true))
        assertNull(MobileMemoryBudget.recommend(4*gib, gib, false))
        assertNull(MobileMemoryBudget.recommend(4*gib, 5*gib, false))
    }
}
