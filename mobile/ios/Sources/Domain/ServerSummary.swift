import Foundation

struct ServerSummary: Identifiable, Codable, Equatable {
    let id: String
    let name: String
    let address: String
    let online: Bool?
    let playersOnline: Int?
    let playersMax: Int?
}
