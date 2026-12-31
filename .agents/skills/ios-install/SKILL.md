---
name: ios-install
description: Install a ForeignWordsReader SwiftUI app bundle on an iOS Simulator, and launch it when requested.
---

# iOS Simulator install

Run from the repository root. Read `docs/domains/ios-swift-product-app.md` for the bundle id and safety rules.

1. If the user supplied an `.app` bundle, use it. Otherwise run the `ios-build` procedure and use `app-ios-swift/build/Build/Products/Debug-iphonesimulator/app-ios-swift.app`. Require the app executable inside the bundle.
2. Run `FWR_IOS_SIMULATOR_ID="$(python3 scripts/mobile/resolve-target.py ios)"`. It honors `IOS_SIMULATOR_ID`, selects the sole booted simulator, or boots the documented default. Stop on errors or ambiguous targets.
3. For the default artifact, run `FWR_IOS_APP="$PWD/app-ios-swift/build/Build/Products/Debug-iphonesimulator/app-ios-swift.app"`; for a supplied bundle, set this variable to its absolute path. Run `xcrun simctl install "$FWR_IOS_SIMULATOR_ID" "$FWR_IOS_APP"` and verify with `xcrun simctl get_app_container "$FWR_IOS_SIMULATOR_ID" orgIdentifier.app-ios-swift app`.
4. If launch was requested, run `xcrun simctl launch "$FWR_IOS_SIMULATOR_ID" orgIdentifier.app-ios-swift`.

Do not erase the simulator or uninstall the app. Open Simulator UI only for requested visual inspection. Report bundle path, UDID, install result, and launch result separately.
