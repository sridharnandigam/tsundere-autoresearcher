#!/usr/bin/env bash
set -euo pipefail

# Sync local profile changes into the active Hermes/autoresearcher profile.
#
# Repo layout:
#   profiles/autoresearcher/...
#   scripts/sync_profile.sh
#
# Default target:
#   ~/.hermes/profiles/autoresearcher
#
# Override target:
#   HERMES_PROFILE_DIR=/path/to/profile ./scripts/sync_profile.sh
#
# Dry run:
#   ./scripts/sync_profile.sh --dry-run
#
# Delete files in destination that no longer exist in source:
#   ./scripts/sync_profile.sh --delete
#
# Both:
#   ./scripts/sync_profile.sh --dry-run --delete

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd)"
REPO_ROOT="$(cd -- "${SCRIPT_DIR}/.." >/dev/null 2>&1 && pwd)"

SOURCE_DIR="${REPO_ROOT}/profiles/autoresearcher"
DEST_DIR="${HERMES_PROFILE_DIR:-${HOME}/.hermes/profiles/autoresearcher}"

DRY_RUN=false
DELETE=false

usage() {
  cat <<EOF
Usage: $0 [--dry-run] [--delete] [--help]

Sync local autoresearcher profile changes to the active Hermes profile.

Options:
  --dry-run   Show what would change without modifying files.
  --delete    Delete destination files that do not exist in source.
  --help      Show this help message.

Environment:
  HERMES_PROFILE_DIR   Override destination profile directory.
                       Default: ~/.hermes/profiles/autoresearcher

Source:
  ${SOURCE_DIR}

Destination:
  ${DEST_DIR}
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run)
      DRY_RUN=true
      shift
      ;;
    --delete)
      DELETE=true
      shift
      ;;
    --help|-h)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if [[ ! -d "${SOURCE_DIR}" ]]; then
  echo "Source profile directory does not exist: ${SOURCE_DIR}" >&2
  exit 1
fi

if ! command -v rsync >/dev/null 2>&1; then
  echo "rsync is required but was not found." >&2
  exit 1
fi

echo "Syncing autoresearcher profile"
echo "  Source:      ${SOURCE_DIR}"
echo "  Destination: ${DEST_DIR}"
echo "  Dry run:     ${DRY_RUN}"
echo "  Delete:      ${DELETE}"
echo

if [[ "${DRY_RUN}" != true ]]; then
  mkdir -p "${DEST_DIR}"
fi

RSYNC_ARGS=(
  -av
  --human-readable
  --itemize-changes
  --exclude ".git/"
  --exclude ".DS_Store"
  --exclude "__pycache__/"
  --exclude "*.pyc"
  --exclude "*.swp"
  --exclude "*.tmp"
  --exclude ".env"
  --exclude ".env.*"
)

if [[ "${DRY_RUN}" == true ]]; then
  RSYNC_ARGS+=(--dry-run)
fi

if [[ "${DELETE}" == true ]]; then
  RSYNC_ARGS+=(--delete)
fi

rsync "${RSYNC_ARGS[@]}" "${SOURCE_DIR}/" "${DEST_DIR}/"

echo
if [[ "${DRY_RUN}" == true ]]; then
  echo "Dry run complete. No files were changed."
else
  echo "Sync complete."
fi
