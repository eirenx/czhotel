#!/bin/bash
# Local deployment script - run this directly on the Raspberry Pi
# Usage: ./deploy_local.sh

set -e  # Exit on error

APP_NAME="czechia-hotels"
APP_DIR="/home/otichy/$APP_NAME"

echo "🚀 Deploying $APP_NAME locally..."

# Check if we're in the right directory
if [ ! -f "$APP_DIR/pyproject.toml" ]; then
    echo "❌ Error: pyproject.toml not found in $APP_DIR"
    echo "   Make sure the app files are synced to $APP_DIR first"
    exit 1
fi

cd $APP_DIR

# Create .env file if it doesn't exist
echo "⚙️  Checking .env file..."
if [ ! -f .env ]; then
    cat > .env << 'EOF'
DB_HOST=localhost
DB_PORT=5433
DB_NAME=geofabrik
DB_USER=otichy
DB_PASSWORD=
EOF
    echo "⚠️  Created .env file - please update it with correct credentials"
fi

# Install dependencies with Poetry
echo "🐍 Installing dependencies with Poetry..."
~/.local/bin/poetry install --only main

# Copy systemd service file
echo "🔧 Setting up systemd service..."
sudo tee /etc/systemd/system/$APP_NAME.service > /dev/null << 'EOF'
[Unit]
Description=Czechia Hotels Flask Application
After=network.target postgresql.service

[Service]
User=otichy
Group=otichy
WorkingDirectory=/home/otichy/czechia-hotels
EnvironmentFile=/home/otichy/czechia-hotels/.env
Environment="LANG=en_GB.UTF-8"
Environment="LC_ALL=en_GB.UTF-8"
Environment="PYTHONIOENCODING=utf-8"
ExecStart=/home/otichy/.local/bin/poetry run gunicorn --workers 3 --bind 127.0.0.1:8080 --chdir /home/otichy/czechia-hotels/src/czechia_hotels app:app
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

# Copy nginx configuration
echo "🌐 Setting up nginx configuration..."
sudo tee /etc/nginx/sites-available/$APP_NAME > /dev/null << 'EOF'
server {
    listen 80;
    server_name gis.eiren.tech;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300s;
        proxy_connect_timeout 75s;
    }

    location /static {
        alias /home/otichy/czechia-hotels/src/czechia_hotels/static;
        expires 30d;
    }

    gzip on;
    gzip_types text/plain text/css application/json application/javascript text/xml application/xml;
}
EOF

# Enable nginx site
echo "🔗 Enabling nginx site..."
sudo ln -sf /etc/nginx/sites-available/$APP_NAME /etc/nginx/sites-enabled/$APP_NAME

# Test nginx configuration
echo "✅ Testing nginx configuration..."
sudo nginx -t

# Reload systemd and start service
echo "🔄 Starting application service..."
sudo systemctl daemon-reload
sudo systemctl enable $APP_NAME
sudo systemctl restart $APP_NAME

# Reload nginx
echo "🔄 Reloading nginx..."
sudo systemctl reload nginx

# Wait a moment for service to start
sleep 2

# Check service status
echo "📊 Checking service status..."
sudo systemctl status $APP_NAME --no-pager || true

echo ""
echo "✅ Deployment complete!"
echo ""
echo "🌐 Your application should be accessible at: http://gis.eiren.tech"
echo ""
echo "📝 Useful commands:"
echo "  View logs:    sudo journalctl -u $APP_NAME -f"
echo "  Restart app:  sudo systemctl restart $APP_NAME"
echo "  Stop app:     sudo systemctl stop $APP_NAME"
echo "  App status:   sudo systemctl status $APP_NAME"
