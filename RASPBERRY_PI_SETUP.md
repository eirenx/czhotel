# PostgreSQL and PostGIS Installation on Raspberry Pi

This guide covers installing PostgreSQL and PostGIS on Raspberry Pi OS (Debian-based).

## Prerequisites

- Raspberry Pi (3, 4, or 5 recommended for better performance)
- Raspberry Pi OS (64-bit recommended for better performance)
- SSH access or direct terminal access
- Sudo privileges

## Step 1: Update System

```bash
sudo apt update
sudo apt upgrade -y
```

## Step 2: Install PostgreSQL

```bash
# Install PostgreSQL and contrib package
sudo apt install postgresql postgresql-contrib -y

# Check PostgreSQL version
psql --version
```

PostgreSQL will automatically start after installation.

## Step 3: Install PostGIS

```bash
# Install PostGIS extension
sudo apt install postgis postgresql-postgis -y

# Verify PostGIS installation
dpkg -l | grep postgis
```

## Step 4: Configure PostgreSQL

### Set PostgreSQL Password

```bash
# Switch to postgres user
sudo -u postgres psql

# In PostgreSQL prompt, set password for postgres user
ALTER USER postgres PASSWORD 'your_secure_password';

# Exit PostgreSQL
\q
```

### Create Application User and Database

```bash
# Switch to postgres user
sudo -u postgres psql

# Create user
CREATE USER otichy WITH PASSWORD 'your_password';

# Create database
CREATE DATABASE geofabrik OWNER otichy;

# Grant privileges
GRANT ALL PRIVILEGES ON DATABASE geofabrik TO otichy;

# Connect to the database
\c geofabrik

# Enable PostGIS extension
CREATE EXTENSION postgis;

# Enable hstore extension (needed for OSM data)
CREATE EXTENSION hstore;

# Verify extensions
\dx

# Exit
\q
```

## Step 5: Configure PostgreSQL for Remote Access (Optional)

If you want to access PostgreSQL from other machines:

### Edit postgresql.conf

```bash
sudo nano /etc/postgresql/*/main/postgresql.conf
```

Find and change:
```conf
# Change this line:
#listen_addresses = 'localhost'

# To this:
listen_addresses = '*'
```

### Edit pg_hba.conf

```bash
sudo nano /etc/postgresql/*/main/pg_hba.conf
```

Add this line at the end:
```conf
# Allow connections from any IP (for development only!)
host    all             all             0.0.0.0/0               md5

# Or for specific network (more secure):
host    all             all             192.168.1.0/24          md5
```

### Restart PostgreSQL

```bash
sudo systemctl restart postgresql
```

## Step 6: Install osm2pgsql

```bash
# Install osm2pgsql for importing OSM data
sudo apt install osm2pgsql -y

# Verify installation
osm2pgsql --version
```

## Step 7: Performance Tuning for Raspberry Pi

PostgreSQL default settings are conservative. Optimize for Raspberry Pi:

```bash
sudo nano /etc/postgresql/*/main/postgresql.conf
```

Recommended settings for Raspberry Pi 4 (4GB RAM):

```conf
# Memory Settings
shared_buffers = 512MB              # 25% of RAM
effective_cache_size = 2GB          # 50-75% of RAM
maintenance_work_mem = 256MB        # For large imports
work_mem = 32MB                     # Per query operation

# Checkpoint Settings (important for SD card lifespan)
checkpoint_completion_target = 0.9
wal_buffers = 16MB
max_wal_size = 2GB
min_wal_size = 512MB

# Query Planning
random_page_cost = 1.1              # Assuming decent SD card/SSD
effective_io_concurrency = 200      # For SSD

# Logging (optional, for debugging)
logging_collector = on
log_directory = 'log'
log_filename = 'postgresql-%Y-%m-%d_%H%M%S.log'
log_rotation_age = 1d
log_rotation_size = 100MB
```

For Raspberry Pi 3 or models with 1-2GB RAM, use more conservative settings:

```conf
shared_buffers = 256MB
effective_cache_size = 768MB
maintenance_work_mem = 128MB
work_mem = 16MB
```

Restart PostgreSQL after changes:

```bash
sudo systemctl restart postgresql
```

## Step 8: Import OSM Data

### Transfer OSM Data to Raspberry Pi

```bash
# From your local machine
scp data/czech-republic-251125.osm.pbf otichy@raspberry-pi:~/
```

### Import with osm2pgsql

```bash
# SSH to Raspberry Pi
ssh otichy@raspberry-pi

# Import OSM data (this will take time on Raspberry Pi)
osm2pgsql -d geofabrik -U otichy -H localhost \
  --hstore \
  --create \
  --slim \
  -C 1024 \
  ~/czech-republic-251125.osm.pbf
```

**Note:** Import will be slower on Raspberry Pi. For Czech Republic (~500MB file):
- Raspberry Pi 3: 2-4 hours
- Raspberry Pi 4: 1-2 hours
- Raspberry Pi 5: 30-60 minutes

### Monitor Import Progress

