# /etc/xdg/plasma-workspace/env/faseela-qt-platformtheme.sh — Qt platform
# theme for the Plasma session.
#
# startplasma sources <config>/plasma-workspace/env/*.sh at session start
# (plasma-workspace 6.8.4, startkde/startplasma.cpp: runEnvironmentScripts,
# called first in main(), before the Plasma session starts), so the
# exported variables reach plasmashell, kwin, and every app launched in
# the session. This is the documented place for session environment
# variables ("This is where you can define environment variables that
# will be available to all KDE programs").
#
# Qt only loads the KDE platform theme (KDEPlasmaPlatformTheme6.so, plugin
# key "kde", plasma-integration 6.8.4 qt6/src/platformtheme/
# kdeplatformtheme.json) when QT_QPA_PLATFORMTHEME=kde. startplasma never
# sets it, so without this QtWidgets apps (Dolphin, Konsole) fall back to
# a light style with the wrong icon theme even though the session theme
# is FaseelaDark — proven by GUI test 48826684780 (Dolphin interior
# luminance 255, 0 icon cells, while ColorScheme=FaseelaDark,
# Icons=Faseela, and both plugins were present in the session).
#
# Only set it when nothing else already did: a value from environment.d,
# SDDM, or a user script in ~/.config/plasma-workspace/env/ (sourced after
# the system one) wins.
export QT_QPA_PLATFORMTHEME="${QT_QPA_PLATFORMTHEME:-kde}"
