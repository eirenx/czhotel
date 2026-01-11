# Quick Start Guide

Get the Czech Hotels application running in 5 minutes!

## Prerequisites

- PostgreSQL installed
- Python 3.8+
- The `geocoded_google.tsv` file in the `data/` directory

## Step 1: Setup Database

```bash
# Create database and enable PostGIS
createdb geofabrik
psql -d geofabrik -c "CREATE EXTENSION postgis;"
```

## Step 2: Import Hotel Data

```bash
# Create virtual environment and install dependencies
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Import hotels from TSV file
python3 scripts/import_hotels.py
```

You should see:
```
============================================================
Import completed successfully!
============================================================
Total hotels imported: 1568
Unique cities: 120
Unique regions: 44
============================================================
```

## Step 3: Configure Environment

Create a `.env` file:

```bash
cat > .env << EOF
DB_HOST=localhost
DB_PORT=5432
DB_NAME=geofabrik
DB_USER=your_username
DB_PASSWORD=your_password
EOF
```

## Step 4: Run the Application

```bash
cd src/czechia_hotels
python3 app.py
```

Visit: **http://localhost:8080**

## What You Should See

- Interactive map of Czech Republic
- 1,568 hotel markers
- Blue markers for Prague hotels
- Red markers for other cities
- Click markers to see hotel details and TripAdvisor links

## Quick Commands

```bash
# Import hotels
python3 scripts/import_hotels.py

# Run application
cd src/czechia_hotels && python3 app.py

# Check hotel count
psql -d geofabrik -c "SELECT COUNT(*) FROM hotels;"

# View top cities
psql -d geofabrik -c "
  SELECT city, COUNT(*) as hotels
  FROM hotels
  WHERE city IS NOT NULL
  GROUP BY city
  ORDER BY hotels DESC
  LIMIT 10;
"
```

## Troubleshooting

**Database connection error?**
```bash
# Check PostgreSQL is running
pg_isready

# Test connection
psql -d geofabrik -c "SELECT version();"
```

**No hotels imported?**
```bash
# Check TSV file exists
ls -lh data/geocoded_google.tsv

# Check import errors
python3 scripts/import_hotels.py 2>&1 | grep -i error
```

**Application won't start?**
```bash
# Check dependencies
pip install -r requirements.txt

# Check config
cat .env

# Verify hotels in database
psql -d geofabrik -c "SELECT COUNT(*) FROM hotels;"
```

## Features

- **Map View**: Interactive Folium map with clustered markers
- **Search**: Find hotels by name
- **Statistics**: View hotel counts by city and region
- **Links**: Direct links to TripAdvisor and Google Maps
- **API**: REST endpoints for hotel data

## API Endpoints

```bash
# Get all hotels (with limit)
curl http://localhost:8080/api/hotels?limit=10

# Search by name
curl http://localhost:8080/search?q=Prague

# Get statistics
curl http://localhost:8080/api/stats
```

## Next Steps

1. Explore the map interface
2. Try the search functionality
3. Check out the API endpoints
4. Deploy to production server (see DEPLOYMENT.md)
5. Customize marker colors or add filters

## Data Overview

- **Total Hotels**: 1,568
- **Cities**: 120
- **Regions**: 44
- **Top City**: Prague (865 hotels)
- **Data Source**: TripAdvisor + Google Maps
- **Coordinate Accuracy**: ROOFTOP level

## Deploy to Server

```bash
# Deploy to your nginx server
./deploy.sh

# SSH and import data
ssh otichy@eiren.tech
cd /var/www/czechia-hotels
source venv/bin/activate
python3 scripts/import_hotels.py
sudo systemctl restart czechia-hotels
```

Visit: **http://eiren.tech**

## Need Help?

- Read [IMPORT_GUIDE.md](IMPORT_GUIDE.md) for detailed import instructions
- Check [DEPLOYMENT.md](DEPLOYMENT.md) for server deployment
- See [MIGRATION_SUMMARY.md](MIGRATION_SUMMARY.md) for what changed
- Review [RASPBERRY_PI_SETUP.md](RASPBERRY_PI_SETUP.md) for Pi deployment

## Success!

If you see the map with 1,568 hotels, you're all set! 🎉

The application is now using TripAdvisor hotel data with accurate Google Maps coordinates.
