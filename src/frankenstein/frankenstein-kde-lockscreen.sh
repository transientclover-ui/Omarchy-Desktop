# SPDX-FileCopyrightText: 2026 Frankenstein contributors
# SPDX-License-Identifier: MIT

# Sourced by startplasma at every Plasma login, before plasmashell and the
# screen locker start. See /usr/bin/frankenstein-kde-lockscreen.
if [ -x /usr/bin/frankenstein-kde-lockscreen ]; then
    /usr/bin/frankenstein-kde-lockscreen apply >/dev/null 2>&1 || :
fi
