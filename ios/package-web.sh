#!/bin/bash
# Package the generated web edition without running Python or accessing the network.
set -euo pipefail

build_dir="${TARGET_BUILD_DIR:?This script is run by the Xcode app target.}"
bundle="${UNLOCALIZED_RESOURCES_FOLDER_PATH:?Missing app resources path.}"
destination="${SCRIPT_OUTPUT_FILE_0:?Missing Xcode output path.}"

case "$bundle" in
    */*|.*) printf 'error: Invalid app bundle path: %s\n' "$bundle" >&2; exit 1 ;;
esac
if [[ "$bundle" != "${WRAPPER_NAME:-}" || "$bundle" != *.app || "$build_dir" != /* ||
      "$destination" != "${build_dir%/}/$bundle/Textbook" || -L "$destination" ||
      -L "${build_dir%/}/$bundle" ]]; then
    printf 'error: Refusing to stage resources outside the app bundle: %s\n' "$destination" >&2
    exit 1
fi

files=(index.html vyhladavanie.js)
directories=(predmety kapitoly assets aplikacia)
sources=()
for ((index = 1; index <= ${#files[@]} + ${#directories[@]}; index++)); do
    input_variable="SCRIPT_INPUT_FILE_${index}"
    input_path="${!input_variable}"
    if [[ -L "$input_path" || "$input_path" != /* ]]; then
        printf 'error: Invalid textbook input: %s\n' "$input_path" >&2
        exit 1
    fi
    sources+=("$input_path")
done
for index in "${!files[@]}"; do
    if [[ ! -f "${sources[index]}" || "${sources[index]##*/}" != "${files[index]}" ]]; then
        printf 'error: Missing built textbook file: %s\n' "${files[index]}" >&2
        exit 1
    fi
done
for index in "${!directories[@]}"; do
    input_path="${sources[index + ${#files[@]}]}"
    if [[ ! -d "$input_path" || "${input_path##*/}" != "${directories[index]}" ]]; then
        printf 'error: Missing built textbook directory: %s\n' "${directories[index]}" >&2
        exit 1
    fi
done

# Clear the dedicated output so deleted pages and assets are removed from incremental builds.
/bin/rm -rf -- "$destination"
/bin/mkdir -p "$destination"
/usr/bin/rsync -r --exclude '.DS_Store' --exclude '._*' --exclude '*.[dD][oO][cC][xX]' -- "${sources[@]}" "$destination/"
