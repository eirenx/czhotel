# Hotel Data Import Guide

This guide explains how to import the TripAdvisor hotel data from the `geocoded_google.tsv` file into your PostgreSQL database.

## Overview

The application now uses TripAdvisor hotel data instead of OpenStreetMap data. The data includes:
- Hotel names
- Cities and regions
- Geocoded coordinates (latitude/longitude)
- Full addresses from Google Places API
- TripAdvisor URLs

## Quick Start

### Method 1: Using Python Script (Recommended)

```bash
# Run the import script
python3 scripts/import_hotels.py
```

This will:
1. Drop the existing `hotels` table (if it exists)
2. Create a new `hotels` table with proper schema
3. Import all hotels from `data/geocoded_google.tsv`
4. Create indexes for optimal query performance
5. Display import statistics

### Method 2: Using SQL Script

```bash
# Run the SQL script
psql -d geofabrik -U otichy -f scripts/import_geocoded_hotels.sql
```

**Note:** You need to update the file path in the SQL script to match your system.

## What Changed

### Database Schema

The new `hotels` table has the following structure:

```sql
CREATE TABLE hotels (
    id SERIAL PRIMARY KEY,                  -- Auto-incrementing ID
    url TEXT UNIQUE NOT NULL,               -- TripAdvisor URL (primary key)
    hotel_name TEXT,                        -- Hotel name
    city TEXT,                              -- City name
    region TEXT,                            -- Region/district
    query TEXT,                             -- Original geocoding query
    lat DOUBLE PRECISION,                   -- Latitude
    lon DOUBLE PRECISION,                   -- Longitude
    formatted_address TEXT,                 -- Full address from Google
    place_id TEXT,                          -- Google Place ID
    location_type TEXT,                     -- Geocoding accuracy
    partial_match TEXT,                     -- Geocoding match quality
    types TEXT,                             -- Google place types
    status TEXT,                            -- Geocoding status
    error_message TEXT,                     -- Error message if any
    source TEXT,                            -- Data source (google/osm)
    geometry GEOMETRY(Point, 4326),         -- PostGIS geometry
    created_at TIMESTAMP DEFAULT NOW()      -- Import timestamp
);
```

### Application Changes

1. **models.py**: Updated to query from the `hotels` table instead of OSM tables
2. **app.py**: Updated map markers to show TripAdvisor links and new data fields
3. **templates**: Updated to display city, region, and address information

## Verify Import

After importing, verify the data:

```bash
# Check total hotels
psql -d geofabrik -U otichy -c "SELECT COUNT(*) FROM hotels;"

# Check top cities
psql -d geofabrik -U otichy -c "
    SELECT city, COUNT(*) as count
    FROM hotels
    WHERE city IS NOT NULL
    GROUP BY city
    ORDER BY count DESC
    LIMIT 10;
"

# Check sample data
psql -d geofabrik -U otichy -c "
    SELECT id, hotel_name, city, region, lat, lon
    FROM hotels
    LIMIT 5;
"
```

## Run the Application

After importing the data, start the web application:

```bash
cd src/czechia_hotels
python3 app.py
```

Visit http://localhost:8080 to see the map with your hotels!

## Data Statistics

The geocoded_google.tsv file contains hotels from across Czech Republic, primarily from:
- Prague (Bohemia)
- Brno (Moravia)
- And other major cities

Each hotel includes:
- Accurate geocoded coordinates from Google Maps
- Full formatted addresses
- TripAdvisor review page URLs
- City and region information

## Troubleshooting

### Import Script Fails

**Error: TSV file not found**
```bash
# Make sure the file exists
ls -la data/geocoded_google.tsv
```

**Error: Database connection failed**
```bash
# Check your .env file
cat .env

# Test PostgreSQL connection
psql -d geofabrik -U otichy -c "SELECT version();"
```

### No Hotels Showing on Map

```bash
# Check if hotels were imported
psql -d geofabrik -U otichy -c "SELECT COUNT(*) FROM hotels WHERE lat IS NOT NULL;"

# Check for any NULL coordinates
psql -d geofabrik -U otichy -c "
    SELECT COUNT(*) as null_coords
    FROM hotels
    WHERE lat IS NULL OR lon IS NULL;
"
```

### Slow Queries

If queries are slow, rebuild indexes:

```bash
psql -d geofabrik -U otichy << EOF
REINDEX TABLE hotels;
VACUUM ANALYZE hotels;
EOF
```

## Updating Data

To update the hotel data:

1. Replace `data/geocoded_google.tsv` with new data
2. Re-run the import script:
   ```bash
   python3 scripts/import_hotels.py
   ```

The script will drop the old table and reimport all data.

## Database Backup

Before importing or making changes, backup your database:

```bash
# Backup entire database
pg_dump geofabrik -U otichy > backup_$(date +%Y%m%d).sql

# Backup only hotels table
pg_dump geofabrik -U otichy -t hotels > hotels_backup_$(date +%Y%m%d).sql
```

## Deployment

When deploying to your server, run the import script on the server:

```bash
# SSH to server
ssh otichy@eiren.tech

# Navigate to project directory
cd /var/www/czechia-hotels

# Run import
source venv/bin/activate
python3 scripts/import_hotels.py

# Restart application
sudo systemctl restart czechia-hotels
```

## API Endpoints

The application provides these API endpoints:

- `GET /api/hotels` - Get all hotels (with limit parameter)
- `GET /api/hotels/bbox` - Get hotels in bounding box
- `GET /api/stats` - Get hotel statistics
- `GET /search?q=name` - Search hotels by name

Example:
```bash
curl http://localhost:8080/api/hotels?limit=10
curl http://localhost:8080/api/stats
```

## Data Source

The hotel data comes from TripAdvisor and has been geocoded using the Google Places API. Each hotel entry includes:
- Original TripAdvisor URL for reviews and details
- Precise Google Maps coordinates
- Verified addresses
- City and region classifications

This provides more accurate and detailed hotel information compared to OpenStreetMap data.
