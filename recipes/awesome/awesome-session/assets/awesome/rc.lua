-- Faseela AwesomeWM defaults (system config).
--
-- start-awesome passes this file with `awesome -c` only when the user
-- has no ~/.config/awesome/rc.lua of their own, so these defaults apply
-- out of the box and a user config always wins. To customise, copy this
-- file to ~/.config/awesome/rc.lua and edit the copy.
--
-- Press Mod4+s for the keybind help (English/Arabic), Mod4+Return for a
-- terminal, Mod4+d to launch an application by name.

local gears = require("gears")
local awful = require("awful")
require("awful.autofocus")
local wibox = require("wibox")
local beautiful = require("beautiful")
local naughty = require("naughty")
local menubar = require("menubar")
local hotkeys_popup = require("awful.hotkeys_popup")
require("awful.hotkeys_popup.keys")

-- {{{ Error handling
if awesome.startup_errors then
    naughty.notify({ preset = naughty.config.presets.critical,
                     title = "AwesomeWM startup error / خطأ في بدء AwesomeWM",
                     text = awesome.startup_errors })
end
do
    local in_error = false
    awesome.connect_signal("debug::error", function (err)
        if in_error then return end
        in_error = true
        naughty.notify({ preset = naughty.config.presets.critical,
                         title = "AwesomeWM error / خطأ في AwesomeWM",
                         text = tostring(err) })
        in_error = false
    end)
end
-- }}}

