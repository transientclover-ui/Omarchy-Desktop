#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Frankenstein contributors
# SPDX-License-Identifier: MIT

set -euo pipefail

readonly project_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
readonly work_dir=$(mktemp -d "$project_dir/tests/.kde-lockscreen.XXXXXX")
trap 'rm -rf "$work_dir"' EXIT

readonly stock=$work_dir/stock/org.kde.plasma.desktop
readonly data=$work_dir/home/.local/share
readonly target=$data/plasma/shells/org.kde.plasma.desktop
readonly ui=contents/lockscreen/LockScreenUi.qml

run() {
  env \
    HOME="$work_dir/home" \
    XDG_DATA_HOME="$data" \
    FRANKENSTEIN_STOCK_PLASMA_SHELL="$stock" \
    FRANKENSTEIN_SETUP_RECORD="$work_dir/current" \
    "$project_dir/src/bin/frankenstein-kde-lockscreen" "$@"
}

write_stock_ui() {
  cat >"$stock/$ui" <<'EOF'
actionItems: [
    ActionButton {
        icon.name: "system-suspend"
        onClicked: sessionManagement.suspend()
        visible: sessionManagement.canSuspend
    },
    ActionButton {
        icon.name: "system-suspend-hibernate"
        onClicked: sessionManagement.hibernate()
        visible: sessionManagement.canHibernate
    }
]
EOF
}

mkdir -p "$stock/contents/lockscreen" "$stock/contents/logout" "$work_dir/elsewhere"
printf 'Item {}\n' >"$stock/contents/lockscreen/LockScreen.qml"
printf 'Item {}\n' >"$work_dir/elsewhere/Logout.qml"
ln -s "$work_dir/elsewhere/Logout.qml" "$stock/contents/logout/Logout.qml"
printf '{}\n' >"$stock/metadata.json"
write_stock_ui

# Nothing there yet, and no Frankenstein setup recorded: apply does nothing.
[[ $(run status) == inactive ]]
run apply
[[ $(run status) == inactive ]]
printf 'backup-id\n' >"$work_dir/current"

# Apply builds a real copy with only the Sleep button changed.
run apply
[[ $(run status) == active ]]
[[ -z $(find "$target" -type l) ]]
[[ -f $target/contents/logout/Logout.qml && ! -L $target/contents/logout/Logout.qml ]]
cmp -s "$stock/metadata.json" "$target/metadata.json"
cmp -s "$stock/contents/lockscreen/LockScreen.qml" "$target/contents/lockscreen/LockScreen.qml"
grep -q '^        onClicked: {}$' "$target/$ui"
grep -q '^        visible: false$' "$target/$ui"
grep -q 'sessionManagement.hibernate()$' "$target/$ui"
grep -q 'visible: sessionManagement.canHibernate$' "$target/$ui"
[[ $(diff "$stock/$ui" "$target/$ui" | grep -c '^>') == 2 ]]
[[ -z $(find "${target%/*}" -maxdepth 1 -name '*.frankenstein.*') ]]

# Apply again follows stock changes and leaves no work directories.
printf 'Item { id: updated }\n' >"$stock/contents/lockscreen/LockScreen.qml"
run apply
grep -q 'updated' "$target/contents/lockscreen/LockScreen.qml"
[[ -z $(find "${target%/*}" -maxdepth 1 -name '*.frankenstein.*') ]]

# If the stock file no longer matches, fall back to the stock lock screen.
sed -i 's/sessionManagement.suspend()/sessionManagement.suspendNow()/' "$stock/$ui"
run apply 2>/dev/null
[[ $(run status) == inactive ]]
write_stock_ui
run apply
[[ $(run status) == active ]]

# Once the setup is uninstalled, the next login removes the copy.
rm "$work_dir/current"
run apply
[[ $(run status) == inactive ]]
printf 'backup-id\n' >"$work_dir/current"
run apply
[[ $(run status) == active ]]

# Remove deletes only its own copy.
run remove
[[ $(run status) == inactive ]]
run remove

# A per-user shell package that Frankenstein did not make is never touched.
mkdir -p "$target/contents"
printf 'mine\n' >"$target/contents/user-file"
[[ $(run status) == foreign ]]
run apply 2>/dev/null
run remove
[[ $(cat "$target/contents/user-file") == mine ]]
[[ ! -e $target/.frankenstein-kde-lockscreen ]]
rm -rf "$target"

# No stock shell package: nothing to build, and an old copy is removed.
run apply
mv "$stock" "$work_dir/stock-moved"
run apply
[[ $(run status) == inactive ]]

# Bad arguments.
if run 2>/dev/null; then exit 1; fi
if run bogus 2>/dev/null; then exit 1; fi

# The login hook only calls the installed tool, quietly.
sh -n "$project_dir/src/frankenstein/frankenstein-kde-lockscreen.sh"
grep -q '^    /usr/bin/frankenstein-kde-lockscreen apply >/dev/null 2>&1 || :$' \
  "$project_dir/src/frankenstein/frankenstein-kde-lockscreen.sh"

echo "kde-lockscreen: ok"
