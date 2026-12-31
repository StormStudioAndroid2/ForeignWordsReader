#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
PROJECT="$ROOT_DIR/app-ios-swift/app-ios-swift.xcodeproj"
SCHEME="app-ios-swift"
BUNDLE_ID="orgIdentifier.app-ios-swift"
DERIVED_DATA_PATH="${DERIVED_DATA_PATH:-$ROOT_DIR/app-ios-swift/build}"
APP_PATH="$DERIVED_DATA_PATH/Build/Products/Debug-iphonesimulator/$SCHEME.app"

usage() {
  cat <<'EOF'
Usage: scripts/rebuild-ios-simulator.sh [--simulator-id UDID] [--install-running]

By default, select a simulator, boot it if needed, build, install, and launch.
--install-running installs an existing app bundle on a booted simulator only.
Without a simulator ID or environment selection, choose from a terminal list.
IOS_SIMULATOR_ID and SIMULATOR_ID remain supported; the argument takes precedence.
EOF
}

fail() {
  echo "$1" >&2
  usage >&2
  exit 2
}

MODE="build-install-launch"
ARGUMENT_ID=""
while (($#)); do
  case "$1" in
    --simulator-id)
      [[ $# -ge 2 && -n "$2" && "$2" != --* ]] || fail "--simulator-id requires a UDID."
      ARGUMENT_ID="$2"
      shift 2
      ;;
    --simulator-id=*)
      ARGUMENT_ID="${1#*=}"
      [[ -n "$ARGUMENT_ID" ]] || fail "--simulator-id requires a UDID."
      shift
      ;;
    --install-running)
      MODE="install-running"
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      fail "Unknown argument: $1"
      ;;
  esac
done

REQUESTED_ID="${ARGUMENT_ID:-${IOS_SIMULATOR_ID:-${SIMULATOR_ID:-}}}"
SELECT_ARGS=(--simulator-id "$REQUESTED_ID")
if [[ "$MODE" == "install-running" ]]; then
  SELECT_ARGS+=(--running-only)
fi

SELECTION="$(python3 "$ROOT_DIR/scripts/mobile/select-ios-simulator.py" "${SELECT_ARGS[@]}")"
IFS=$'\t' read -r DEVICE_ID DEVICE_STATE <<< "$SELECTION"
[[ -n "$DEVICE_ID" && -n "$DEVICE_STATE" ]] || fail "Could not select an iOS simulator."

echo "Using simulator: $DEVICE_ID ($DEVICE_STATE)"
if [[ "$MODE" == "install-running" ]]; then
  [[ -s "$APP_PATH/$SCHEME" ]] || {
    echo "Built app executable is missing or empty: $APP_PATH/$SCHEME" >&2
    exit 1
  }
  xcrun simctl install "$DEVICE_ID" "$APP_PATH"
  exit 0
fi

if [[ "$DEVICE_STATE" != "Booted" ]]; then
  xcrun simctl boot "$DEVICE_ID"
  xcrun simctl bootstatus "$DEVICE_ID" -b
fi

if [[ "${OPEN_SIMULATOR_UI:-0}" == "1" ]]; then
  open -a Simulator
fi

xcodebuild \
  -project "$PROJECT" \
  -scheme "$SCHEME" \
  -configuration Debug \
  -destination "platform=iOS Simulator,id=$DEVICE_ID" \
  -derivedDataPath "$DERIVED_DATA_PATH" \
  CODE_SIGNING_ALLOWED=NO \
  build

[[ -s "$APP_PATH/$SCHEME" ]] || {
  echo "Built app executable is missing or empty: $APP_PATH/$SCHEME" >&2
  exit 1
}
xcrun simctl install "$DEVICE_ID" "$APP_PATH"
xcrun simctl launch --terminate-running-process "$DEVICE_ID" "$BUNDLE_ID"
