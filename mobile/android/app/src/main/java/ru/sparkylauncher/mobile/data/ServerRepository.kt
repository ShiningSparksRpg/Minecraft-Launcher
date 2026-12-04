package ru.sparkylauncher.mobile.data

import ru.sparkylauncher.mobile.domain.ServerSummary

/** Repository contract. A real Sparky Monitoring API adapter will be added
 * only after its mobile authentication/API contract is defined. */
interface ServerRepository {
    suspend fun getFavorites(): List<ServerSummary>
}
