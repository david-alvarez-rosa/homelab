#!/bin/sh
set -eu
C=manual-install-nextcloud-aio-talk-1
D=/srv/cloud.alvarezrosa.com/manual-install
ENVF=$D/.env
EXTRA="https://cloud.alvarezmagan.com, https://cloud.relevo.now"
TURN_LOCAL=127.0.0.1

[ "$(docker inspect -f "{{.State.Running}}" "$C" 2>/dev/null)" = true ] || exit 0

if ! docker exec "$C" grep -qF "$EXTRA" /conf/signaling.conf 2>/dev/null; then
    docker exec "$C" sed -i "s|^urls = https://cloud.alvarezrosa.com.*|urls = https://cloud.alvarezrosa.com, $EXTRA|" /conf/signaling.conf
    docker exec "$C" pkill -HUP -f nextcloud-spreed-signaling || true
    logger -t talk-multidomain "re-applied $EXTRA to signaling.conf and reloaded"
fi

if ! grep -q "^TURN_DOMAIN=$TURN_LOCAL\$" "$ENVF"; then
    sed -i "/^TURN_DOMAIN=/d" "$ENVF"
    sed -i "/^TURN_SECRET=/a TURN_DOMAIN=$TURN_LOCAL" "$ENVF"
    logger -t talk-multidomain "restored TURN_DOMAIN=$TURN_LOCAL in .env"
fi
