package ru.sparkylauncher.mobile.auth

import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class MicrosoftDeviceAuthTest {
    private val id = "12345678-1234-1234-1234-123456789abc"
    @Test fun pollingBackoffAndTokenRedaction() {
        val results = ArrayDeque(listOf(
            AuthResponse(200,JSONObject("""{"device_code":"hidden-code","user_code":"ABCD","verification_uri":"https://www.microsoft.com/link","expires_in":900,"interval":5}""")),
            AuthResponse(400,JSONObject("""{"error":"authorization_pending"}""")),
            AuthResponse(400,JSONObject("""{"error":"slow_down"}""")),
            AuthResponse(200,JSONObject("""{"access_token":"hidden-token"}"""))
        ))
        val auth = MicrosoftDeviceAuth(id, AuthTransport { _, _, _, _ -> results.removeFirst() })
        val challenge = auth.begin()
        assertFalse(challenge.toString().contains("hidden-code"))
        assertEquals(PollResult.Pending(5), auth.poll(challenge))
        assertEquals(PollResult.Pending(10), auth.poll(challenge))
        assertFalse(auth.poll(challenge,10).toString().contains("hidden-token"))
    }
    @Test fun missingEntitlementBlocksProfileAndLogin() {
        val results = ArrayDeque(listOf(
            AuthResponse(200,JSONObject("""{"Token":"xbl"}""")),
            AuthResponse(200,JSONObject("""{"Token":"xsts","DisplayClaims":{"xui":[{"uhs":"user"}]}}""")),
            AuthResponse(200,JSONObject("""{"access_token":"mc-secret"}""")),
            AuthResponse(200,JSONObject("""{"items":[]}"""))
        ))
        val auth = MicrosoftDeviceAuth(id, AuthTransport { _, _, _, _ -> results.removeFirst() })
        assertThrows(IllegalStateException::class.java) { auth.exchange(PollResult.Authorized("ms")) }
        assertTrue(results.isEmpty())
    }
}
