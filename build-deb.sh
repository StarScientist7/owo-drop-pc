#!/usr/bin/env bash
# Builds dist/owo-drop-pc_<ver>_all.deb: the app + a private copy of pywebview (pure Python), using the system's GTK WebKit.
set -euo pipefail
cd "$(dirname "$0")"
VER=$(python3 -c 'import sys; sys.path.insert(0,"owodrop"); import core; print(core.VERSION)')
SP=${SP:-$HOME/.local/lib/python3.12/site-packages}
R=build/deb; rm -rf build; mkdir -p "$R/DEBIAN" "$R/usr/bin" "$R/usr/share/owo-drop-pc/vendor" "$R/usr/share/applications" "$R/usr/share/icons/hicolor/scalable/apps" "$R/usr/share/icons/hicolor/256x256/apps" "$R/usr/share/doc/owo-drop-pc" dist
rsync -a --exclude __pycache__ owodrop/ "$R/usr/share/owo-drop-pc/owodrop/"
rsync -a --exclude __pycache__ --exclude '/webview/lib/' --exclude 'platforms/android' --exclude 'platforms/cocoa.py' --exclude 'platforms/winforms.py' --exclude 'platforms/edgechromium.py' --exclude 'platforms/mshtml.py' --exclude 'platforms/win32.py' --exclude 'platforms/cef.py' "$SP/webview" "$R/usr/share/owo-drop-pc/vendor/"
cp -a "$SP/bottle.py" "$SP/typing_extensions.py" "$R/usr/share/owo-drop-pc/vendor/"; rsync -a --exclude __pycache__ "$SP/proxy_tools" "$R/usr/share/owo-drop-pc/vendor/"
{ echo "OWO DROP for PC bundles these libraries:"; for d in pywebview bottle proxy_tools typing_extensions; do m=$(ls -d "$SP"/$d-*.dist-info); echo; echo "== $d"; grep -E '^(Name|Version|License|Home-page|Project-URL)' "$m/METADATA" | head -6; done; echo; echo "== pywebview license"; cat "$SP"/pywebview-*.dist-info/licenses/* 2>/dev/null; echo; echo "== Fredoka font"; cat owodrop/ui/OFL.txt; } > "$R/usr/share/doc/owo-drop-pc/copyright"
cat > "$R/usr/bin/owo-drop-pc" <<'SH'
#!/bin/sh
PYTHONPATH=/usr/share/owo-drop-pc/vendor${PYTHONPATH:+:$PYTHONPATH} exec python3 /usr/share/owo-drop-pc/owodrop/app.py "$@"
SH
chmod 755 "$R/usr/bin/owo-drop-pc"
cp owodrop/ui/icon.svg "$R/usr/share/icons/hicolor/scalable/apps/owo-drop-pc.svg"; cp owodrop/ui/icon.png "$R/usr/share/icons/hicolor/256x256/apps/owo-drop-pc.png"
cat > "$R/usr/share/applications/owo-drop-pc.desktop" <<'D'
[Desktop Entry]
Type=Application
Name=OWO DROP
GenericName=Send files to your phone
Comment=Send files between this computer and phones on the same Wi-Fi. No cables, no data.
Exec=owo-drop-pc
Icon=owo-drop-pc
Terminal=false
Categories=Network;FileTransfer;Utility;
Keywords=send;share;files;phone;android;wifi;transfer;
StartupWMClass=owo-drop-pc
D
cat > "$R/DEBIAN/control" <<C
Package: owo-drop-pc
Version: $VER
Architecture: all
Maintainer: StarScientist7 <https://github.com/StarScientist7>
Section: net
Priority: optional
Depends: python3 (>= 3.8), python3-gi, python3-gi-cairo, gir1.2-gtk-3.0, gir1.2-webkit2-4.1 | gir1.2-webkit2-4.0, python3-qrcode
Recommends: network-manager
Homepage: https://starscientist7.github.io/owo/drop/
Description: OWO DROP for PC: send files to phones on the same Wi-Fi
 Your phone shows up by itself when OWO DROP is open on it. Drag files onto it
 to send; files from the phone land in Downloads/OWO DROP. Nothing lands
 without your yes. Works with the OWO DROP Android app.
C
cat > "$R/DEBIAN/postinst" <<'P'
#!/bin/sh
set -e
# let phones on local networks (never the internet) reach OWO DROP: hellos on 48080/udp, files on 48081/tcp
if [ "$1" = configure ] && command -v ufw >/dev/null 2>&1; then
  for n in 192.168.0.0/16 10.0.0.0/8 172.16.0.0/12; do
    ufw allow proto udp from $n to any port 48080 comment "OWO DROP" >/dev/null 2>&1 || true
    ufw allow proto tcp from $n to any port 48081 comment "OWO DROP" >/dev/null 2>&1 || true
  done
fi
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q -f /usr/share/icons/hicolor || true
exit 0
P
cat > "$R/DEBIAN/postrm" <<'P'
#!/bin/sh
set -e
if { [ "$1" = remove ] || [ "$1" = purge ]; } && command -v ufw >/dev/null 2>&1; then
  for n in 192.168.0.0/16 10.0.0.0/8 172.16.0.0/12; do
    ufw delete allow proto udp from $n to any port 48080 >/dev/null 2>&1 || true
    ufw delete allow proto tcp from $n to any port 48081 >/dev/null 2>&1 || true
  done
fi
exit 0
P
chmod 755 "$R/DEBIAN/postinst" "$R/DEBIAN/postrm"
find "$R/usr/share" -type d -exec chmod 755 {} +; find "$R/usr/share" -type f -exec chmod 644 {} +
dpkg-deb --root-owner-group -Zxz --build "$R" "dist/owo-drop-pc_${VER}_all.deb" >/dev/null
cp "dist/owo-drop-pc_${VER}_all.deb" dist/owo-drop-pc.deb
ls -la dist/
