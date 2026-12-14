#!/usr/bin/env bash
# Reissue the nginx certificate (1 year). Add new hostnames to ~/ca/names.txt first.
set -euo pipefail; cd ~/ca
san="subjectAltName=DNS:lab"; for n in $(cat names.txt); do san="$san,DNS:$n.lab"; done; san="$san,IP:192.168.1.10,IP:100.64.0.1"
printf '[ext]\n%s\nkeyUsage=digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nbasicConstraints=CA:FALSE\n' "$san" > san.cnf
openssl req -new -key lab.key -subj "/CN=home.lab" -out lab.csr
openssl x509 -req -in lab.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 365 -sha256 -extfile san.cnf -extensions ext -out lab.crt >/dev/null 2>&1
cp lab.crt ~/docker/nginx/tls/ && sudo docker exec nginx nginx -s reload && echo reissued