```bash
# In another terminal, watch the progress
watch -n 5 'psql -d geofabrik -U otichy -c "SELECT COUNT(*) FROM planet_osm_point;"'
```

## Step 9: Verify Installation

```bash
# Check PostgreSQL status
sudo systemctl status postgresql

# Connect to database
psql -d geofabrik -U otichy

# Check PostGIS version
SELECT PostGIS_version();

# Check data import
SELECT COUNT(*) FROM planet_osm_point WHERE tourism IN ('hotel', 'motel', 'hostel', 'guest_house');

# Exit
\q
```

## Step 10: Install Python Dependencies

```bash
# Install Python and pip
sudo apt install python3 python3-pip python3-venv -y

# Install PostgreSQL development files (needed for psycopg2)
sudo apt install libpq-dev python3-dev -y
```

## Performance Tips for Raspberry Pi

### 1. Use SSD Instead of SD Card

For better I/O performance, use an external SSD:

```bash
# Check current storage
df -h

# If using external SSD, move PostgreSQL data directory
sudo systemctl stop postgresql
sudo rsync -av /var/lib/postgresql /media/ssd/
sudo nano /etc/postgresql/*/main/postgresql.conf
# Change data_directory to /media/ssd/postgresql/*/main
sudo systemctl start postgresql
```

### 2. Reduce Logging

```bash
sudo nano /etc/postgresql/*/main/postgresql.conf
```

```conf
log_statement = 'none'
log_duration = off
```

### 3. Use Connection Pooling

For the application, consider using pgBouncer:

```bash
sudo apt install pgbouncer -y
```

### 4. Regular Maintenance

Create a maintenance script:

```bash
nano ~/pg_maintenance.sh
```

```bash
#!/bin/bash
# PostgreSQL maintenance script

echo "Running VACUUM ANALYZE..."
psql -d geofabrik -U otichy -c "VACUUM ANALYZE;"

echo "Reindexing database..."
psql -d geofabrik -U otichy -c "REINDEX DATABASE geofabrik;"

echo "Done!"
```

```bash
chmod +x ~/pg_maintenance.sh

# Add to crontab (run weekly)
crontab -e
# Add: 0 2 * * 0 /home/otichy/pg_maintenance.sh
```

## Troubleshooting

### Issue: Out of Memory During Import

Reduce the cache size:

```bash
osm2pgsql -d geofabrik -U otichy -H localhost \
  --hstore \
  --create \
  --slim \
  -C 512 \
  ~/czech-republic-251125.osm.pbf
```

### Issue: Import Takes Too Long

Import on a more powerful machine, then backup and restore:

```bash
# On powerful machine after import
pg_dump geofabrik -U otichy > geofabrik.sql

# Transfer to Raspberry Pi
scp geofabrik.sql otichy@raspberry-pi:~/

# On Raspberry Pi
psql -d geofabrik -U otichy < geofabrik.sql
```

### Issue: PostgreSQL Won't Start

Check logs:

```bash
sudo journalctl -u postgresql -n 50
```

### Issue: Connection Refused

Check if PostgreSQL is listening:

```bash
sudo netstat -tlnp | grep postgres
```

Check firewall:

```bash
sudo ufw status
# If needed:
sudo ufw allow 5432/tcp
```

## Monitoring PostgreSQL on Raspberry Pi

### Check Database Size

```bash
psql -d geofabrik -U otichy -c "SELECT pg_size_pretty(pg_database_size('geofabrik'));"
```

### Check Active Connections

```bash
psql -d geofabrik -U otichy -c "SELECT count(*) FROM pg_stat_activity;"
```

### Monitor Temperature (Important for Raspberry Pi!)

```bash
# Install monitoring tools
sudo apt install lm-sensors -y

# Check temperature
vcgencmd measure_temp

# Monitor continuously
watch -n 1 vcgencmd measure_temp
```

Consider adding a heatsink or fan if temperature exceeds 70°C during database operations.

## Backup Strategy

### Automated Backup Script

```bash
nano ~/backup_postgres.sh
```

```bash
#!/bin/bash
BACKUP_DIR="/home/otichy/backups"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
mkdir -p $BACKUP_DIR

# Backup database
pg_dump geofabrik -U otichy | gzip > $BACKUP_DIR/geofabrik_$TIMESTAMP.sql.gz

# Keep only last 7 backups
cd $BACKUP_DIR
ls -t geofabrik_*.sql.gz | tail -n +8 | xargs rm -f

echo "Backup completed: geofabrik_$TIMESTAMP.sql.gz"
```

```bash
chmod +x ~/backup_postgres.sh

# Schedule daily backups
crontab -e
# Add: 0 3 * * * /home/otichy/backup_postgres.sh
```

## Resources

- PostgreSQL Documentation: https://www.postgresql.org/docs/
- PostGIS Documentation: https://postgis.net/documentation/
- osm2pgsql Documentation: https://osm2pgsql.org/doc/
- Raspberry Pi Forums: https://forums.raspberrypi.com/
