#!/bin/sh
# Makes a throwaway CA and a certificate for the local site. Nothing here is a real secret.
set -e
cd "$(dirname "$0")" && mkdir -p certs && cd certs
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 3650 -subj "/CN=bench ca" -addext "keyUsage=critical,keyCertSign,cRLSign" -keyout ca.key -out ca.pem 2>/dev/null
openssl req -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -subj "/CN=www.bol.com" -keyout site.key -out site.csr 2>/dev/null
printf "subjectAltName=DNS:www.bol.com,DNS:login.bol.com,DNS:discord.example.com\nbasicConstraints=CA:FALSE\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid\n" > ext
openssl x509 -req -in site.csr -CA ca.pem -CAkey ca.key -CAcreateserial -days 3650 -extfile ext -out site.pem 2>/dev/null
rm -f site.csr ext ca.srl
