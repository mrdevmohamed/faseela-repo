#!/bin/sh
# faseela-calamares-finalize — Faseela-specific install finalization.
#
# Runs INSIDE the installed system (Calamares shellprocess module,
# dontChroot=false) after unpackfs copied the live root and the fstab,
# users and locale modules wrote their configuration. Adapted from
# bootstrap/install.sh (mrdevmohamed/faseela) steps 4 and 6-7: the rsync
# copy, partitioning, fstab, user and hostname are handled by Calamares
# modules; this script does the parts only Faseela can do:
#   1. regenerate the installed-system initramfs with saq
#   2. install GRUB (BIOS + UEFI) with the static Faseela grub.cfg + theme
#   3. remove the live session's leftovers (live user account, doas rule,
#      login banner, home)
#
# The root password and the regular user are already set by the users
# module, so this script never prompts for a password.
set -eu
log() { echo "faseela-finalize: $*"; }

# --- 1) installed-system initramfs -------------------------------------------
# /boot holds the kernel + initramfs the faseela-bootfiles step copied from
# the live media (/cdrom/boot) before this script ran. unpackfs copies the
# live root — which has no /boot — and excludes /cdrom, so without that
# step there is no kernel here at all (live-proven 2026-12-07, finding
# P1: the install failed here with "no kernel in /boot"). The live
# initramfs boots the squashfs; the installed system needs one that mounts
# the real root by UUID, so regenerate it with saq (same as install.sh
# step 4). If saq is missing or fails, the copied live initramfs stays:
# it boots the installed disk too when root=UUID= is passed (the /init
# script checks that first), so this is a warning, not a failure.
KVER=""
for k in /boot/vmlinuz-*; do
    [ -e "$k" ] || continue
    KVER="${k#/boot/vmlinuz-}"
done
[ -n "$KVER" ] || { log "error: no kernel in /boot"; exit 1; }
if [ -x /usr/sbin/saq ]; then
    log "generating installed-system initramfs for $KVER"
    /usr/sbin/saq --kernel "$KVER" --update-default || log "warning: saq failed; keeping the copied live initramfs"
else
    log "warning: /usr/sbin/saq not found; keeping the copied live initramfs"
fi

# --- 2) GRUB ------------------------------------------------------------------
# Same layout as install.sh step 6: UEFI -> removable GRUB on the ESP at
# /boot/efi without touching NVRAM; BIOS -> MBR of the disk holding root.
# The partition module mounted the ESP at /boot/efi; /sys, /dev and /proc
# are mounted in the target by the mount module, so firmware detection,
# findmnt and blkid work from inside the chroot.
ROOTPART="$(findmnt -no SOURCE / | head -n 1)"
[ -n "$ROOTPART" ] || { log "error: cannot find the root device"; exit 1; }
ROOT_UUID="$(blkid -s UUID -o value "$ROOTPART" | head -n 1)"
[ -n "$ROOT_UUID" ] || { log "error: cannot read UUID of $ROOTPART"; exit 1; }
log "root $ROOTPART UUID $ROOT_UUID"
if [ -d /sys/firmware/efi ]; then
    FW=uefi
else
    FW=bios
fi
log "firmware mode: $FW"
if [ "$FW" = uefi ]; then
    grub-install --target=x86_64-efi --efi-directory=/boot/efi --boot-directory=/boot --removable --no-nvram
else
    # Derive the whole disk from the root partition (vda2 -> vda,
    # nvme0n1p2 -> nvme0n1) and refuse anything that is not a whole disk.
    case "$ROOTPART" in
        /dev/nvme*n*p[0-9]*|/dev/mmcblk*p[0-9]*|/dev/loop*p[0-9]*)
            DISK="${ROOTPART%p[0-9]*}";;
        *)
            DISK="$(printf '%s' "$ROOTPART" | sed 's/[0-9]*$//')";;
    esac
    [ -b "$DISK" ] || { log "error: derived disk $DISK is not a block device"; exit 1; }
    [ "$(lsblk -ndo TYPE "$DISK" 2>/dev/null)" = disk ] || { log "error: $DISK is not a whole disk"; exit 1; }
    grub-install --target=i386-pc --boot-directory=/boot "$DISK"
fi
mkdir -p /boot/grub

# The Faseela boot screen (same as install.sh): the theme comes from the
# faseela-branding package in the installed root, the font from grub-install.
THEME_SRC=""
[ -f /usr/share/grub/themes/faseela/theme.txt ] && THEME_SRC=/usr/share/grub/themes/faseela
FONT_SRC=""
[ -f /boot/grub/fonts/unicode.pf2 ] && FONT_SRC=/boot/grub/fonts/unicode.pf2
GRUB_THEME=0
if [ -n "$THEME_SRC" ] && [ -n "$FONT_SRC" ]; then
    mkdir -p /boot/grub/themes/faseela /boot/grub/fonts
    cp -r "$THEME_SRC/." /boot/grub/themes/faseela/
    GRUB_THEME=1
    log "grub theme: faseela"
