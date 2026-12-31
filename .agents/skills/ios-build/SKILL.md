---
name: ios-build
description: Build the ForeignWordsReader SwiftUI iOS app for Simulator and verify the app bundle when asked to compile iOS.
---

# iOS Simulator build

Run from the repository root. Read `docs/agent-harness.md` and the build/run section of `docs/domains/ios-swift-product-app.md`.

1. Run `FWR_IOS_SIMULATOR_ID="$(python3 scripts/mobile/resolve-target.py ios)"`. The resolver honors `IOS_SIMULATOR_ID`, selects the sole booted simulator, or boots the documented iPhone 16 Pro with iOS 18.4.
2. Run `xcodebuild -project app-ios-swift/app-ios-swift.xcodeproj -scheme app-ios-swift -configuration Debug -destination "platform=iOS Simulator,id=$FWR_IOS_SIMULATOR_ID" -derivedDataPath app-ios-swift/build build`.
3. Require a nonempty `app-ios-swift/build/Build/Products/Debug-iphonesimulator/app-ios-swift.app/app-ios-swift`. Do not install or launch the app for a build-only request.

Report the selected UDID, Xcode result and absolute app bundle path. Do not present an older bundle as a successful new build.
