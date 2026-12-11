// Faseela default desktop layout — based on plasma-workspace's
// org.kde.breezedark layout (GPL-2.0-or-later): the standard Plasma
// panel, plus the Faseela default wallpaper.
loadTemplate("org.kde.plasma.desktop.defaultPanel")

var desktopsArray = desktopsForActivity(currentActivity());
for( var j = 0; j < desktopsArray.length; j++) {
    desktopsArray[j].wallpaperPlugin = 'org.kde.image';
    desktopsArray[j].currentConfigGroup = ['Wallpaper', 'org.kde.image', 'General'];
    desktopsArray[j].writeConfig('Image', 'file:///usr/share/backgrounds/faseela/default.png');
}
