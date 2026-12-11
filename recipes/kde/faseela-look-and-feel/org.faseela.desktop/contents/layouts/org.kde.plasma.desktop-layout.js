// Faseela default desktop layout — based on plasma-workspace's
// org.kde.breezedark layout (GPL-2.0-or-later): the standard Plasma
// panel, plus the Faseela default wallpaper and the taskmanager pins
// (file manager + browser only — the stock default also pins System
// Settings and Discover, which this flavor does not ship).
loadTemplate("org.kde.plasma.desktop.defaultPanel")

var desktopsArray = desktopsForActivity(currentActivity());
for( var j = 0; j < desktopsArray.length; j++) {
    desktopsArray[j].wallpaperPlugin = 'org.kde.image';
    desktopsArray[j].currentConfigGroup = ['Wallpaper', 'org.kde.image', 'General'];
    desktopsArray[j].writeConfig('Image', 'file:///usr/share/backgrounds/faseela/default.png');
}

// The stock icon-tasks default pins System Settings and Discover
// (plasma-desktop applets/taskmanager/main.xml), which the Faseela KDE
// flavor does not ship — they render as "?" placeholders. Pin only the
// apps the flavor ships: the file manager and the browser. Guarded so a
// scripting-API change can never abort the layout (the panel already
// exists from the template above; worst case the "?" pins stay).
try {
    var panelsArray = panels();
    for( var p = 0; p < panelsArray.length; p++) {
        var tasksArray = panelsArray[p].widgets("org.kde.plasma.icontasks");
        for( var t = 0; t < tasksArray.length; t++) {
            tasksArray[t].currentConfigGroup = ["General"];
            tasksArray[t].writeConfig("launchers", ["preferred://filemanager", "preferred://browser"]);
        }
    }
} catch (e) {
    print("org.faseela.desktop layout: could not pin taskmanager launchers: " + e);
}
