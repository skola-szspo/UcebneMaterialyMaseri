import SwiftUI

@main
struct UcebniceApp: App {
    var body: some Scene {
        WindowGroup {
            LibraryScreen()
        }
    }
}

private struct LibraryScreen: View {
    @State private var loadFailed = false

    private let textbook = Bundle.main.resourceURL?.appendingPathComponent("Textbook", isDirectory: true)

    var body: some View {
        Group {
            if let textbook, FileManager.default.fileExists(atPath: textbook.appendingPathComponent("index.html").path) {
                if loadFailed {
                    ContentUnavailableView {
                        Label("Učebnica sa nenačítala", systemImage: "book.closed")
                    } actions: {
                        Button("Skúsiť znova") {
                            loadFailed = false
                        }
                    }
                } else {
                    TextbookView(root: textbook) { loadFailed = true }
                }
            } else {
                ContentUnavailableView("Učebnica nie je k dispozícii", systemImage: "book.closed")
            }
        }
        .background(Color(red: 251.0 / 255, green: 252.0 / 255, blue: 1).ignoresSafeArea())
        .preferredColorScheme(.light)
    }
}
