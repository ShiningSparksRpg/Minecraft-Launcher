import SwiftUI

private enum SparkyPalette {
    static let background = Color(red: 0.918, green: 0.969, blue: 1.0)
    static let iceBlue = Color(red: 0.412, green: 0.749, blue: 0.918)
    static let ink = Color(red: 0.098, green: 0.220, blue: 0.306)
    static let muted = Color(red: 0.376, green: 0.490, blue: 0.569)
}

struct ContentView: View {
    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    Text("✦ SPARKY")
                        .font(.system(size: 32, weight: .bold))
                        .foregroundStyle(SparkyPalette.ink)
                    Text("LAUNCHER")
                        .font(.caption.weight(.bold))
                        .foregroundStyle(SparkyPalette.iceBlue)
                    Text("Твой Minecraft. Твои приключения.")
                        .foregroundStyle(SparkyPalette.muted)
                    feature("Серверы", "Скоро — избранные Minecraft-серверы и быстрый доступ")
                    feature("Аккаунт", "Скоро — единый аккаунт Sparky")
                    feature("Новости", "Скоро — обновления и события проекта")
                    Text("Мобильная версия находится в разработке. Запуск Minecraft Java Edition пока не поддерживается.")
                        .font(.footnote)
                        .foregroundStyle(SparkyPalette.muted)
                        .padding(.top, 8)
                }
                .padding(24)
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            .background(SparkyPalette.background.ignoresSafeArea())
            .toolbar(.hidden, for: .navigationBar)
        }
        .tint(SparkyPalette.iceBlue)
    }

    private func feature(_ title: String, _ detail: String) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(title).font(.headline).foregroundStyle(SparkyPalette.ink)
            Text(detail).font(.subheadline).foregroundStyle(SparkyPalette.muted)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(18)
        .background(.white, in: RoundedRectangle(cornerRadius: 18))
    }
}
