#!/bin/sh
set -eu
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
if [ "$(id -u)" = 0 ]; then echo "Install as your desktop user, not root."; exit 1; fi
gui=0
if [ "${1:-}" = --launch ]; then gui=1; shift; fi
ask() {
    printf '%s [y/N] ' "$1"
    read -r consent
    case "$consent" in y|Y|yes) return 0;; *) return 1;; esac
}
case "$(uname -s):$(uname -m)" in
  Linux:x86_64|Linux:aarch64|Linux:arm64)
    if ! python3 -c 'import sys;sys.exit(sys.version_info<(3,9))' 2>/dev/null ||
       ! command -v ssh >/dev/null || ! command -v ssh-keygen >/dev/null ||
       { [ "$gui" = 1 ] && ! python3 -c 'import tkinter' 2>/dev/null; }; then
        ask "Install Python, Tk, OpenSSH client and optional QR tools using the OS package manager?" || exit 1
        if command -v pacman >/dev/null; then
            sudo pacman -S --needed python tk openssh qrencode zbar
        elif command -v apt-get >/dev/null; then
            sudo apt-get install python3 python3-tk openssh-client qrencode zbar-tools
        else echo "No supported package manager"; exit 1; fi
    fi
    if [ "$gui" = 1 ] && { ! command -v qrencode >/dev/null || ! command -v zbarimg >/dev/null; }; then
        if ask "Install optional QR pairing tools? You can also paste pairing cards."; then
            if command -v pacman >/dev/null; then sudo pacman -S --needed qrencode zbar
            else sudo apt-get install qrencode zbar-tools; fi
        fi
    fi
    if ! [ -x /usr/sbin/sshd ] && ! [ -x /usr/bin/sshd ] && [ -t 0 ]; then
        if ask "Install OpenSSH server? The OS package may start SSH for all existing users."; then
            if command -v apt-get >/dev/null; then sudo apt-get install openssh-server
            else sudo pacman -S --needed openssh; fi
        fi
    fi
    ;;
  Darwin:arm64)
    if ! python3 -c 'import tkinter,sys;sys.exit(sys.version_info<(3,9))' 2>/dev/null; then
        ask "Download and install the signed Python Software Foundation Python 3.15.3 package with Tk?" || exit 1
        work=$(mktemp -d)
        pkg=$work/python.pkg
        curl --proto '=https' --fail --silent --show-error -o "$pkg" https://www.python.org/ftp/python/3.15.3/python-3.15.3-macos11.pkg
        pkgutil --check-signature "$pkg" | grep -F 'Developer ID Installer: Python Software Foundation (BMM5U3QVKW)' >/dev/null
        spctl -a -t install "$pkg"
        sudo /usr/sbin/installer -pkg "$pkg" -target /
        export PATH="/Library/Frameworks/Python.framework/Versions/3.15/bin:$PATH"
        rm -f "$pkg"
        rmdir "$work"
    fi
    if [ "$gui" = 1 ] && command -v brew >/dev/null && ! command -v qrencode >/dev/null; then
        if ask "Install optional QR pairing tools using Homebrew?"; then brew install qrencode zbar; fi
    fi
    ;;
  *) echo "Unsupported OS or CPU"; exit 1;;
esac
if [ "$gui" = 1 ]; then
    if ! python3 -I -c 'import tkinter' 2>/dev/null && [ -x /usr/bin/python3 ]; then
        export PATH="/usr/bin:$PATH"
    fi
    python3 -I -c 'import tkinter'
fi
python3 -I deploy.py install "$@"
if [ "$gui" = 1 ]; then exec "$HOME/.local/bin/termchat"; fi
