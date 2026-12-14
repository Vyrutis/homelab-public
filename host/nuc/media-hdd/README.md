Media HDD on /data (2026-12-14). fstab line:
UUID=1938b208-cae0-464d-b96c-ba3b01b562b9 /data ext4 defaults,noatime,nofail,x-systemd.device-timeout=30s 0 2
Empty mountpoint is chattr +i. Install scripts to /usr/local/bin, units to /etc/systemd/system, enable hdd-health.timer and media-containers.service.
