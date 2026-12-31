import SwiftUI
import shared

@main
struct iOSApp: App {
    @UIApplicationDelegateAdaptor(AppDelegate.self)
        var appDelegate: AppDelegate
        
        var body: some Scene {
            WindowGroup {
                RootView(appDelegate.root)
            }
        }
}

class AppDelegate: NSObject, UIApplicationDelegate {
    private static var initialReaderUriString: String? {
        #if DEBUG
        if ProcessInfo.processInfo.arguments.contains("--ui-test-show-library") {
            return nil
        }
        #endif
        return IosReaderPersistence.lastReadableEpubUriString()
    }

    let root: RootComponent = DefaultRootComponent(
        componentContext: DefaultComponentContext(lifecycle: ApplicationLifecycle()),
        readerComponentFactory: IosReaderComponentFactory(),
        bookLibraryGateway: IosBookLibraryGateway(),
        initialReaderUriString: AppDelegate.initialReaderUriString
    )
}
