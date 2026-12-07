#!/bin/sh
# faseela-calamares-bootfiles — copy the kernel + initramfs into the
# installed system's /boot, and create the /boot/vmlinuz +
# /boot/initramfs.img aliases the static grub.cfg refers to.
#
# Runs on the LIVE system (Calamares shellprocess module,
# dontChroot=true), BEFORE the finalize step: ${ROOT} is the target
# mountpoint from the live side, and /cdrom (the live media) only exists
# there. Adapted from bootstrap/install.sh step 4 (mrdevmohamed/faseela):
# source order is the boot media first, then the live /boot.
#
# Why this step exists: unpackfs copies the live root — which has no
# /boot at all — and explicitly excludes /cdrom, so without this step the
# target's /boot stays empty and finalize fails with "no kernel in
# /boot" at job 22/25 (live-proven 2026-12-07, finding P1). Failing here,
# with the source named, beats failing there.
set -eu
log() { echo "faseela-bootfiles: $*"; }

ROOT="${ROOT:?ROOT (target mountpoint) is not set}"

# source order: boot media > live /boot
KERNEL=""
INITRD=""
for src in /cdrom/boot /boot; do
    [ -z "$KERNEL" ] || break
    k="$(ls "$src"/vmlinuz-* 2>/dev/null | sort -V | tail -1 || true)"
    [ -n "$k" ] || continue
    KNAME="$(basename "$k")"
    KVER="${KNAME#vmlinuz-}"
    # Prefer a version-matched image; the live ISO currently also provides
    # the compatibility name initramfs.img.
    if [ -f "$src/initramfs-$KVER.img" ]; then
        INITRD="$src/initramfs-$KVER.img"
    elif [ -f "$src/initramfs.img" ]; then
        INITRD="$src/initramfs.img"
    else
        log "warning: $src has $KNAME but no matching initramfs — skipping"
        continue
    fi
    KERNEL="$k"
done
[ -n "$KERNEL" ] || { log "error: no kernel with initramfs found in /cdrom/boot or /boot"; exit 1; }
KNAME="$(basename "$KERNEL")"
KVER="${KNAME#vmlinuz-}"
log "installing kernel $KNAME from $(dirname "$KERNEL")"
mkdir -p "$ROOT/boot"
cp "$KERNEL" "$ROOT/boot/$KNAME"
cp "$INITRD" "$ROOT/boot/initramfs-$KVER.img"
# The installed GRUB config uses stable aliases. Each kernel hook updates
# these atomically after its versioned kernel/initramfs pair is complete.
ln -sfn "vmlinuz-$KVER" "$ROOT/boot/.vmlinuz.new"
mv -Tf "$ROOT/boot/.vmlinuz.new" "$ROOT/boot/vmlinuz"
ln -sfn "initramfs-$KVER.img" "$ROOT/boot/.initramfs.new"
mv -Tf "$ROOT/boot/.initramfs.new" "$ROOT/boot/initramfs.img"
log "done: /boot/vmlinuz-$KVER + /boot/initramfs-$KVER.img, aliases vmlinuz + initramfs.img"
