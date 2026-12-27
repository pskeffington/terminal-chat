#!/bin/sh
set -eu
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:$PATH"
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
    if ! [ -x /usr/sbin/sshd ] && ! [ -x /usr/bin/sshd ] && [ -t 0 ]; then
        if ask "Install OpenSSH server? The OS package may start SSH for all existing users."; then
            if command -v apt-get >/dev/null; then sudo apt-get install openssh-server
            else sudo pacman -S --needed openssh; fi
        fi
    fi
    ;;
  Darwin:arm64)
    if ! python3 -c 'import tkinter,sys;sys.exit(sys.version_info<(3,9))' 2>/dev/null; then
        if ! command -v brew >/dev/null; then
            echo "Install a signed Python 3 universal2 installer from python.org, then reopen."
            open https://www.python.org/downloads/macos/
            exit 1
        fi
        ask "Install Homebrew Python, Tk and QR tools?" || exit 1
        brew install python python-tk qrencode zbar
    fi
    ;;
  *) echo "Unsupported OS or CPU"; exit 1;;
esac
python3 -I deploy.py install "$@"
if [ "$gui" = 1 ]; then exec "$HOME/.local/bin/termchat"; fi
