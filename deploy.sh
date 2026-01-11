#!/bin/bash
# Deployment script for czechia-hotels application
# Syncs files to server and runs deploy_local.sh remotely

set -e  # Exit on error

SERVER="otichy@eiren.tech"
APP_NAME="czechia-hotels"
REMOTE_DIR="/home/otichy/$APP_NAME"

echo "🚀 Deploying $APP_NAME to $SERVER..."

# Create remote directory structure
echo "📁 Creating remote directories..."
ssh $SERVER "mkdir -p $REMOTE_DIR"

# Sync files to server (excluding unnecessary files)
echo "📤 Syncing files..."
rsync -avz --progress \
    --exclude '.git' \
    --exclude '__pycache__' \
    --exclude '*.pyc' \
    --exclude '.env' \
    --exclude 'venv' \
    --exclude 'data' \
    --exclude '.DS_Store' \
    ./ $SERVER:$REMOTE_DIR/


