package ru.sparkylauncher.mobile.domain

data class ServerSummary(
    val id: String,
    val name: String,
    val address: String,
    val online: Boolean? = null,
    val playersOnline: Int? = null,
    val playersMax: Int? = null
) {
    init {
        require(id.isNotBlank())
        require(name.isNotBlank())
        require(address.isNotBlank())
    }
}
