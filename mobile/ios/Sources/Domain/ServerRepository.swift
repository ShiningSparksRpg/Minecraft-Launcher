import Foundation

protocol ServerRepository {
    func favorites() async throws -> [ServerSummary]
}

/// Runtime capability is deliberately abstract. iOS Java Edition execution
/// is not claimed or enabled by this companion application.
protocol MinecraftRuntimeBridge {
    var isSupported: Bool { get }
    func launch(profileID: String) async throws
}