else
    log "grub theme: none (theme: ${THEME_SRC:-missing}, font: ${FONT_SRC:-missing}) — keeping the plain boot menu"
fi

# QEMU acceptance runs only (same guard as install.sh): a serial console
# plus a one-shot unit that reports the actual /proc/1/comm. Opt-in and
# test-only; never written to ordinary installations.
QEMU_TEST_ARGS=""
if [ "${FASEELA_QEMU_BOOT_TEST:-0}" = 1 ]; then
    QEMU_TEST_ARGS="console=tty0 console=ttyS0,115200 loglevel=7 ignore_loglevel panic=60"
    log "installing the temporary QEMU PID 1 acceptance probe"
    mkdir -p /usr/libexec /etc/systemd/system/multi-user.target.wants
    cat > /usr/libexec/faseela-boot-acceptance <<'PROBE'
#!/bin/sh
IFS= read -r init_comm < /proc/1/comm
printf 'FASEELA_BOOT_ACCEPTANCE pid1=%s\n' "$init_comm" > /dev/console
if profile_output="$(/usr/bin/nawa --root / system profile show 2>/dev/null)" \
    && printf '%s\n' "$profile_output" \
        | grep -Eq '^[[:space:]]+init-system = systemd([[:space:]]|$)'; then
    printf 'FASEELA_BOOT_ACCEPTANCE system-profile=systemd\n' > /dev/console
else
    printf 'FASEELA_BOOT_ACCEPTANCE system-profile=missing\n' > /dev/console
fi
PROBE
    chmod 0755 /usr/libexec/faseela-boot-acceptance
    cat > /etc/systemd/system/faseela-boot-acceptance.service <<'UNIT'
[Unit]
Description=Temporary Faseela installed-disk PID 1 acceptance probe
After=local-fs.target
Before=getty.target

[Service]
Type=oneshot
ExecStart=/usr/libexec/faseela-boot-acceptance

[Install]
WantedBy=multi-user.target
UNIT
    ln -sfn ../faseela-boot-acceptance.service \
        /etc/systemd/system/multi-user.target.wants/faseela-boot-acceptance.service
fi

: > /boot/grub/grub.cfg
if [ "$GRUB_THEME" = 1 ]; then
    cat >> /boot/grub/grub.cfg <<'GFX'
set menu_color_normal=white/black
set menu_color_highlight=black/yellow
if loadfont ${prefix}/fonts/unicode.pf2; then
    set gfxmode=auto
    insmod all_video
    insmod gfxterm
    insmod gfxmenu
    insmod png
    terminal_output gfxterm
    set theme=${prefix}/themes/faseela/theme.txt
    export theme
fi

GFX
fi
if [ "${FASEELA_QEMU_BOOT_TEST:-0}" = 1 ]; then
    cat >> /boot/grub/grub.cfg <<'GRUB_SERIAL'
serial --unit=0 --speed=115200 --word=8 --parity=no --stop=1
terminal_input serial
terminal_output serial
GRUB_SERIAL
fi
cat >> /boot/grub/grub.cfg <<EOF
set default=0
set timeout=3

menuentry "faseela" {
    linux /boot/vmlinuz root=UUID=$ROOT_UUID quiet $QEMU_TEST_ARGS
    initrd /boot/initramfs.img
}

menuentry "faseela (verbose)" {
    linux /boot/vmlinuz root=UUID=$ROOT_UUID loglevel=7 $QEMU_TEST_ARGS
    initrd /boot/initramfs.img
}
EOF

# --- 3) live session leftovers -------------------------------------------------
# The live session's extras (initramfs.sh: make_live_user) were copied with
# the rest of the root: the passwordless `live` user, its home, its doas
# rule and the login banner. Delete the account itself here, as well as in
# the removeuser module (which runs after this step and needs its own
# removeuser.conf): the module silently does nothing when its config is
# missing, and a passwordless local account must never survive the install
# (live-proven 2026-12-08, install test #2 finding F13). If this step
# already removed the account, the module's userdel fails on a missing
# user — but that module never fails the install, it only logs a warning.
if command -v userdel >/dev/null 2>&1; then
    userdel -f live || log "warning: userdel live failed; removeuser module will retry"
else
    log "warning: userdel not found; live account left for the removeuser module"
fi
[ ! -f /etc/doas.conf ] || sed -i '/^permit nopass live$/d' /etc/doas.conf
[ ! -f /etc/issue ] || sed -i '/Faseela live session/,/doas faseela-install/d' /etc/issue
rm -rf /home/live
# The "Install Faseela" entry is live-only (Jana 2026-12-13: installer
# icon on the desktop of every flavor's live session). The skel copy
# would otherwise land on the installed user's desktop, and the
# applications copy in every installed app menu (and Sway's waybar
# button keys off that file's existence), so remove all copies here.
rm -f /usr/share/applications/faseela-install.desktop
rm -f /etc/skel/Desktop/faseela-install.desktop
rm -f /home/*/Desktop/faseela-install.desktop

log "done"
