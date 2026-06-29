#!/usr/bin/env bash
set -euo pipefail

PROFILE_NAME="autoresearcher"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC_PROFILE="$REPO_ROOT/profiles/$PROFILE_NAME"

# Override if your Hermes profile directory is different:
#   HERMES_PROFILES_DIR=/path/to/profiles ./scripts/sync_profile.sh
HERMES_PROFILES_DIR="${HERMES_PROFILES_DIR:-$HOME/.hermes/profiles}"
DEST_PROFILE="$HERMES_PROFILES_DIR/$PROFILE_NAME"

DRY_RUN=false
DELETE_EXTRA=false

usage() {
  cat <<EOF
Usage: $0 [options]

Options:
  --profile NAME       Profile name to sync. Default: autoresearcher
  --src PATH           Source profile directory. Default: ./profiles/<profile>
  --dest PATH          Destination profile directory. Default: ~/.hermes/profiles/<profile>
  --delete-extra       Delete destination files not present in source, except protected local files
  --dry-run            Show what would be copied
  -h, --help           Show this help

Examples:
  $0
  $0 --dry-run
  $0 --delete-extra
  $0 --profile autoresearcher
  HERMES_PROFILES_DIR=~/.config/hermes/profiles $0
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --profile)
      PROFILE_NAME="$2"
      SRC_PROFILE="$REPO_ROOT/profiles/$PROFILE_NAME"
      DEST_PROFILE="$HERMES_PROFILES_DIR/$PROFILE_NAME"
      shift 2
      ;;
    --src)
      SRC_PROFILE="$2"
      shift 2
      ;;
    --dest)
      DEST_PROFILE="$2"
      shift 2
      ;;
    --delete-extra)
      DELETE_EXTRA=true
      shift
      ;;
    --dry-run)
      DRY_RUN=true
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage
      exit 1
      ;;
  esac
done

if [[ ! -d "$SRC_PROFILE" ]]; then
  echo "Source profile does not exist: $SRC_PROFILE" >&2
  exit 1
fi

mkdir -p "$DEST_PROFILE"

RSYNC_ARGS=(
  -av
  --human-readable
  --exclude ".env"
  --exclude ".env.*"
  --exclude "*.local"
  --exclude "*.secret"
  --exclude "*.secrets"
  --exclude "secrets/"
  --exclude "memory/"
  --exclude "sessions/"
  --exclude "logs/"
  --exclude "state/"
  --exclude "*.db"
  --exclude "*.sqlite"
  --exclude "*.sqlite3"
)

if [[ "$DELETE_EXTRA" == true ]]; then
  RSYNC_ARGS+=(
    --delete
    --delete-excluded
    --filter "P .env"
    --filter "P .env.*"
    --filter "P *.local"
    --filter "P *.secret"
    --filter "P *.secrets"
    --filter "P secrets/"
    --filter "P memory/"
    --filter "P sessions/"
    --filter "P logs/"
    --filter "P state/"
    --filter "P *.db"
    --filter "P *.sqlite"
    --filter "P *.sqlite3"
  )
fi

if [[ "$DRY_RUN" == true ]]; then
  RSYNC_ARGS+=(--dry-run)
fi

echo "Repo root:       $REPO_ROOT"
echo "Profile name:    $PROFILE_NAME"
echo "Source profile:  $SRC_PROFILE"
echo "Dest profile:    $DEST_PROFILE"
echo "Delete extra:    $DELETE_EXTRA"
echo "Dry run:         $DRY_RUN"
echo

rsync "${RSYNC_ARGS[@]}" "$SRC_PROFILE/" "$DEST_PROFILE/"

echo
if [[ "$DRY_RUN" == true ]]; then
  echo "Dry run complete. No files were changed."
else
  echo "Profile synced successfully."
  echo
  echo "Installed profile path:"
  echo "  $DEST_PROFILE"
  echo
  echo "Next:"
  echo "  Start Hermes with the '$PROFILE_NAME' profile using your normal Hermes profile command."
fi