---
name: module-unit-test
description: Run ForeignWordsReader unit tests for a selected Gradle module and target; distinguish real test results from NO-SOURCE tasks. Use for module-scoped unit-test requests, not emulator UI tests.
---

# Module unit tests

Run from the repository root. Read `docs/agent-harness.md` and the owning domain's test expectations. Select the module and target named by the user; for an unspecified shared-code request, use `shared` on JVM. Do not substitute Android instrumentation or iOS XCTest UI tests for unit tests.

| Module and target | Unit-test command | Current source coverage |
| --- | --- | --- |
| `shared`, JVM (default) | `./gradlew :shared:jvmTest` | `commonTest` and `jvmTest` |
| `shared`, Android host debug | `./gradlew :shared:testDebugUnitTest` | `commonTest` |
| `shared`, iOS Simulator Arm64 | `./gradlew :shared:iosSimulatorArm64Test` | `commonTest` |
| `compose-ui`, JVM | `./gradlew :compose-ui:jvmTest` | No test sources yet |
| `app-android`, Android host debug | `./gradlew :app-android:testDebugUnitTest` | No `src/test` yet |
| `app-desktop`, JVM | `./gradlew :app-desktop:jvmTest` | No test sources yet |

`app-ios-swift` currently has an XCTest UI target but no unit-test target. Report that absence if asked for iOS Swift unit tests; use `ios-test` only for an explicit UI-test request.

Before running a module with no listed test sources, check whether tests have since been added. If none exist, report that and skip its empty task. After running, inspect `MODULE/build/test-results/TASK/TEST-*.xml` for nonzero executed tests and failures. A `BUILD SUCCESSFUL` result with `NO-SOURCE` or no test XML means no tests ran. Report the module, target, exact task, executed/passed/failed counts, and result path. Keep modules separate in the report if several were requested.

For shared behavior, `:shared:test` is not the JVM/common suite: it aggregates Android host unit-test variants. Use `:shared:jvmTest` for the repository's normal shared-code check.
