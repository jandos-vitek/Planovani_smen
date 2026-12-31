#!/bin/bash
set -e
cd "$HOME/Planovani_smen"

sudo apt-get update
sudo apt-get install -y python3-venv nginx
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt

if [ ! -f backend/.env ]; then
    read -r -s -p "Nové heslo k ovládání (písmena bez diakritiky a číslice): " PASSWORD
    echo "CONTROL_PASSWORD=$PASSWORD" > backend/.env
    chmod 600 backend/.env
fi

sed "s/UZIVATEL/$USER/g" deploy/planovani-smen.service | sudo tee /etc/systemd/system/planovani-smen.service > /dev/null
sudo mkdir -p /var/www/planovani-smen
sudo cp -r build-raspberry/. /var/www/planovani-smen/
sudo cp deploy/nginx-local.conf /etc/nginx/sites-enabled/planovani-smen

sudo systemctl daemon-reload
sudo systemctl enable planovani-smen nginx
sudo systemctl restart planovani-smen nginx
echo "Hotovo, aplikace běží na portu 8080."
