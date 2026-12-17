#!/bin/sh
# Writes the public web server config (:80 / :443) when the gateway container starts.
#   no certificate yet   -> :80 only, no listings and no sign-in (see http.conf)
#   certificate present  -> :443 with the full website, :80 redirects (see https.conf)
# After a certificate has been issued, run this again and `nginx -s reload` (scripts/public-site.ps1 does both).
set -eu
SRC=/etc/nginx/public-src
OUT=/etc/nginx/public
CERT=/etc/letsencrypt/live/apnaghar-ip

mkdir -p "$OUT"
rm -f "$OUT"/*.conf

# Host names the public server answers to; everything else is dropped.
hosts="localhost 127.0.0.1"
for h in ${PUBLIC_IP:-} ${LAN_IP:-}; do
    case "$h" in
        *[!0-9.]*) echo "public-site: ignoring '$h' (PUBLIC_IP and LAN_IP must be IPv4 addresses)" >&2 ;;
        *) case " $hosts " in *" $h "*) ;; *) hosts="$hosts $h" ;; esac ;;
    esac
done
{
    echo 'map $host $ag_host_ok {'
    echo '    default 0;'
    for h in $hosts; do echo "    $h 1;"; done
    echo '}'
} > "$OUT/00-hosts.conf"

cp "$SRC/routes.conf" "$OUT/05-routes.conf"
cp "$SRC/tunnel.conf" "$OUT/20-tunnel.conf"
if [ -s "$CERT/fullchain.pem" ] && [ -s "$CERT/privkey.pem" ]; then
    cp "$SRC/https.conf" "$OUT/10-site.conf"
    echo "public-site: certificate found: full website on :443, :80 redirects (hosts: $hosts)"
else
    cp "$SRC/http.conf" "$OUT/10-site.conf"
    echo "public-site: no certificate: HTTP on :80 without listings or sign-in (hosts: $hosts)"
fi
