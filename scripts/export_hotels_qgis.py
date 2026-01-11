#!/usr/bin/env python3
"""
Export hotels with ratings and attributes to QGIS-compatible formats.

Exports to:
- GeoPackage (.gpkg) - recommended for QGIS
- Shapefile (.shp)
- GeoJSON (.geojson)

Usage:
    python scripts/export_hotels_qgis.py [output_dir]

Default output directory: data/qgis_export/
"""

import os
import sys
import json
import psycopg2
from psycopg2.extras import RealDictCursor
from datetime import datetime

# Add parent directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src', 'czechia_hotels'))
from config import DatabaseConfig

try:
    import shapefile
    HAS_SHAPEFILE = True
except ImportError:
    HAS_SHAPEFILE = False
    print("Warning: pyshp not installed. Shapefile export will be skipped.")
    print("Install with: pip install pyshp")


def get_connection():
    """Get database connection."""
    config = DatabaseConfig()
    return psycopg2.connect(config.get_connection_string())


def fetch_hotels_with_ratings():
    """Fetch all hotels with their ratings and attributes."""
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    query = """
    SELECT
        h.id,
        h.url,
        h.hotel_name as name,
        h.city,
        h.region,
        h.lat,
        h.lon,
        h.formatted_address as address,
        h.place_id,
        h.source,
        hr.avg_rating,
        hr.total_reviews,
        hr.five_star,
        hr.four_star,
        hr.three_star,
        hr.two_star,
        hr.one_star,
        hr.rating_trend,
        hr.latest_review_date,
        -- Calculate rating category
        CASE
            WHEN hr.avg_rating >= 4.5 THEN 'Excellent'
            WHEN hr.avg_rating >= 4.0 THEN 'Very Good'
            WHEN hr.avg_rating >= 3.5 THEN 'Good'
            WHEN hr.avg_rating >= 3.0 THEN 'Fair'
            WHEN hr.avg_rating IS NOT NULL THEN 'Poor'
            ELSE 'No Rating'
        END as rating_category,
        -- Years of rating history
        (SELECT COUNT(DISTINCT year) FROM hotel_yearly_ratings hyr
         WHERE h.url LIKE '%%' || hyr.hotel_url) as years_of_history
    FROM hotels h
    LEFT JOIN hotel_ratings hr ON h.id = hr.hotel_id
    WHERE h.lat IS NOT NULL
      AND h.lon IS NOT NULL
      AND h.hotel_name IS NOT NULL
    ORDER BY h.hotel_name
    """

    cur.execute(query)
    results = cur.fetchall()

    cur.close()
    conn.close()

    return [dict(row) for row in results]


def export_to_geojson(hotels, output_path):
    """Export hotels to GeoJSON format."""
    features = []

    for hotel in hotels:
        properties = {
            'id': hotel['id'],
            'name': hotel['name'],
            'city': hotel['city'],
            'region': hotel['region'],
            'address': hotel['address'],
            'url': hotel['url'],
            'source': hotel['source'],
            'avg_rating': float(hotel['avg_rating']) if hotel['avg_rating'] else None,
            'total_reviews': hotel['total_reviews'],
            'five_star': hotel['five_star'],
            'four_star': hotel['four_star'],
            'three_star': hotel['three_star'],
            'two_star': hotel['two_star'],
            'one_star': hotel['one_star'],
            'rating_trend': hotel['rating_trend'],
            'rating_category': hotel['rating_category'],
            'years_history': hotel['years_of_history'],
            'latest_review': str(hotel['latest_review_date']) if hotel['latest_review_date'] else None
        }

        feature = {
            'type': 'Feature',
            'properties': properties,
            'geometry': {
                'type': 'Point',
                'coordinates': [float(hotel['lon']), float(hotel['lat'])]
            }
        }
        features.append(feature)

    geojson = {
        'type': 'FeatureCollection',
        'name': 'czech_hotels_with_ratings',
        'crs': {
            'type': 'name',
            'properties': {'name': 'urn:ogc:def:crs:OGC:1.3:CRS84'}
        },
        'features': features
    }

    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(geojson, f, indent=2, ensure_ascii=False)

    print(f"GeoJSON exported: {output_path} ({len(hotels)} hotels)")


