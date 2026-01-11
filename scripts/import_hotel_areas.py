#!/usr/bin/env python3
"""
Import hotel areas as polygons into the database.

Uses OSM administrative boundaries (admin_level=7 = districts/okresy)
to create polygons with aggregated hotel statistics.

Usage:
    python scripts/import_hotel_areas.py
"""

import os
import sys
import psycopg2
from psycopg2.extras import RealDictCursor

# Add parent directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src', 'czechia_hotels'))
from config import DatabaseConfig


def get_connection():
    """Get database connection."""
    config = DatabaseConfig()
    return psycopg2.connect(config.get_connection_string())


def ensure_admin_boundaries_view():
    """Ensure the admin_boundaries_4326 materialized view exists for admin_level=7."""
    conn = get_connection()
    cur = conn.cursor()

    print("Checking admin boundaries view (admin_level=7)...")

    # Drop and recreate to ensure correct admin_level
    cur.execute("DROP MATERIALIZED VIEW IF EXISTS admin_boundaries_4326 CASCADE")

    print("Creating admin_boundaries_4326 materialized view for admin_level=7 (districts/okresy)...")
    cur.execute("""
        CREATE MATERIALIZED VIEW admin_boundaries_4326 AS
        SELECT
            osm_id,
            name,
            admin_level,
            ST_Transform(way, 4326) as geom
        FROM planet_osm_polygon
        WHERE boundary = 'administrative'
          AND admin_level = '7'
          AND name IS NOT NULL
    """)

    cur.execute("CREATE INDEX idx_admin_boundaries_geom ON admin_boundaries_4326 USING GIST (geom)")
    conn.commit()
    print("Materialized view created.")

    cur.close()
    conn.close()


