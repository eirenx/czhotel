#!/usr/bin/env python3
"""
Import hotels from geocoded_google.tsv into PostgreSQL database.
"""

import sys
import os
import psycopg2
from psycopg2.extras import execute_values

# Add parent directory to path to import config
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src', 'czechia_hotels'))
from config import DatabaseConfig


def import_hotels():
    """Import hotels from TSV file into database."""

    # Get database connection
    config = DatabaseConfig()
    conn = psycopg2.connect(config.get_connection_string())
    cur = conn.cursor()

    print("Connected to database")

    # Drop existing hotels table if it exists
    print("Dropping existing hotels table...")
    cur.execute("DROP TABLE IF EXISTS hotels CASCADE")

    # Create hotels table
    print("Creating hotels table...")
    cur.execute("""
        CREATE TABLE hotels (
            id SERIAL PRIMARY KEY,
            url TEXT UNIQUE NOT NULL,
            hotel_name TEXT,
            city TEXT,
            region TEXT,
            query TEXT,
            lat DOUBLE PRECISION,
            lon DOUBLE PRECISION,
            formatted_address TEXT,
            place_id TEXT,
            location_type TEXT,
            partial_match TEXT,
            types TEXT,
            status TEXT,
            error_message TEXT,
            source TEXT,
            geometry GEOMETRY(Point, 4326),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Create indexes
    print("Creating indexes...")
    cur.execute("CREATE INDEX idx_hotels_city ON hotels(city)")
    cur.execute("CREATE INDEX idx_hotels_region ON hotels(region)")
    cur.execute("CREATE INDEX idx_hotels_name ON hotels(hotel_name)")
    cur.execute("CREATE INDEX idx_hotels_geometry ON hotels USING GIST(geometry)")
    cur.execute("CREATE INDEX idx_hotels_url ON hotels(url)")

    conn.commit()

    # Find the TSV file
    tsv_path = os.path.join(
        os.path.dirname(__file__),
        '..',
        'data',
        'geocoded_google.tsv'
    )

    if not os.path.exists(tsv_path):
        print(f"Error: TSV file not found at {tsv_path}")
        sys.exit(1)

    print(f"Reading data from {tsv_path}...")

    # Read and import TSV data
    hotels_data = []
    with open(tsv_path, 'r', encoding='utf-8') as f:
        # Skip header
        header = f.readline()

        for line_num, line in enumerate(f, start=2):
            try:
                parts = line.strip().split('\t')

                if len(parts) < 15:
                    print(f"Warning: Skipping line {line_num} - not enough fields")
                    continue

                url = parts[0]
                hotel_name = parts[1]
                city = parts[2]
                region = parts[3]
                query = parts[4]
                lat = parts[5]
                lon = parts[6]
                formatted_address = parts[7]
                place_id = parts[8]
                location_type = parts[9]
                partial_match = parts[10]
                types = parts[11]
                status = parts[12]
                error_message = parts[13]
                source = parts[14]

                # Only import hotels with OK status and valid coordinates
                if status == 'OK' and lat and lon:
                    try:
                        lat_float = float(lat)
                        lon_float = float(lon)

                        hotels_data.append((
                            url, hotel_name, city, region, query,
                            lat_float, lon_float, formatted_address,
                            place_id, location_type, partial_match,
                            types, status, error_message, source
                        ))
                    except ValueError:
                        print(f"Warning: Invalid coordinates on line {line_num}")
                        continue

            except Exception as e:
                print(f"Warning: Error processing line {line_num}: {e}")
                continue

    print(f"Importing {len(hotels_data)} hotels...")

    # Insert hotels in batches
    execute_values(
        cur,
        """
        INSERT INTO hotels (
            url, hotel_name, city, region, query,
            lat, lon, formatted_address, place_id,
            location_type, partial_match, types,
            status, error_message, source,
            geometry
        ) VALUES %s
        """,
        [
            (
                *hotel_data,
                f"SRID=4326;POINT({hotel_data[6]} {hotel_data[5]})"
            )
            for hotel_data in hotels_data
        ],
        template="""(
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, ST_GeomFromEWKT(%s)
        )""",
        page_size=1000
    )

    conn.commit()

    # Get statistics
    cur.execute("SELECT COUNT(*) FROM hotels")
    total = cur.fetchone()[0]

    cur.execute("SELECT COUNT(DISTINCT city) FROM hotels WHERE city IS NOT NULL")
    cities = cur.fetchone()[0]

    cur.execute("SELECT COUNT(DISTINCT region) FROM hotels WHERE region IS NOT NULL")
    regions = cur.fetchone()[0]

    print("\n" + "="*60)
    print("Import completed successfully!")
    print("="*60)
    print(f"Total hotels imported: {total}")
    print(f"Unique cities: {cities}")
    print(f"Unique regions: {regions}")
    print("="*60)

    # Show top cities
    print("\nTop 10 cities by hotel count:")
    cur.execute("""
        SELECT city, COUNT(*) as count
        FROM hotels
        WHERE city IS NOT NULL
        GROUP BY city
        ORDER BY count DESC
        LIMIT 10
    """)
    for row in cur.fetchall():
        print(f"  {row[0]}: {row[1]} hotels")

    cur.close()
    conn.close()

    print("\n✅ Database is ready! You can now start the web application.")


if __name__ == "__main__":
    try:
        import_hotels()
    except Exception as e:
        print(f"\n❌ Error: {e}")
        sys.exit(1)
