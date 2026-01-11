# Czech Republic Hotels - PostGIS Web Application

A Flask web application that displays hotels, motels, hostels, and guest houses across the Czech Republic using OpenStreetMap data stored in PostGIS.

## Features

- **Interactive Map**: View all hotels on an interactive Folium map
- **Search Functionality**: Search for hotels by name
- **Statistics Dashboard**: View statistics about hotels in the database
- **RESTful API**: JSON API endpoints for programmatic access
- **PostGIS Integration**: Efficient spatial queries using PostgreSQL/PostGIS

## Prerequisites

- Python 3.9+
- PostgreSQL 15+ with PostGIS extension
- Poetry (Python package manager)
- osm2pgsql (for importing OpenStreetMap data)

## Installation

### 1. Install System Dependencies

```bash
# Install PostgreSQL and PostGIS
brew install postgresql@15 postgis

# Install osm2pgsql
brew install osm2pgsql
```

### 2. Set Up Database

```bash
# Start PostgreSQL
brew services start postgresql@15

# Create database
createdb geofabrik

# Enable PostGIS extension
psql geofabrik -c "CREATE EXTENSION postgis;"
psql geofabrik -c "CREATE EXTENSION postgis_topology;"
```

### 3. Clone and Set Up Project

```bash
cd /Users/otichy/czechia-hotels-postgis

# Install Python dependencies
poetry install

# Configure environment
cp .env.example .env
# Edit .env with your database credentials
```

### 4. Import OpenStreetMap Data

```bash
# Activate poetry environment
poetry shell

# Run the import script (this will download ~100MB and take several minutes)
python src/czechia_hotels/import_osm.py
```

The import script will:
1. Download Czech Republic OSM data from Geofabrik
2. Import it into PostGIS using osm2pgsql
3. Verify the import by counting hotels

## Usage

### Start the Flask Application

```bash
poetry shell
python src/czechia_hotels/app.py
```

The application will be available at: http://localhost:5000

### Web Interface

- **Home (/)**: Interactive map showing all hotels
- **/search**: Search hotels by name
- **/api/hotels**: JSON API endpoint for all hotels
- **/api/hotels/bbox**: Get hotels within a bounding box
- **/api/stats**: Get database statistics

### API Examples

```bash
# Get all hotels (limit 100)
curl "http://localhost:5000/api/hotels?limit=100"

# Search for hotels
curl "http://localhost:5000/api/hotels?search=Hilton"

# Get hotels in bounding box
curl "http://localhost:5000/api/hotels/bbox?min_lat=50.0&min_lon=14.0&max_lat=50.2&max_lon=14.5"

# Get statistics
curl "http://localhost:5000/api/stats"
```

## Project Structure

```
czechia-hotels-postgis/
├── src/
│   └── czechia_hotels/
│       ├── __init__.py
│       ├── config.py          # Database configuration
│       ├── models.py           # Database queries and models
│       ├── import_osm.py       # OSM data import script
│       ├── app.py              # Flask application
│       └── templates/          # HTML templates
│           ├── base.html
│           ├── index.html
│           ├── search.html
│           └── error.html
├── data/                       # OSM data files (created by import)
├── .env                        # Environment configuration
├── .env.example               # Example environment file
├── pyproject.toml             # Poetry dependencies
└── README.md                  # This file
```

## Database Schema

The application uses tables created by osm2pgsql:

- **planet_osm_point**: Point features (hotels as points)
- **planet_osm_polygon**: Polygon features (hotel buildings)

Key columns:
- `osm_id`: OpenStreetMap ID
- `name`: Hotel name
- `tourism`: Type (hotel, motel, hostel, guest_house)
- `tags`: hstore column with all OSM tags
- `way`: PostGIS geometry column

## Configuration

Edit `.env` file to configure database connection:

```env
DB_HOST=localhost
DB_PORT=5432
DB_NAME=geofabrik
DB_USER=your_username
DB_PASSWORD=your_password
```

## Troubleshooting

### PostgreSQL won't start

If you encounter shared memory errors:

```bash
# Increase shared memory limits
sudo sysctl -w kern.sysv.shmmax=16777216
sudo sysctl -w kern.sysv.shmall=4096
```

### No hotels showing on map

1. Verify data was imported:
   ```bash
   psql geofabrik -c "SELECT COUNT(*) FROM planet_osm_point WHERE tags->'tourism' = 'hotel';"
   ```

2. Re-run the import script:
   ```bash
   python src/czechia_hotels/import_osm.py
   ```

### Database connection errors

1. Check PostgreSQL is running:
   ```bash
   brew services list | grep postgresql
   ```

2. Verify database exists:
   ```bash
   psql -l | grep geofabrik
   ```

3. Check .env configuration matches your setup

## Technologies Used

- **Backend**: Flask (Python web framework)
- **Database**: PostgreSQL with PostGIS extension
- **Mapping**: Folium (Python library for Leaflet.js maps)
- **Data**: OpenStreetMap via Geofabrik
- **Import**: osm2pgsql
- **Frontend**: Bootstrap 5, Font Awesome

## License

This project uses OpenStreetMap data, which is © OpenStreetMap contributors and available under the Open Database License (ODbL).

## Data Source

OpenStreetMap data provided by [Geofabrik](https://www.geofabrik.de/).
