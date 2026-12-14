#!/usr/bin/env bash
# Put the cloud-init first-boot settings onto the Debian system on the NUC's SSD.
# Asks for the user password; only its hash is written to the SSD.
# Usage: sudo ./seed-nuc.sh /dev/sdc
set -euo pipefail
DEV=${1:-/dev/sdc}
HERE=$(cd "$(dirname "$0")" && pwd)
[[ $EUID -eq 0 ]] || { echo "Run with sudo."; exit 1; }
model=$(lsblk -dno MODEL "$DEV" | xargs)
[[ $model == E6* ]] || { echo "$DEV is '$model', not the NUC SSD (E6). Stopping."; exit 1; }
roots=$(lsblk -lnpo NAME,FSTYPE "$DEV" | awk '$2=="ext4"{print $1}')
[[ $(wc -w <<<"$roots") -eq 1 ]] || { echo "Expected one ext4 partition on $DEV, found: $roots"; exit 1; }

read -rsp "Choose the NUC password for user: " p1; echo
read -rsp "Repeat it: " p2; echo
[[ -n $p1 && $p1 == "$p2" ]] || { echo "Passwords empty or different. Stopping."; exit 1; }
hash=$(openssl passwd -6 -stdin <<<"$p1")
tmp=$(mktemp); chmod 600 "$tmp"
sed "s|__HASH__|$hash|" "$HERE/seed/user-data" > "$tmp"

mnt=$(mktemp -d)
trap 'umount "$mnt" 2>/dev/null || true; rmdir "$mnt" 2>/dev/null || true; rm -f "$tmp"' EXIT
mount "$roots" "$mnt"
grep -q 'Debian GNU/Linux 13' "$mnt/etc/os-release" || { echo "Not a Debian 13 root. Stopping."; exit 1; }
d="$mnt/var/lib/cloud/seed/nocloud"
install -d -m 755 "$d"
install -m 600 "$tmp" "$d/user-data"
install -m 644 "$HERE/seed/meta-data" "$d/meta-data"
install -m 644 "$HERE/seed/network-config" "$d/network-config"
sync
echo "Seed written to $roots (hostname homenuc, IP 192.168.1.10). Safe to unplug the SSD."
