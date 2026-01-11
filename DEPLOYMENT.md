# Deployment Guide for Czech Hotels Application

This guide explains how to deploy the Czech Republic Hotels application to your nginx server at eiren.tech.

## Prerequisites

- SSH access to `otichy@eiren.tech` with key-based authentication
- PostgreSQL installed on the server
- Nginx installed on the server
- Python 3.8+ installed on the server
- PostGIS extension available in PostgreSQL

## Pre-Deployment Steps

### 1. Setup Database on Server

SSH into your server and create the database:

```bash
ssh otichy@eiren.tech
sudo -u postgres psql
```

In PostgreSQL:
```sql
CREATE DATABASE geofabrik;
\c geofabrik
CREATE EXTENSION postgis;
CREATE EXTENSION hstore;
\q
```

### 2. Import OSM Data on Server

Transfer and import the OSM data:

```bash
# Transfer the OSM data file
scp data/czech-republic-251125.osm.pbf otichy@eiren.tech:~/

# SSH to server and import
ssh otichy@eiren.tech
osm2pgsql -d geofabrik -U otichy -H localhost -P 5432 --hstore ~/czech-republic-251125.osm.pbf
```

### 3. Create Log Directory

```bash
ssh otichy@eiren.tech 'sudo mkdir -p /var/log/czechia-hotels && sudo chown otichy:otichy /var/log/czechia-hotels'
```

## Deployment

### 1. Make Deploy Script Executable

```bash
chmod +x deploy.sh
```

### 2. Run Deployment

```bash
./deploy.sh
```

The script will:
- Create remote directories
- Sync application files to the server
- Create a `.env` file (if it doesn't exist)
- Setup Python virtual environment
- Install dependencies including Gunicorn
- Configure systemd service
- Configure nginx
- Start the application

### 3. Update Environment Variables

After first deployment, update the `.env` file on the server:

```bash
ssh otichy@eiren.tech
nano /var/www/czechia-hotels/.env
```

Update with correct database credentials:
```env
DB_HOST=localhost
DB_PORT=5432
DB_NAME=geofabrik
DB_USER=otichy
DB_PASSWORD=your_actual_password
```

Then restart the service:
```bash
sudo systemctl restart czechia-hotels
```

## Verify Deployment

### Check Application Status

```bash
ssh otichy@eiren.tech 'sudo systemctl status czechia-hotels'
```

### View Application Logs

```bash
ssh otichy@eiren.tech 'sudo journalctl -u czechia-hotels -f'
```

### View Error Logs

```bash
ssh otichy@eiren.tech 'tail -f /var/log/czechia-hotels/error.log'
```

### Test the Application

Open your browser and navigate to:
- http://eiren.tech

## Useful Commands

### Restart Application
```bash
ssh otichy@eiren.tech 'sudo systemctl restart czechia-hotels'
```

### Stop Application
```bash
ssh otichy@eiren.tech 'sudo systemctl stop czechia-hotels'
```

### Start Application
```bash
ssh otichy@eiren.tech 'sudo systemctl start czechia-hotels'
```

### Reload Nginx
```bash
ssh otichy@eiren.tech 'sudo systemctl reload nginx'
```

### Check Nginx Configuration
```bash
ssh otichy@eiren.tech 'sudo nginx -t'
```

## Re-Deployment

To deploy updates:

```bash
./deploy.sh
```

The script will sync changes and restart the application automatically.

## Optional: Enable HTTPS with Let's Encrypt

### Install Certbot

```bash
ssh otichy@eiren.tech
sudo apt update
sudo apt install certbot python3-certbot-nginx
```

### Obtain SSL Certificate

```bash
sudo certbot --nginx -d eiren.tech -d www.eiren.tech
```

Certbot will automatically configure nginx for HTTPS. Follow the prompts to complete the setup.

### Auto-renewal

Certbot automatically sets up a cron job for certificate renewal. Test it with:

```bash
sudo certbot renew --dry-run
```

## Troubleshooting

### Application Won't Start

1. Check logs:
   ```bash
   ssh otichy@eiren.tech 'sudo journalctl -u czechia-hotels -n 50'
   ```

2. Check database connection:
   ```bash
   ssh otichy@eiren.tech 'cd /var/www/czechia-hotels && source venv/bin/activate && python -c "from src.czechia_hotels.models import HotelRepository; print(HotelRepository().get_hotel_statistics())"'
   ```

3. Check if port 8080 is listening:
   ```bash
   ssh otichy@eiren.tech 'sudo netstat -tlnp | grep 8080'
   ```

### Nginx Errors

1. Check nginx error log:
   ```bash
   ssh otichy@eiren.tech 'sudo tail -f /var/log/nginx/czechia-hotels-error.log'
   ```

2. Test nginx configuration:
   ```bash
   ssh otichy@eiren.tech 'sudo nginx -t'
   ```

### Database Connection Issues

1. Verify PostgreSQL is running:
   ```bash
   ssh otichy@eiren.tech 'sudo systemctl status postgresql'
   ```

2. Test database connection:
   ```bash
   ssh otichy@eiren.tech 'psql -d geofabrik -U otichy -c "SELECT COUNT(*) FROM planet_osm_point WHERE tourism IN (\\'hotel\\', \\'motel\\', \\'hostel\\', \\'guest_house\\');"'
   ```

### Permission Issues

Ensure correct ownership:
```bash
ssh otichy@eiren.tech 'sudo chown -R otichy:otichy /var/www/czechia-hotels /var/log/czechia-hotels'
```

## File Structure on Server

```
/var/www/czechia-hotels/
├── .env                          # Environment variables
├── deployment/                   # Deployment configs
├── src/                         # Application source
│   └── czechia_hotels/
│       ├── app.py
│       ├── models.py
│       ├── templates/
│       └── static/
├── venv/                        # Python virtual environment
└── requirements.txt

/etc/systemd/system/
└── czechia-hotels.service       # Systemd service file

/etc/nginx/sites-available/
└── czechia-hotels.conf          # Nginx configuration

/var/log/czechia-hotels/
├── access.log                   # Gunicorn access log
└── error.log                    # Gunicorn error log
```

## Monitoring

### Setup Log Rotation

Create `/etc/logrotate.d/czechia-hotels`:

```bash
ssh otichy@eiren.tech 'sudo tee /etc/logrotate.d/czechia-hotels' << 'EOF'
/var/log/czechia-hotels/*.log {
    daily
    missingok
    rotate 14
    compress
    delaycompress
    notifempty
    create 0640 otichy otichy
    sharedscripts
    postrotate
        systemctl reload czechia-hotels > /dev/null 2>&1 || true
    endscript
}
EOF
```

### Monitor Resource Usage

```bash
ssh otichy@eiren.tech 'htop'
```

## Backup

### Backup Database

```bash
ssh otichy@eiren.tech 'pg_dump geofabrik -U otichy > ~/czechia-hotels-backup-$(date +%Y%m%d).sql'
```

### Backup Application

```bash
rsync -avz otichy@eiren.tech:/var/www/czechia-hotels/ ./backup/
```
