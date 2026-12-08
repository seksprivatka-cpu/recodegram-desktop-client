#!/usr/bin/env python3
"""RecodeGram: bypass broken pkg-config .pc files for FFmpeg's Windows build.

The meson-generated .pc files cannot be resolved by the MSYS2 pkg-config
used in FFmpeg's configure (one library after another fails).  Telegram only
enables three external FFmpeg libraries after we drop the optional dav1d and
openh264 decoders: ffnvcodec, opus and vpx.  A tiny shim answers exactly the
queries FFmpeg's configure makes, with concrete unix-style paths.
"""
import os
import re
import sys

libs_dir = os.environ.get('LIBS_DIR')
if not libs_dir:
    raise SystemExit('LIBS_DIR is not set')
workspace = os.environ.get('GITHUB_WORKSPACE')
if not workspace:
    raise SystemExit('GITHUB_WORKSPACE is not set')

script = os.path.join(libs_dir, 'patches', 'build_ffmpeg_win.sh')
if not os.path.isfile(script):
    raise SystemExit('build_ffmpeg_win.sh not found at ' + script)

with open(script, 'r', encoding='utf-8', newline='') as file:
    original = file.read()

# meson's .pc files are unreliable on this toolchain; FFmpeg does not need
# these two optional decoders (native av1/h264 + hardware decode remain).
patched = (original
           .replace('--enable-libdav1d', '')
           .replace('--enable-decoder=libdav1d', '')
           .replace('--enable-libopenh264', ''))

unix_libs = re.sub(r'\b([A-Za-z]):[\\/](?![\\/])', lambda m: '/' + m.group(1).lower() + '/', libs_dir).replace('\\', '/')
shim_dir = os.path.join(libs_dir, 'local', 'bin')
os.makedirs(shim_dir, exist_ok=True)
shim_path = unix_libs + '/local/bin/pkg-config'

shim = """#!/bin/sh
# RecodeGram pkg-config shim for FFmpeg (only enabled external libs).
PREFIX="%s/local"

pkg=''
for a in "$@"; do
    case "$a" in
        --*) ;;
        *) pkg=`printf '%%s' "$a" | sed 's/ .*//'`; break ;;
    esac
done

case "$1" in
    --version)
        echo 0.29.2
        exit 0
        ;;
esac

case "$pkg" in
    opus|vpx|ffnvcodec) ;;
    *) exit 1 ;;
esac

case "$1" in
    --exists|--modversion)
        case "$pkg" in
            opus) echo 1.4 ;;
            vpx) echo 1.14.0 ;;
            ffnvcodec) echo 12.1.14.0 ;;
        esac
        exit 0
        ;;
    --cflags|--cflags-only-I)
        if [ "$pkg" = opus ]; then
            echo "-I$PREFIX/include/opus"
        else
            echo "-I$PREFIX/include"
        fi
        exit 0
        ;;
    --libs)
        case "$pkg" in
            opus) echo "-L$PREFIX/lib -lopus" ;;
            vpx) echo "-L$PREFIX/lib -lvpx" ;;
            ffnvcodec) echo "" ;;
        esac
        exit 0
        ;;
    --variable=includedir)
        if [ "$pkg" = opus ]; then
            echo "$PREFIX/include/opus"
        else
            echo "$PREFIX/include"
        fi
        exit 0
        ;;
esac
exit 0
""" % unix_libs

shim_file = os.path.join(shim_dir, 'pkg-config')
with open(shim_file, 'w', encoding='utf-8', newline='\n') as file:
    file.write(shim)
os.chmod(shim_file, 0o755)

# Route FFmpeg's configure through the shim by putting it first on PATH.
# (Passing --pkg-config= with a unix path makes FFmpeg's configure misdetect
# the host as native MSYS and die.) The checkout on Windows may use CRLF.
anchor = 'set -e'
if anchor not in patched:
    raise SystemExit('set -e anchor not found in build_ffmpeg_win.sh')
line_end = '\r\n' if '\r\n' in patched else '\n'
patched = patched.replace(
    anchor,
    'set -e' + line_end +
    'export PATH="%s:$PATH"' % (unix_libs + '/local/bin') + line_end,
    1,
)

with open(script, 'w', encoding='utf-8', newline='\n') as file:
    file.write(patched)

print('wrote pkg-config shim at', shim_path)
print('routed FFmpeg configure through shim; dropped optional dav1d/openh264')
