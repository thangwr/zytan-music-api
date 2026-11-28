#!/bin/bash
set -e

mkdir -p bin

curl -fsSL https://deno.land/install.sh | DENO_INSTALL="$PWD/.deno" sh

cp .deno/bin/deno bin/deno
chmod +x bin/deno

echo "Deno installed:"
bin/deno --version
