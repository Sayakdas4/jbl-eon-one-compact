import SwiftUI

@main
struct JBLEonMonitorApp: App {
    @StateObject private var ble = EonBleManager()

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(ble)
                .preferredColorScheme(.dark)
        }
    }
}
