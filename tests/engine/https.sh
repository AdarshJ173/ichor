#!/usr/bin/env bash
set -euo pipefail
[[ -n "$ICHOR_ROOT" && "$XDG_RUNTIME_DIR" == "$ICHOR_ROOT/run" ]]
d="$ICHOR_ROOT/tls"
mkdir -m700 -p "$d/anchors"
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -days 1 -noenc -subj '/CN=Ichor disposable test authority' -addext 'basicConstraints=critical,CA:TRUE' -keyout "$d/ca.key" -out "$d/anchors/ca.crt" 2>/dev/null
openssl req -newkey ec -pkeyopt ec_paramgen_curve:P-256 -noenc -subj '/CN=localhost' -keyout "$d/key" -out "$d/leaf.csr" 2>/dev/null
names=IP:127.0.0.1,IP:127.0.0.2,IP:127.0.0.3,IP:127.0.0.4,DNS:localhost
if [[ $1 == --instagram ]]; then
    names+=,DNS:www.instagram.com,DNS:www.instagram.com.invalid,DNS:images.cdninstagram.com
    shift
fi
printf '%s\n' 'basicConstraints=critical,CA:FALSE' "subjectAltName=$names" 'extendedKeyUsage=serverAuth' >"$d/ext"
openssl x509 -req -in "$d/leaf.csr" -CA "$d/anchors/ca.crt" -CAkey "$d/ca.key" -CAcreateserial -days 1 -extfile "$d/ext" -out "$d/cert" 2>/dev/null
exec bwrap --dev-bind / / --ro-bind "$d/anchors" /etc/ca-certificates/trust-source/anchors --ro-bind "$d/anchors/ca.crt" /etc/ca-certificates/extracted/tls-ca-bundle.pem "$@"
