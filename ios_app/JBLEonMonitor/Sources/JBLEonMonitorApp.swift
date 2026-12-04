import SwiftUI

enum AppThemePreference: String, CaseIterable, Identifiable {
    case system, light, dark
    var id: String { rawValue }
    var title: String {
        switch self {
        case .system: "System"
        case .light: "Light"
        case .dark: "Dark"
        }
    }
    var colorScheme: ColorScheme? {
        switch self {
        case .system: nil
        case .light: .light
        case .dark: .dark
        }
    }
}

@main
struct JBLEonMonitorApp: App {
    @StateObject private var ble = EonBleManager()
    @AppStorage("appTheme") private var appThemeRaw: String = AppThemePreference.system.rawValue

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(ble)
                .preferredColorScheme((AppThemePreference(rawValue: appThemeRaw) ?? .system).colorScheme)
        }
    }
}
