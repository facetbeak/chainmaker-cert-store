#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH="/usr/local/go/bin:$PATH"
export GOMAXPROCS=2
go version
go mod tidy
gofmt -w main.go
mkdir -p build
CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -p 1 -trimpath -ldflags='-s -w' -o build/cc71 .
package_dir=$(mktemp -d "$PWD/build/package.XXXXXX")
cp build/cc71 "$package_dir/cc71"
(cd "$package_dir" && 7z a -t7z cc71.7z cc71)
cp "$package_dir/cc71.7z" build/cc71.7z
7z l build/cc71.7z
sha256sum build/cc71.7z