-- {{{ Theme: Faseela dark with the gold accent (same palette as the
-- Hyprland/Sway bars: bar #1d2330, gold #ebc156, lapis wallpaper).
beautiful.init({
    font          = "Noto Sans 10",
    bg_normal     = "#1d2330",
    bg_focus      = "#ebc156",
    bg_urgent     = "#c0392b",
    bg_minimize   = "#2a3040",
    fg_normal     = "#e6e6e6",
    fg_focus      = "#1d2330",
    fg_urgent     = "#ffffff",
    fg_minimize   = "#9aa3b2",
    useless_gap   = 6,
    border_width  = 2,
    border_normal = "#3a4152",
    border_focus  = "#ebc156",
    border_marked = "#c0392b",
    taglist_bg_focus    = "#ebc156",
    taglist_fg_focus    = "#1d2330",
    taglist_bg_occupied = "#2a3040",
    taglist_fg_occupied = "#e6e6e6",
    tasklist_bg_focus   = "#2a3040",
    tasklist_fg_focus   = "#ebc156",
    titlebar_bg_normal  = "#232a3a",
    titlebar_bg_focus   = "#2a3040",
    titlebar_fg_normal  = "#9aa3b2",
    titlebar_fg_focus   = "#e6e6e6",
    notification_bg     = "#232a3a",
    notification_fg     = "#e6e6e6",
    notification_border_color = "#ebc156",
    notification_border_width = 1,
    menu_bg_normal = "#232a3a",
    menu_fg_normal = "#e6e6e6",
    menu_bg_focus  = "#ebc156",
    menu_fg_focus  = "#1d2330",
    menu_height    = 24,
    menu_width     = 260,
    hotkeys_bg     = "#1d2330",
    hotkeys_fg     = "#e6e6e6",
    hotkeys_border_color = "#ebc156",
    hotkeys_modifiers_fg = "#ebc156",
    hotkeys_label_bg     = "#2a3040",
    hotkeys_label_fg     = "#e6e6e6",
    hotkeys_font         = "Noto Sans 10",
    hotkeys_description_font = "Noto Sans 9",
    icon_theme = "Faseela",
    wallpaper  = "/usr/share/backgrounds/faseela/default.png",
})
-- }}}

-- {{{ Defaults
local terminal    = "xfce4-terminal"
local filemanager = "thunar"
local editor      = "mousepad"
local browser     = "firefox"
local modkey      = "Mod4"

awful.layout.layouts = {
    awful.layout.suit.tile,
    awful.layout.suit.floating,
    awful.layout.suit.max,
    awful.layout.suit.fair,
    awful.layout.suit.tile.bottom,
    awful.layout.suit.spiral.dwindle,
}
menubar.utils.terminal = terminal
-- }}}

-- {{{ Menu (English/Arabic). The installer entry only exists on the
-- live system: faseela-install.desktop is removed by the Calamares
-- finalize step on the installed system (same live-only rule as the
-- Waybar "Install Faseela" button).
local function file_exists(path)
    local f = io.open(path, "r")
    if f then f:close() return true end
    return false
end
local live_installer = file_exists(
    "/usr/share/applications/faseela-install.desktop")

local mainmenu_items = {
    { "Terminal / الطرفية", terminal },
    { "Files / الملفات", filemanager },
    { "Browser / المتصفح", browser },
    { "Faseela Store / متجر فسيلة", "faseela-store" },
    { "Editor / المحرر", editor },
    { "Volume / الصوت", "pavucontrol" },
    { "Bluetooth / البلوتوث", "blueman-manager" },
    { "Printers / الطابعات", "system-config-printer" },
    { "Keybind help / مساعدة الاختصارات",
      function() hotkeys_popup.show_help() end },
    { "Restart AwesomeWM / إعادة تشغيل AwesomeWM", awesome.restart },
    { "Log out / تسجيل الخروج", function() awesome.quit() end },
}
if live_installer then
    table.insert(mainmenu_items, 1,
        { "Install Faseela / تثبيت فسيلة", "pkexec calamares" })
end
local mainmenu = awful.menu({ items = mainmenu_items })
local launcher = awful.widget.launcher({
    image = "/usr/share/icons/hicolor/48x48/apps/faseela.png",
    menu = mainmenu,
})
-- }}}

-- {{{ Bar widgets
local textclock = wibox.widget.textclock(" %a %d %b  %H:%M ")
textclock.tooltip = awful.tooltip({ objects = { textclock } })
textclock.tooltip.text = "Date and time / التاريخ والوقت"

local keyboardlayout = awful.widget.keyboardlayout()

local volume = awful.widget.watch(
    [[sh -c "amixer get Master 2>/dev/null | grep -o '[0-9]*%' | head -n1"]],
    5,
    function(widget, stdout)
        local level = stdout:gsub("%s+", "")
        widget:set_markup(level ~= "" and (" 🔊 " .. level .. " ") or "")
    end)
volume:buttons(gears.table.join(
    awful.button({ }, 1, function() awful.spawn("pavucontrol") end),
    awful.button({ }, 4, function()
        awful.spawn("amixer -q sset Master 5%+ unmute") end),
    awful.button({ }, 5, function()
        awful.spawn("amixer -q sset Master 5%- unmute") end)))

local battery = awful.widget.watch(
    [[sh -c "cat /sys/class/power_supply/BAT*/capacity 2>/dev/null | head -n1"]],
    30,
    function(widget, stdout)
        local level = stdout:gsub("%s+", "")
        widget:set_markup(level ~= "" and (" 🔋 " .. level .. "% ") or "")
    end)

-- Live-only installer button (see the menu note above).
local install_button = nil
if live_installer then
    install_button = wibox.widget({
        markup = '<span color="#ebc156"> Install Faseela / تثبيت فسيلة </span>',
        widget = wibox.widget.textbox,
    })
    install_button:buttons(gears.table.join(
        awful.button({ }, 1, function() awful.spawn("pkexec calamares") end)))
end
-- }}}

-- {{{ Screen setup: wallpaper, tags, bar
local taglist_buttons = gears.table.join(
    awful.button({ }, 1, function(t) t:view_only() end),
    awful.button({ modkey }, 1, function(t)
        if client.focus then client.focus:move_to_tag(t) end
    end),
    awful.button({ }, 3, awful.tag.viewtoggle),
    awful.button({ modkey }, 3, function(t)
        if client.focus then client.focus:toggle_tag(t) end
    end),
    awful.button({ }, 4, function(t) awful.tag.viewnext(t.screen) end),
    awful.button({ }, 5, function(t) awful.tag.viewprev(t.screen) end))

local tasklist_buttons = gears.table.join(
    awful.button({ }, 1, function(c)
        if c == client.focus then
            c.minimized = true
        else
            c:emit_signal("request::activate", "tasklist", { raise = true })
        end
    end),
    awful.button({ }, 3, function()
        awful.menu.client_list({ theme = { width = 300 } })
    end),
    awful.button({ }, 4, function() awful.client.focus.byidx(1) end),
    awful.button({ }, 5, function() awful.client.focus.byidx(-1) end))

local function set_wallpaper(s)
    if beautiful.wallpaper then
        gears.wallpaper.maximized(beautiful.wallpaper, s, true)
    end
end
screen.connect_signal("property::geometry", set_wallpaper)

awful.screen.connect_for_each_screen(function(s)
    set_wallpaper(s)
    awful.tag({ "1", "2", "3", "4", "5", "6", "7", "8", "9" }, s,
              awful.layout.layouts[1])
    s.promptbox = awful.widget.prompt()
    s.layoutbox = awful.widget.layoutbox(s)
    s.layoutbox:buttons(gears.table.join(
        awful.button({ }, 1, function() awful.layout.inc(1) end),
        awful.button({ }, 3, function() awful.layout.inc(-1) end),
        awful.button({ }, 4, function() awful.layout.inc(1) end),
        awful.button({ }, 5, function() awful.layout.inc(-1) end)))
    s.taglist = awful.widget.taglist({
        screen = s,
        filter = awful.widget.taglist.filter.all,
        buttons = taglist_buttons,
    })
    s.tasklist = awful.widget.tasklist({
        screen = s,
        filter = awful.widget.tasklist.filter.currenttags,
        buttons = tasklist_buttons,
    })
    s.wibox = awful.wibar({ position = "top", screen = s, height = 28 })
    local right = {
        layout = wibox.layout.fixed.horizontal,
        wibox.widget.systray(),
        keyboardlayout,
        volume,
        battery,
        textclock,
        s.layoutbox,
    }
    s.wibox:setup({
        layout = wibox.layout.align.horizontal,
        {
            layout = wibox.layout.fixed.horizontal,
            launcher,
            s.taglist,
            install_button,
            s.promptbox,
        },
        s.tasklist,
        right,
    })
end)
-- }}}

-- {{{ Mouse bindings
root.buttons(gears.table.join(
    awful.button({ }, 3, function() mainmenu:toggle() end),
    awful.button({ }, 4, awful.tag.viewnext),
    awful.button({ }, 5, awful.tag.viewprev)))
-- }}}

-- {{{ Key bindings (descriptions are English/Arabic for Mod4+s)
local globalkeys = gears.table.join(
    awful.key({ modkey }, "s", hotkeys_popup.show_help,
        { description = "show keybind help / عرض مساعدة الاختصارات",
          group = "help / المساعدة" }),
    awful.key({ modkey }, "F1", function()
            awful.spawn(editor .. " /usr/share/faseela/awesome/keybinds.txt")
        end,
        { description = "open keybind list / فتح قائمة الاختصارات",
          group = "help / المساعدة" }),
    awful.key({ modkey }, "Return", function() awful.spawn(terminal) end,
        { description = "open terminal / فتح الطرفية",
          group = "launcher / التشغيل" }),
    awful.key({ modkey }, "d", function() menubar.show() end,
        { description = "launch application / تشغيل تطبيق",
          group = "launcher / التشغيل" }),
    awful.key({ modkey }, "e", function() awful.spawn(filemanager) end,
        { description = "open files / فتح الملفات",
          group = "launcher / التشغيل" }),
    awful.key({ modkey }, "b", function() awful.spawn(browser) end,
        { description = "open browser / فتح المتصفح",
          group = "launcher / التشغيل" }),
    awful.key({ modkey, "Shift" }, "s",
        function() awful.spawn("faseela-store") end,
        { description = "open Faseela Store / فتح متجر فسيلة",
          group = "launcher / التشغيل" }),
    awful.key({ modkey }, "r", function()
            awful.screen.focused().promptbox:run()
        end,
        { description = "run command / تنفيذ أمر",
          group = "launcher / التشغيل" }),
    awful.key({ modkey }, "Escape", function()
            awful.spawn("xfce4-screensaver-command -l")
        end,
        { description = "lock screen / قفل الشاشة",
          group = "session / الجلسة" }),
    awful.key({ modkey, "Control" }, "r", awesome.restart,
        { description = "restart AwesomeWM / إعادة تشغيل AwesomeWM",
          group = "session / الجلسة" }),
    awful.key({ modkey, "Shift" }, "q", awesome.quit,
        { description = "log out / تسجيل الخروج",
          group = "session / الجلسة" }),
    awful.key({ }, "Print", function()
            awful.spawn("xfce4-screenshooter -f")
        end,
        { description = "screenshot (full screen) / لقطة شاشة كاملة",
          group = "tools / أدوات" }),
    awful.key({ modkey }, "Print", function()
            awful.spawn("xfce4-screenshooter -r")
        end,
        { description = "screenshot (region) / لقطة منطقة",
          group = "tools / أدوات" }),
    awful.key({ }, "XF86AudioRaiseVolume", function()
            awful.spawn("amixer -q sset Master 5%+ unmute") end,
        { description = "volume up / رفع الصوت", group = "tools / أدوات" }),
    awful.key({ }, "XF86AudioLowerVolume", function()
            awful.spawn("amixer -q sset Master 5%- unmute") end,
        { description = "volume down / خفض الصوت", group = "tools / أدوات" }),
    awful.key({ }, "XF86AudioMute", function()
            awful.spawn("amixer -q sset Master toggle") end,
        { description = "mute / كتم الصوت", group = "tools / أدوات" }),
    awful.key({ }, "XF86MonBrightnessUp", function()
            awful.spawn("brightnessctl set 5%+") end,
        { description = "brightness up / رفع الإضاءة",
          group = "tools / أدوات" }),
    awful.key({ }, "XF86MonBrightnessDown", function()
            awful.spawn("brightnessctl set 5%-") end,
        { description = "brightness down / خفض الإضاءة",
          group = "tools / أدوات" }),
    awful.key({ modkey }, "Left", awful.tag.viewprev,
        { description = "previous workspace / مساحة العمل السابقة",
          group = "workspaces / مساحات العمل" }),
    awful.key({ modkey }, "Right", awful.tag.viewnext,
        { description = "next workspace / مساحة العمل التالية",
          group = "workspaces / مساحات العمل" }),
    awful.key({ modkey }, "j", function() awful.client.focus.byidx(1) end,
        { description = "focus next window / التركيز على النافذة التالية",
          group = "windows / النوافذ" }),
    awful.key({ modkey }, "k", function() awful.client.focus.byidx(-1) end,
        { description = "focus previous window / التركيز على النافذة السابقة",
          group = "windows / النوافذ" }),
    awful.key({ modkey, "Shift" }, "j",
        function() awful.client.swap.byidx(1) end,
        { description = "swap with next window / التبديل مع النافذة التالية",
          group = "windows / النوافذ" }),
    awful.key({ modkey, "Shift" }, "k",
        function() awful.client.swap.byidx(-1) end,
        { description = "swap with previous window / التبديل مع النافذة السابقة",
          group = "windows / النوافذ" }),
    awful.key({ modkey, "Control" }, "j",
        function() awful.screen.focus_relative(1) end,
        { description = "focus next screen / التركيز على الشاشة التالية",
          group = "windows / النوافذ" }),
    awful.key({ modkey, "Control" }, "k",
        function() awful.screen.focus_relative(-1) end,
        { description = "focus previous screen / التركيز على الشاشة السابقة",
          group = "windows / النوافذ" }),
    awful.key({ modkey }, "u", awful.client.urgent.jumpto,
        { description = "jump to urgent window / الذهاب لنافذة عاجلة",
          group = "windows / النوافذ" }),
    awful.key({ modkey }, "Tab", function()
            awful.client.focus.history.previous()
            if client.focus then client.focus:raise() end
        end,
        { description = "previous window / النافذة السابقة",
          group = "windows / النوافذ" }),
    awful.key({ modkey }, "l", function() awful.tag.incmwfact(0.05) end,
        { description = "widen main area / توسيع المنطقة الرئيسية",
          group = "layout / التخطيط" }),
    awful.key({ modkey }, "h", function() awful.tag.incmwfact(-0.05) end,
        { description = "narrow main area / تضييق المنطقة الرئيسية",
          group = "layout / التخطيط" }),
    awful.key({ modkey, "Shift" }, "h",
        function() awful.tag.incnmaster(1, nil, true) end,
        { description = "more main windows / نوافذ رئيسية أكثر",
          group = "layout / التخطيط" }),
    awful.key({ modkey, "Shift" }, "l",
        function() awful.tag.incnmaster(-1, nil, true) end,
        { description = "fewer main windows / نوافذ رئيسية أقل",
          group = "layout / التخطيط" }),
    awful.key({ modkey }, "space", function() awful.layout.inc(1) end,
        { description = "next layout / التخطيط التالي",
          group = "layout / التخطيط" }),
    awful.key({ modkey, "Shift" }, "space",
        function() awful.layout.inc(-1) end,
        { description = "previous layout / التخطيط السابق",
          group = "layout / التخطيط" }),
    awful.key({ modkey, "Control" }, "n", function()
            local c = awful.client.restore()
            if c then
                c:emit_signal("request::activate", "key.unminimize",
                              { raise = true })
            end
        end,
        { description = "restore minimized window / استعادة نافذة مصغرة",
          group = "windows / النوافذ" }))

local clientkeys = gears.table.join(
    awful.key({ modkey }, "f", function(c)
            c.fullscreen = not c.fullscreen
            c:raise()
        end,
        { description = "toggle fullscreen / ملء الشاشة",
          group = "windows / النوافذ" }),
    awful.key({ modkey, "Shift" }, "c", function(c) c:kill() end,
        { description = "close window / إغلاق النافذة",
          group = "windows / النوافذ" }),
    awful.key({ modkey }, "q", function(c) c:kill() end,
        { description = "close window / إغلاق النافذة",
          group = "windows / النوافذ" }),
    awful.key({ modkey, "Control" }, "space",
        awful.client.floating.toggle,
        { description = "toggle floating / النافذة العائمة",
          group = "windows / النوافذ" }),
    awful.key({ modkey, "Control" }, "Return", function(c)
            c:swap(awful.client.getmaster())
        end,
        { description = "make main window / جعلها النافذة الرئيسية",
          group = "windows / النوافذ" }),
    awful.key({ modkey }, "o", function(c) c:move_to_screen() end,
        { description = "move to next screen / النقل للشاشة التالية",
          group = "windows / النوافذ" }),
    awful.key({ modkey }, "t", function(c) c.ontop = not c.ontop end,
        { description = "keep on top / البقاء في الأعلى",
          group = "windows / النوافذ" }),
    awful.key({ modkey }, "n", function(c) c.minimized = true end,
        { description = "minimize window / تصغير النافذة",
          group = "windows / النوافذ" }),
    awful.key({ modkey }, "m", function(c)
            c.maximized = not c.maximized
            c:raise()
        end,
        { description = "toggle maximize / تكبير النافذة",
          group = "windows / النوافذ" }))

-- Workspaces 1-9: Mod4+number views, Mod4+Shift+number moves the window.
for i = 1, 9 do
    globalkeys = gears.table.join(globalkeys,
        awful.key({ modkey }, "#" .. i + 9, function()
                local screen = awful.screen.focused()
                local tag = screen.tags[i]
                if tag then tag:view_only() end
            end,
            { description = "view workspace " .. i ..
                  " / عرض مساحة العمل " .. i,
              group = "workspaces / مساحات العمل" }),
        awful.key({ modkey, "Shift" }, "#" .. i + 9, function()
                if client.focus then
                    local tag = client.focus.screen.tags[i]
                    if tag then client.focus:move_to_tag(tag) end
                end
            end,
            { description = "move window to workspace " .. i ..
                  " / نقل النافذة لمساحة العمل " .. i,
              group = "workspaces / مساحات العمل" }))
end
root.keys(globalkeys)
-- }}}

-- {{{ Window mouse bindings and rules
local clientbuttons = gears.table.join(
    awful.button({ }, 1, function(c)
        c:emit_signal("request::activate", "mouse_click", { raise = true })
    end),
    awful.button({ modkey }, 1, function(c)
        c:emit_signal("request::activate", "mouse_click", { raise = true })
        awful.mouse.client.move(c)
    end),
    awful.button({ modkey }, 3, function(c)
        c:emit_signal("request::activate", "mouse_click", { raise = true })
        awful.mouse.client.resize(c)
    end))

awful.rules.rules = {
    { rule = { },
      properties = {
          border_width = beautiful.border_width,
          border_color = beautiful.border_normal,
          focus = awful.client.focus.filter,
          raise = true,
          keys = clientkeys,
          buttons = clientbuttons,
          screen = awful.screen.preferred,
          placement = awful.placement.no_overlap +
                      awful.placement.no_offscreen,
          size_hints_honor = false,
      } },
    { rule_any = {
          instance = { "pavucontrol", "blueman-manager" },
          class = { "Pavucontrol", "Blueman-manager", "Gnome-disks" },
          role = { "pop-up", "dialog" },
      },
      properties = { floating = true } },
    { rule_any = { type = { "normal", "dialog" } },
      properties = { titlebars_enabled = true } },
}
-- }}}

-- {{{ Titlebars (mouse users get close/maximize/minimize buttons)
client.connect_signal("request::titlebars", function(c)
    local buttons = gears.table.join(
        awful.button({ }, 1, function()
            c:emit_signal("request::activate", "titlebar", { raise = true })
            awful.mouse.client.move(c)
        end),
        awful.button({ }, 3, function()
            c:emit_signal("request::activate", "titlebar", { raise = true })
            awful.mouse.client.resize(c)
        end))
    awful.titlebar(c, { size = 26 }):setup({
        {
            awful.titlebar.widget.iconwidget(c),
            buttons = buttons,
            layout = wibox.layout.fixed.horizontal,
        },
        {
            { align = "center", widget = awful.titlebar.widget.titlewidget(c) },
            buttons = buttons,
            layout = wibox.layout.flex.horizontal,
        },
        {
            awful.titlebar.widget.floatingbutton(c),
            awful.titlebar.widget.maximizedbutton(c),
            awful.titlebar.widget.stickybutton(c),
            awful.titlebar.widget.ontopbutton(c),
            awful.titlebar.widget.closebutton(c),
            layout = wibox.layout.fixed.horizontal(),
        },
        layout = wibox.layout.align.horizontal,
    })
end)
-- }}}

-- {{{ Signals
client.connect_signal("manage", function(c)
    if awesome.startup and not c.size_hints.user_position
       and not c.size_hints.program_position then
        awful.placement.no_offscreen(c)
    end
end)
client.connect_signal("mouse::enter", function(c)
    c:emit_signal("request::activate", "mouse_enter", { raise = false })
end)
client.connect_signal("focus", function(c)
    c.border_color = beautiful.border_focus
end)
client.connect_signal("unfocus", function(c)
    c.border_color = beautiful.border_normal
end)
-- }}}

-- {{{ Autostart: AwesomeWM runs no XDG autostart, so the session
-- helpers start here (each guarded so a restart does not duplicate).
local function spawn_once(cmd, match)
    -- Probe with an argv pgrep, never a shell line: a shell running
    -- "pgrep -f '<pat>' || <cmd>" has <cmd> (which contains <match>)
    -- in its own command line, so pgrep -f always matches the shell
    -- itself and no helper ever spawns. Bracketing the pattern did
    -- not help for the same reason (iso-awesome GUI 49659137052 and
    -- 49674021858, both 22/23). pgrep never matches itself, and
    -- Awesome's own command line contains none of the match strings.
    awful.spawn.easy_async(
        { "pgrep", "-u", os.getenv("USER") or "", "-f", match },
        function(_, _, _, exitcode)
            if exitcode ~= 0 then awful.spawn(cmd) end
        end)
end
-- US + Arabic keyboard, Alt+Shift toggles. The Xorg InputClass
-- (01-faseela-keyboard.conf) already sets this at server start; this
-- covers sessions started outside LightDM.
awful.spawn("setxkbmap -layout us,ara -option grp:alt_shift_toggle")
awful.spawn.with_shell(
    "dbus-update-activation-environment DISPLAY XAUTHORITY " ..
    "XDG_CURRENT_DESKTOP XDG_SESSION_TYPE 2>/dev/null; " ..
    "xdg-user-dirs-update 2>/dev/null")
spawn_once("/usr/bin/faseela-audio-session", "faseela-audio-session")
spawn_once("/usr/libexec/polkit-mate-authentication-agent-1",
           "polkit-mate-authentication-agent")
spawn_once("nm-applet", "nm-applet")
spawn_once("blueman-applet", "blueman-applet")
-- Lock screen (Mod4+Escape): xfce4-screensaver's XDG autostart is
-- OnlyShowIn=XFCE, so start the daemon here.
spawn_once("xfce4-screensaver", "xfce4-screensaver")
-- }}}

-- {{{ First-boot welcome (once per user, English/Arabic)
do
    local marker = gears.filesystem.get_configuration_dir() ..
                   ".faseela-welcomed"
    if not file_exists(marker) then
        gears.filesystem.make_directories(
            gears.filesystem.get_configuration_dir())
        local f = io.open(marker, "w")
        if f then f:write("welcomed\n") f:close() end
        naughty.notify({
            title = "Welcome to Faseela AwesomeWM / أهلاً بك في فسيلة AwesomeWM",
            text = "Mod4+Return: terminal / الطرفية\n" ..
                   "Mod4+d: launch app / تشغيل تطبيق\n" ..
                   "Mod4+s: keybind help / مساعدة الاختصارات\n" ..
                   "Alt+Shift: English/Arabic keyboard / لوحة مفاتيح عربي/إنجليزي",
            timeout = 30,
        })
    end
end
-- }}}
