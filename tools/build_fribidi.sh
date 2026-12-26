#!/bin/sh
# Rebuild bin/fribidi-0.dll (GNU FriBiDi, LGPL 2.1+) for Windows x64 from the unmodified release source.
# Needs: curl, tar, python with `pip install ziglang`. Run from the app folder: sh tools/build_fribidi.sh
set -e
V=1.0.16
T=$(mktemp -d)
curl -sSL -o "$T/f.tar.xz" "https://github.com/fribidi/fribidi/releases/download/v$V/fribidi-$V.tar.xz"
tar xf "$T/f.tar.xz" -C "$T"
cd "$T/fribidi-$V/lib"
cat > fribidi-config.h <<CFG
#ifndef FRIBIDI_CONFIG_H
#define FRIBIDI_CONFIG_H
#define FRIBIDI "fribidi"
#define FRIBIDI_NAME "GNU FriBidi"
#define FRIBIDI_BUGREPORT "https://github.com/fribidi/fribidi/issues/new"
#define FRIBIDI_VERSION "$V"
#define FRIBIDI_MAJOR_VERSION 1
#define FRIBIDI_MINOR_VERSION 0
#define FRIBIDI_MICRO_VERSION 16
#define FRIBIDI_INTERFACE_VERSION 4
#define FRIBIDI_INTERFACE_VERSION_STRING "4"
#define FRIBIDI_SIZEOF_INT 4
#endif
CFG
printf '%s\n' '#define HAVE_INTTYPES_H 1' '#define HAVE_MEMMOVE 1' '#define HAVE_MEMSET 1' '#define HAVE_STDINT_H 1' \
  '#define HAVE_STDIO_H 1' '#define HAVE_STDLIB_H 1' '#define HAVE_STRING_H 1' '#define HAVE_STRINGIZE 1' \
  '#define HAVE_SYS_STAT_H 1' '#define HAVE_SYS_TYPES_H 1' '#define HAVE_WCHAR_H 1' '#define STDC_HEADERS 1' > ../config.h
python -m ziglang cc -target x86_64-windows-gnu -shared -O2 -DHAVE_CONFIG_H -DFRIBIDI_BUILD -I. -I.. -o fribidi-0.dll *.c
cd - >/dev/null
cp "$T/fribidi-$V/lib/fribidi-0.dll" bin/
cp "$T/fribidi-$V/COPYING" bin/FRIBIDI-COPYING.txt
echo "bin/fribidi-0.dll rebuilt"