def export_to_shapefile(hotels, output_path):
    """Export hotels to Shapefile format."""
    if not HAS_SHAPEFILE:
        print("Shapefile export skipped - pyshp not installed")
        return

    w = shapefile.Writer(output_path, shapeType=shapefile.POINT)

    # Define fields (shapefile has field name length limit of 10 chars)
    w.field('id', 'N', 10)
    w.field('name', 'C', 100)
    w.field('city', 'C', 50)
    w.field('region', 'C', 50)
    w.field('address', 'C', 200)
    w.field('url', 'C', 254)
    w.field('source', 'C', 20)
    w.field('avg_rating', 'N', 5, 2)
    w.field('tot_review', 'N', 10)
    w.field('five_star', 'N', 10)
    w.field('four_star', 'N', 10)
    w.field('three_star', 'N', 10)
    w.field('two_star', 'N', 10)
    w.field('one_star', 'N', 10)
    w.field('trend', 'C', 20)
    w.field('category', 'C', 20)
    w.field('yrs_hist', 'N', 5)

    for hotel in hotels:
        # Write point
        w.point(float(hotel['lon']), float(hotel['lat']))

        # Write record
        w.record(
            hotel['id'],
            (hotel['name'] or '')[:100],
            (hotel['city'] or '')[:50],
            (hotel['region'] or '')[:50],
            (hotel['address'] or '')[:200],
            (hotel['url'] or '')[:254],
            (hotel['source'] or '')[:20],
            float(hotel['avg_rating']) if hotel['avg_rating'] else None,
            hotel['total_reviews'],
            hotel['five_star'],
            hotel['four_star'],
            hotel['three_star'],
            hotel['two_star'],
            hotel['one_star'],
            (hotel['rating_trend'] or '')[:20],
            (hotel['rating_category'] or '')[:20],
            hotel['years_of_history']
        )

    w.close()

    # Create .prj file for coordinate system (WGS84)
    prj_content = 'GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137,298.257223563]],PRIMEM["Greenwich",0],UNIT["Degree",0.017453292519943295]]'
    with open(output_path + ".prj", "w") as prj:
        prj.write(prj_content)

    print(f"Shapefile exported: {output_path}.shp ({len(hotels)} hotels)")


def export_to_geopackage(hotels, output_path):
    """Export hotels to GeoPackage format using SQL."""
    conn = get_connection()
    cur = conn.cursor()

    # Export directly from database using COPY with SQL
    # GeoPackage requires SQLite, so we'll create it via ogr2ogr or export SQL

    # For now, create a SQL file that can be imported
    sql_path = output_path.replace('.gpkg', '.sql')

    with open(sql_path, 'w', encoding='utf-8') as f:
        f.write("-- Hotels with ratings export\n")
        f.write("-- Import into PostGIS or convert to GeoPackage with ogr2ogr\n\n")

        f.write("""
CREATE TABLE IF NOT EXISTS hotels_export (
    id INTEGER PRIMARY KEY,
    name TEXT,
    city TEXT,
    region TEXT,
    address TEXT,
    url TEXT,
    source TEXT,
    avg_rating REAL,
    total_reviews INTEGER,
    five_star INTEGER,
    four_star INTEGER,
    three_star INTEGER,
    two_star INTEGER,
    one_star INTEGER,
    rating_trend TEXT,
    rating_category TEXT,
    years_history INTEGER,
    lat REAL,
    lon REAL,
    geom GEOMETRY(Point, 4326)
);

""")

        for hotel in hotels:
            name = (hotel['name'] or '').replace("'", "''")
            city = (hotel['city'] or '').replace("'", "''")
            region = (hotel['region'] or '').replace("'", "''")
            address = (hotel['address'] or '').replace("'", "''")
            url = (hotel['url'] or '').replace("'", "''")

            f.write(f"""INSERT INTO hotels_export VALUES (
    {hotel['id']},
    '{name}',
    '{city}',
    '{region}',
    '{address}',
    '{url}',
    '{hotel['source'] or ''}',
    {hotel['avg_rating'] if hotel['avg_rating'] else 'NULL'},
    {hotel['total_reviews'] if hotel['total_reviews'] else 'NULL'},
    {hotel['five_star'] if hotel['five_star'] else 'NULL'},
    {hotel['four_star'] if hotel['four_star'] else 'NULL'},
    {hotel['three_star'] if hotel['three_star'] else 'NULL'},
    {hotel['two_star'] if hotel['two_star'] else 'NULL'},
    {hotel['one_star'] if hotel['one_star'] else 'NULL'},
    '{hotel['rating_trend'] or ''}',
    '{hotel['rating_category'] or ''}',
    {hotel['years_of_history'] or 0},
    {hotel['lat']},
    {hotel['lon']},
    ST_SetSRID(ST_MakePoint({hotel['lon']}, {hotel['lat']}), 4326)
);
""")

    print(f"SQL export: {sql_path} ({len(hotels)} hotels)")

    cur.close()
    conn.close()

    # Try to create GeoPackage using ogr2ogr if available
    try:
        import subprocess
        geojson_path = output_path.replace('.gpkg', '.geojson')

        # Check if ogr2ogr is available
        result = subprocess.run(['which', 'ogr2ogr'], capture_output=True, text=True)
        if result.returncode == 0:
            # Convert GeoJSON to GeoPackage
            subprocess.run([
                'ogr2ogr',
                '-f', 'GPKG',
                output_path,
                geojson_path,
                '-nln', 'hotels'
            ], check=True)
            print(f"GeoPackage exported: {output_path}")
        else:
            print(f"ogr2ogr not found. Install GDAL to create GeoPackage.")
            print(f"You can convert GeoJSON to GeoPackage in QGIS: Layer > Save As...")
    except Exception as e:
        print(f"GeoPackage creation skipped: {e}")
        print(f"Use QGIS to convert GeoJSON to GeoPackage if needed.")


