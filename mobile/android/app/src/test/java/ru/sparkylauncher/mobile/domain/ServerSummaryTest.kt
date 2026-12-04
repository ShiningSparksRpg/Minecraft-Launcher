package ru.sparkylauncher.mobile.domain

import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

class ServerSummaryTest {
    @Test
    fun acceptsValidServer() {
        val server = ServerSummary("id-1", "Sparky RPG", "play.example.net", true, 5, 50)
        assertEquals("play.example.net", server.address)
        assertEquals(5, server.playersOnline)
    }

    @Test
    fun rejectsBlankAddress() {
        assertThrows(IllegalArgumentException::class.java) {
            ServerSummary("id-1", "Sparky RPG", " ")
        }
    }
}
