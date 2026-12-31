# Working tree review findings (2026-11-07)

Scope: current tracked changes and new files in the ForeignWordsReader working tree. These findings are open; this document records the review and does not change implementation code.

## P1: Simulator install can target the wrong device

Location: [`scripts/rebuild-ios-simulator.sh:10`](../../scripts/rebuild-ios-simulator.sh#L10)

When more than one iOS Simulator is booted and neither `IOS_SIMULATOR_ID` nor `SIMULATOR_ID` is set, the script takes the first `Booted` line. It then installs and launches the app on that simulator, potentially terminating an existing app process there. This conflicts with the target selection rule used by the other mobile workflows.

Fix: reject ambiguous booted targets and list their UDIDs. Keep both explicit environment variables supported.

## P2: Android UI runner requires an ignored local configuration file

Location: [`scripts/mobile/run-android-ui-test.py:35`](../../scripts/mobile/run-android-ui-test.py#L35)

The runner reads `local.properties` unconditionally. In a checkout configured through `ANDROID_SDK_ROOT` or `ANDROID_HOME` without that file, `resolve-target.py` can select an emulator, but the runner then raises `FileNotFoundError` before installing the APKs.

Fix: reuse the SDK discovery logic from `resolve-target.py`, or check that `local.properties` exists before reading it.

## P2: A zero-test Android instrumentation run is reported as passed

Location: [`scripts/mobile/run-android-ui-test.py:50`](../../scripts/mobile/run-android-ui-test.py#L50)

The `OK (N tests)` expression also accepts `OK (0 tests)`. If the test class is removed or not discovered, the runner writes a `Passed` report even though no UI test executed.

Fix: require a positive test count before writing the passed report.

## P2: iOS build-only workflow depends on booting a specific simulator

Location: [`.agents/skills/ios-build/SKILL.md:10`](../../.agents/skills/ios-build/SKILL.md#L10)

The build skill calls `resolve-target.py ios`, which boots a simulator and fails when the documented default UDID is unavailable. A simulator app build can use Xcode's generic iOS Simulator destination without booting a device, so a build-only request can fail before compilation for an unrelated reason.

Fix: build against a generic iOS Simulator destination; select and boot a concrete UDID in install and test workflows.

## P3: Unrelated formula in the mandatory agent entrypoint

Location: [`AGENTS.md:6`](../../AGENTS.md#L6)

The standalone probability formula has no explanation or relationship to the repository instructions. The current line also contains a non-ASCII delta symbol, causing the documented ASCII check to flag `AGENTS.md`.

Fix: remove the line, or move a documented version to the domain where it belongs.
