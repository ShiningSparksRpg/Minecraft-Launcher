package ru.sparkylauncher.mobile.auth

import org.json.JSONObject
import org.json.JSONArray
import java.net.URI
import java.net.HttpURLConnection
import java.net.URLEncoder
import java.util.UUID
import java.io.ByteArrayOutputStream

class AuthResponse(val status: Int, val body: JSONObject)
fun interface AuthTransport {
    fun request(url: String, form: Map<String, String>?, json: JSONObject?, bearer: String?): AuthResponse
}
class DeviceChallenge internal constructor(
    internal val deviceCode: String, val userCode: String, val verificationUrl: String,
    val expiresIn: Int, val interval: Int
)
sealed interface PollResult {
    data class Pending(val intervalSeconds: Int) : PollResult
    data object Expired : PollResult
    data object Declined : PollResult
    class Authorized internal constructor(internal val accessToken: String) : PollResult
}
class MinecraftAccount internal constructor(val name: String, val uuid: String, internal val accessToken: String)

/** Requires a publisher-owned approved public client ID. The future caller
 * must wait between polls, honor expiry and cancellation, and use secure storage. */
class MicrosoftDeviceAuth(clientId: String, private val transport: AuthTransport = HttpAuthTransport) {
    private val client = UUID.fromString(clientId).toString()
    private val authority = "https://login.microsoftonline.com/consumers/oauth2/v2.0"

    fun begin(): DeviceChallenge {
        val response = transport.request("$authority/devicecode",
            mapOf("client_id" to client, "scope" to "XboxLive.signin offline_access"), null, null)
        check(response.status == 200) { "Microsoft device authorization unavailable" }
        val data = response.body
        val verify = data.getString("verification_uri")
        val uri = URI(verify)
        require(uri.scheme == "https" && uri.host in setOf("microsoft.com", "www.microsoft.com", "login.microsoftonline.com") &&
            uri.userInfo == null && (uri.port == -1 || uri.port == 443))
        val ttl = data.getInt("expires_in")
        val interval = data.optInt("interval", 5)
        require(ttl in 1..3600 && interval in 1..300)
        return DeviceChallenge(data.getString("device_code"), data.getString("user_code"), verify, ttl, interval)
    }

    fun poll(challenge: DeviceChallenge, interval: Int = challenge.interval): PollResult {
        require(interval >= challenge.interval && interval <= 3600)
        val response = transport.request("$authority/token", mapOf(
            "grant_type" to "urn:ietf:params:oauth:grant-type:device_code",
            "client_id" to client, "device_code" to challenge.deviceCode
        ), null, null)
        if (response.status == 200) {
            val token = response.body.getString("access_token")
            require(token.isNotBlank())
            return PollResult.Authorized(token)
        }
        return when (response.body.optString("error")) {
            "authorization_pending" -> PollResult.Pending(interval)
            "slow_down" -> PollResult.Pending((interval + 5).coerceAtMost(3600))
            "expired_token", "code_expired" -> PollResult.Expired
            "authorization_declined", "access_denied" -> PollResult.Declined
            else -> throw IllegalStateException("Microsoft authorization failed (HTTP " + response.status + ")")
        }
    }

    fun exchange(authorized: PollResult.Authorized): MinecraftAccount {
        fun post(url: String, body: JSONObject): JSONObject {
            val response = transport.request(url, null, body, null)
            check(response.status == 200) { "Account service failed (HTTP " + response.status + ")" }
            return response.body
        }
        val xbl = post("https://user.auth.xboxlive.com/user/authenticate", JSONObject()
            .put("Properties", JSONObject().put("AuthMethod", "RPS")
                .put("SiteName", "user.auth.xboxlive.com").put("RpsTicket", "d=" + authorized.accessToken))
            .put("RelyingParty", "http://auth.xboxlive.com").put("TokenType", "JWT"))
        val xsts = post("https://xsts.auth.xboxlive.com/xsts/authorize", JSONObject()
            .put("Properties", JSONObject().put("SandboxId", "RETAIL")
                .put("UserTokens", JSONArray().put(xbl.getString("Token"))))
            .put("RelyingParty", "rp://api.minecraftservices.com/").put("TokenType", "JWT"))
        val claims = xsts.getJSONObject("DisplayClaims").getJSONArray("xui").getJSONObject(0)
        val mc = post("https://api.minecraftservices.com/authentication/login_with_xbox", JSONObject()
            .put("identityToken", "XBL3.0 x=" + claims.getString("uhs") + ";" + xsts.getString("Token")))
        val token = mc.getString("access_token")
        require(token.isNotBlank())
        val entitlement = transport.request("https://api.minecraftservices.com/entitlements/mcstore", null, null, token)
        check(entitlement.status == 200 && (entitlement.body.optJSONArray("items")?.length() ?: 0) > 0) {
            "Minecraft entitlement not confirmed"
        }
        val profile = transport.request("https://api.minecraftservices.com/minecraft/profile", null, null, token)
        check(profile.status == 200) { "Minecraft profile unavailable" }
        val name = profile.body.getString("name")
        val id = profile.body.getString("id")
        require(name.matches(Regex("[A-Za-z0-9_]{3,16}")) && id.matches(Regex("[a-fA-F0-9]{32}")))
        return MinecraftAccount(name, id, token)
    }
}

private object HttpAuthTransport : AuthTransport {
    override fun request(url: String, form: Map<String, String>?, json: JSONObject?, bearer: String?): AuthResponse {
        val uri = URI(url)
        require(uri.scheme == "https" && uri.host in setOf("login.microsoftonline.com", "user.auth.xboxlive.com",
            "xsts.auth.xboxlive.com", "api.minecraftservices.com") && uri.userInfo == null && (uri.port == -1 || uri.port == 443))
        val connection = uri.toURL().openConnection() as HttpURLConnection
        try {
            connection.instanceFollowRedirects = false
            connection.connectTimeout = 15000
            connection.readTimeout = 20000
            connection.setRequestProperty("Accept", "application/json")
            if (bearer != null) connection.setRequestProperty("Authorization", "Bearer $bearer")
            if (form != null || json != null) {
                connection.requestMethod = "POST"
                connection.doOutput = true
                val body = if (form != null) {
                    connection.setRequestProperty("Content-Type", "application/x-www-form-urlencoded")
                    form.entries.joinToString("&") { URLEncoder.encode(it.key, "UTF-8") + "=" + URLEncoder.encode(it.value, "UTF-8") }
                } else {
                    connection.setRequestProperty("Content-Type", "application/json")
                    requireNotNull(json).toString()
                }
                connection.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
            }
            val status = connection.responseCode
            val input = if (status in 200..299) connection.inputStream else connection.errorStream
            val out = ByteArrayOutputStream()
            input?.use {
                val buffer = ByteArray(8192)
                while (true) {
                    val n = it.read(buffer)
                    if (n < 0) break
                    require(out.size() + n <= 1024 * 1024) { "Authentication response too large" }
                    out.write(buffer, 0, n)
                }
            }
            return AuthResponse(status, if (out.size() == 0) JSONObject() else JSONObject(out.toString("UTF-8")))
        } finally { connection.disconnect() }
    }
}