def create_hotel_areas_table():
    """Create and populate the hotel_areas table using OSM admin boundaries."""
    conn = get_connection()
    cur = conn.cursor()

    print("Creating hotel_areas table from OSM boundaries...")

    # Drop existing table
    cur.execute("DROP TABLE IF EXISTS hotel_areas CASCADE")

    # Create table using OSM administrative boundaries
    cur.execute("""
    CREATE TABLE hotel_areas AS
    WITH hotel_in_admin AS (
        -- Match each hotel to its administrative boundary
        SELECT
            a.osm_id,
            a.name as municipality,
            a.geom as admin_geom,
            h.id as hotel_id,
            h.hotel_name,
            h.lat,
            h.lon,
            hr.avg_rating,
            hr.total_reviews,
            hr.five_star,
            hr.four_star,
            hr.three_star,
            hr.two_star,
            hr.one_star
        FROM admin_boundaries_4326 a
        JOIN hotels h ON ST_Within(
            ST_SetSRID(ST_MakePoint(h.lon, h.lat), 4326),
            a.geom
        )
        LEFT JOIN hotel_ratings hr ON h.id = hr.hotel_id
        WHERE h.lat IS NOT NULL
          AND h.lon IS NOT NULL
          AND h.hotel_name IS NOT NULL
    ),
    hotel_stats AS (
        -- Aggregate statistics per municipality
        SELECT
            osm_id,
            municipality,
            admin_geom,
            COUNT(*) as hotel_count,
            ROUND(AVG(avg_rating)::numeric, 2) as avg_rating,
            ROUND(MIN(avg_rating)::numeric, 2) as min_rating,
            ROUND(MAX(avg_rating)::numeric, 2) as max_rating,
            SUM(total_reviews) as total_reviews,
            SUM(five_star) as total_five_star,
            SUM(four_star) as total_four_star,
            SUM(three_star) as total_three_star,
            SUM(two_star) as total_two_star,
            SUM(one_star) as total_one_star,
            COUNT(CASE WHEN avg_rating >= 4.5 THEN 1 END) as excellent_count,
            COUNT(CASE WHEN avg_rating >= 4.0 AND avg_rating < 4.5 THEN 1 END) as very_good_count,
            COUNT(CASE WHEN avg_rating >= 3.5 AND avg_rating < 4.0 THEN 1 END) as good_count,
            COUNT(CASE WHEN avg_rating >= 3.0 AND avg_rating < 3.5 THEN 1 END) as fair_count,
            COUNT(CASE WHEN avg_rating < 3.0 THEN 1 END) as poor_count
        FROM hotel_in_admin
        GROUP BY osm_id, municipality, admin_geom
        HAVING COUNT(*) >= 2  -- At least 2 hotels to include
    )
    SELECT
        ROW_NUMBER() OVER (ORDER BY hotel_count DESC)::integer as id,
        osm_id::bigint,
        municipality as city,
        hotel_count::integer,
        avg_rating::float,
        min_rating::float,
        max_rating::float,
        total_reviews::integer,
        total_five_star::integer as five_star,
        total_four_star::integer as four_star,
        total_three_star::integer as three_star,
        total_two_star::integer as two_star,
        total_one_star::integer as one_star,
        excellent_count::integer,
        very_good_count::integer,
        good_count::integer,
        fair_count::integer,
        poor_count::integer,
        CASE
            WHEN avg_rating >= 4.5 THEN 'Excellent'
            WHEN avg_rating >= 4.0 THEN 'Very Good'
            WHEN avg_rating >= 3.5 THEN 'Good'
            WHEN avg_rating >= 3.0 THEN 'Fair'
            WHEN avg_rating IS NOT NULL THEN 'Poor'
            ELSE 'No Rating'
        END as rating_category,
        ROUND((excellent_count::numeric / hotel_count * 100), 1)::float as pct_excellent,
        -- Use actual OSM administrative boundary polygon
        admin_geom as geom,
        ST_Centroid(admin_geom) as centroid,
        ROUND((ST_Area(admin_geom::geography) / 1000000)::numeric, 2)::float as area_km2
    FROM hotel_stats
    ORDER BY hotel_count DESC
    """)

    # Add primary key
    cur.execute("ALTER TABLE hotel_areas ADD PRIMARY KEY (id)")

    # Create spatial index
    cur.execute("CREATE INDEX hotel_areas_geom_idx ON hotel_areas USING GIST (geom)")
    cur.execute("CREATE INDEX hotel_areas_centroid_idx ON hotel_areas USING GIST (centroid)")

    conn.commit()

    # Get statistics
    cur.execute("SELECT COUNT(*) FROM hotel_areas")
    count = cur.fetchone()[0]

    cur.execute("SELECT SUM(hotel_count) FROM hotel_areas")
    total_hotels = cur.fetchone()[0]

    cur.execute("SELECT city, hotel_count, avg_rating, area_km2 FROM hotel_areas ORDER BY hotel_count DESC LIMIT 15")
    top_areas = cur.fetchall()

    cur.close()
    conn.close()

    print(f"\nCreated hotel_areas table with {count} areas")
    print(f"Total hotels covered: {total_hotels}")
    print("\nTop 15 areas by hotel count:")
    for city, hotels, rating, area in top_areas:
        print(f"  - {city}: {hotels} hotels, avg rating: {rating or 'N/A'}, area: {area} km2")

    return count


def main():
    print("=" * 60)
    print("Importing Hotel Areas from OSM Boundaries")
    print("=" * 60)

    # Ensure the admin boundaries materialized view exists
    ensure_admin_boundaries_view()

    count = create_hotel_areas_table()

    print("\n" + "=" * 60)
    print("Import Complete!")
    print("=" * 60)
    print(f"\nTable 'hotel_areas' created with {count} polygon areas")
    print("\nSource: OSM administrative boundaries (admin_level=7 = districts/okresy)")
    print("\nColumns:")
    print("  - id, osm_id, city")
    print("  - hotel_count, avg_rating, min_rating, max_rating")
    print("  - total_reviews, five_star...one_star")
    print("  - excellent_count, very_good_count, good_count, fair_count, poor_count")
    print("  - rating_category, pct_excellent")
    print("  - geom (Polygon from OSM), centroid (Point), area_km2")


if __name__ == "__main__":
    main()
