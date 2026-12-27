#!/usr/bin/env bash
# Crea (o ricrea) l'ambiente Python, il comando `nitido` e la voce di menu.
# Da rilanciare dopo un cambio di versione di Python (3.14 -> 3.15).
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
python3 -m venv --clear --system-site-packages .venv
.venv/bin/pip install -q -r requirements.txt
mkdir -p ~/.local/bin ~/.local/share/applications
cat > ~/.local/bin/nitido <<EOF
#!/usr/bin/env bash
PYTHONPATH="$PWD" exec "$PWD/.venv/bin/python" -m nitido "\$@"
EOF
chmod +x ~/.local/bin/nitido
cat > ~/.local/share/applications/nitido.desktop <<EOF
[Desktop Entry]
Type=Application
Name=Nitido
GenericName=Focus stacking
Comment=Merges shots focused at different distances into one sharp photo
Comment[it]=Unisce scatti con fuoco diverso in un'unica foto nitida
Exec=$HOME/.local/bin/nitido %F
Icon=camera-photo
Categories=Graphics;Photography;
MimeType=image/jpeg;image/tiff;image/png;inode/directory;
EOF
echo "Fatto: comando «nitido» e voce di menu pronti. / Done: command and menu entry ready."