def export_to_csv(hotels, output_path):
    """Export hotels to CSV format."""
    import csv

    with open(output_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)

        # Header
        writer.writerow([
            'id', 'name', 'city', 'region', 'address', 'url', 'source',
            'lat', 'lon',
            'avg_rating', 'total_reviews',
            'five_star', 'four_star', 'three_star', 'two_star', 'one_star',
            'rating_trend', 'rating_category', 'years_history', 'latest_review'
        ])

        # Data
        for hotel in hotels:
            writer.writerow([
                hotel['id'],
                hotel['name'],
                hotel['city'],
                hotel['region'],
                hotel['address'],
                hotel['url'],
                hotel['source'],
                hotel['lat'],
                hotel['lon'],
                hotel['avg_rating'],
                hotel['total_reviews'],
                hotel['five_star'],
                hotel['four_star'],
                hotel['three_star'],
                hotel['two_star'],
                hotel['one_star'],
                hotel['rating_trend'],
                hotel['rating_category'],
                hotel['years_of_history'],
                hotel['latest_review_date']
            ])

    print(f"CSV exported: {output_path} ({len(hotels)} hotels)")


def main():
    """Main export function."""
    # Determine output directory
    if len(sys.argv) > 1:
        output_dir = sys.argv[1]
    else:
        output_dir = os.path.join(os.path.dirname(__file__), '..', 'data', 'qgis_export')

    # Create output directory
    os.makedirs(output_dir, exist_ok=True)

    print("=" * 60)
    print("Exporting Hotels with Ratings for QGIS")
    print("=" * 60)

    # Fetch data
    print("\nFetching hotels from database...")
    hotels = fetch_hotels_with_ratings()
    print(f"Found {len(hotels)} hotels")

    # Statistics
    with_ratings = sum(1 for h in hotels if h['avg_rating'])
    with_history = sum(1 for h in hotels if h['years_of_history'] and h['years_of_history'] > 0)

    print(f"  - With ratings: {with_ratings}")
    print(f"  - With rating history: {with_history}")

    # Export to various formats
    print("\nExporting...")

    timestamp = datetime.now().strftime("%Y%m%d")

    # GeoJSON (always works)
    geojson_path = os.path.join(output_dir, f'hotels_ratings_{timestamp}.geojson')
    export_to_geojson(hotels, geojson_path)

    # Shapefile
    shp_path = os.path.join(output_dir, f'hotels_ratings_{timestamp}')
    export_to_shapefile(hotels, shp_path)

    # CSV (for attribute analysis)
    csv_path = os.path.join(output_dir, f'hotels_ratings_{timestamp}.csv')
    export_to_csv(hotels, csv_path)

    # GeoPackage (try to create)
    gpkg_path = os.path.join(output_dir, f'hotels_ratings_{timestamp}.gpkg')
    export_to_geopackage(hotels, gpkg_path)

    print("\n" + "=" * 60)
    print("Export Complete!")
    print("=" * 60)
    print(f"\nOutput directory: {os.path.abspath(output_dir)}")
    print("\nFiles created:")
    print(f"  - {os.path.basename(geojson_path)} (GeoJSON - recommended)")
    print(f"  - {os.path.basename(shp_path)}.shp (Shapefile)")
    print(f"  - {os.path.basename(csv_path)} (CSV)")

    print("\nTo import in QGIS:")
    print("  1. Layer > Add Layer > Add Vector Layer")
    print(f"  2. Select: {geojson_path}")
    print("  3. Click 'Add'")

    print("\nAttribute fields:")
    print("  - id, name, city, region, address, url")
    print("  - avg_rating (1-5), total_reviews")
    print("  - five_star, four_star, three_star, two_star, one_star")
    print("  - rating_trend (improving/stable/declining)")
    print("  - rating_category (Excellent/Very Good/Good/Fair/Poor)")
    print("  - years_history (years of rating data)")


if __name__ == "__main__":
    main()
