# completions for ~/.local/bin/lab (homelab NUC control)
set -l subs status ps logs follow restart update open ssh backup alerts help
set -l ctrs audiobookshelf dozzle scrutiny speedtest-tracker backrest minecraft authentik-server authentik-worker cadvisor diun filebrowser glances grafana homepage immich_server immich_machine_learning jellyfin nginx ntfy pihole portainer prometheus prowlarr qbittorrent radarr seerr sonarr uptime-kuma vaultwarden
set -l names home grafana pihole jellyfin immich audiobooks kuma prometheus seerr vaultwarden ntfy desktop failai sonarr radarr prowlarr qbit auth portainer logs disks speed backups

complete -c lab -f
complete -c lab -n "not __fish_seen_subcommand_from $subs" -a "$subs"
complete -c lab -n "__fish_seen_subcommand_from logs follow restart update" -a "$ctrs"
complete -c lab -n "__fish_seen_subcommand_from open" -a "$names"
