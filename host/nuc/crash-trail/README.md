# crash-trail (NUC)

Answers "why did it die?" next time.
- `crash-trail.timer`: every 15 s appends temps (cpu/nvme/pch/acpi), CPU MHz, load, free memory and the busiest process to `/var/log/crash-trail/trail.log` and flushes it (rotates at 5 MB, keeps one `.old`, about 7 days). After a crash the last line is the machine's state just before it stopped.
- `crash-trail-boot.service`: at boot checks whether the previous boot ended cleanly (journald's "Journal stopped" line). Writes `/var/log/crash-trail/boots.log` and sends an ntfy message: urgent "CRASHED or lost power" with the last 3 heartbeats, or a normal "restarted" note naming the shutdown type.

Install: copy the two scripts to `/usr/local/bin`, the units to `/etc/systemd/system`, then `systemctl daemon-reload && systemctl enable --now crash-trail.timer crash-trail-boot.service`.
Reading it: `tail -n 40 /var/log/crash-trail/trail.log`, `cat /var/log/crash-trail/boots.log`.
