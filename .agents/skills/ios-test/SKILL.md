---
name: ios-test
description: Run ForeignWordsReader XCTest UI tests on iOS Simulator and report the result bundle and failures.
---

# iOS Simulator test

Run from the repository root. Read `docs/agent-harness.md` and the verification section of `docs/domains/ios-swift-product-app.md`.

1. If shared behavior changed, run `./gradlew :shared:jvmTest` as required by the domain verification matrix.
2. Run `FWR_IOS_SIMULATOR_ID="$(python3 scripts/mobile/resolve-target.py ios)"`. The resolver honors `IOS_SIMULATOR_ID` and stops on ambiguous targets.
3. Run `mkdir -p app-ios-swift/build/TestResults` and `FWR_IOS_RESULT_BUNDLE="$PWD/app-ios-swift/build/TestResults/ios-ui-$(date +%Y%m%d-%H%M%S).xcresult"`. If that path already exists, choose a new timestamp; never reuse a result bundle.
4. Run `xcodebuild -project app-ios-swift/app-ios-swift.xcodeproj -scheme app-ios-swift -configuration Debug -destination "platform=iOS Simulator,id=$FWR_IOS_SIMULATOR_ID" -derivedDataPath app-ios-swift/build -resultBundlePath "$FWR_IOS_RESULT_BUNDLE" test`. XCTest builds and installs its own app and runner.
5. Check the Xcode exit code and inspect the new `.xcresult` with `xcrun xcresulttool get test-results summary --path "$FWR_IOS_RESULT_BUNDLE"` when available. Capture focused simulator logs if a test fails.

Report the UDID, test count, failures, and result bundle path. A successful launch alone is not a passed test. Never erase or uninstall app data.
