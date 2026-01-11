#!/usr/bin/env python3
"""
Export hotel areas as polygons with aggregated statistics.

Uses OSM administrative boundaries (admin_level=7 = districts/okresy)
to create polygons with aggregated hotel statistics and exports as GeoPackage.

Usage:
    python scripts/export_hotel_areas.py [output_dir]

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


def get_connection():
    """Get database connection."""
    config = DatabaseConfig()
    return psycopg2.connect(config.get_connection_string())


def ensure_admin_boundaries_view():
    """Ensure the admin_boundaries_4326 materialized view exists for admin_level=7."""
    conn = get_connection()
    cur = conn.cursor()

    # Check if materialized view exists
    cur.execute("""
        SELECT COUNT(*) FROM pg_matviews
        WHERE matviewname = 'admin_boundaries_4326'
    """)
    exists = cur.fetchone()[0] > 0

    if not exists:
        print("Creating admin_boundaries_4326 materialized view for admin_level=7...")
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


def create_hotel_area_polygons():
    """
    Create polygons for hotel areas using OSM admin boundaries (admin_level=7).
    """
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    # Create polygons using OSM administrative boundaries
    query = """
    WITH hotel_in_admin AS (
        -- Match each hotel to its administrative boundary
        SELECT
            a.osm_id,
            a.name as district,
            a.geom as admin_geom,
            h.id as hotel_id,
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
        -- Aggregate statistics per district
        SELECT
            osm_id,
            district,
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
        GROUP BY osm_id, district, admin_geom
        HAVING COUNT(*) >= 2  -- At least 2 hotels to include
    )
    SELECT
        ROW_NUMBER() OVER (ORDER BY hotel_count DESC) as id,
        osm_id,
        district as city,
        hotel_count,
        avg_rating,
        min_rating,
        max_rating,
        total_reviews,
        total_five_star,
        total_four_star,
        total_three_star,
        total_two_star,
        total_one_star,
        excellent_count,
        very_good_count,
        good_count,
        fair_count,
        poor_count,
        -- Rating category based on average
        CASE
            WHEN avg_rating >= 4.5 THEN 'Excellent'
            WHEN avg_rating >= 4.0 THEN 'Very Good'
            WHEN avg_rating >= 3.5 THEN 'Good'
            WHEN avg_rating >= 3.0 THEN 'Fair'
            WHEN avg_rating IS NOT NULL THEN 'Poor'
            ELSE 'No Rating'
        END as rating_category,
        -- Percentage of excellent hotels
        ROUND((excellent_count::numeric / hotel_count * 100), 1) as pct_excellent,
        -- Use actual OSM administrative boundary polygon
        admin_geom as polygon_geom,
        -- Centroid for labeling
        ST_Centroid(admin_geom) as centroid_geom,
        -- Area in km²
        ROUND((ST_Area(admin_geom::geography) / 1000000)::numeric, 2) as area_km2
    FROM hotel_stats
    ORDER BY hotel_count DESC
    """

    cur.execute(query)
    results = cur.fetchall()

    cur.close()
    conn.close()

    return [dict(row) for row in results]


def export_to_geopackage(areas, output_path):
    """Export areas to GeoPackage format using ogr2ogr."""
    # First create GeoJSON, then convert to GeoPackage
    geojson_path = output_path.replace('.gpkg', '_temp.geojson')

    features = []
    for area in areas:
        if area.get('polygon_geom'):
            # Convert WKB geometry to GeoJSON
            conn = get_connection()
            cur = conn.cursor()

            # Get GeoJSON from geometry
            cur.execute(
                "SELECT ST_AsGeoJSON(%s::geometry)",
                (area['polygon_geom'],)
            )
            geom_json = cur.fetchone()[0]

            # Get centroid GeoJSON
            centroid_json = None
            if area.get('centroid_geom'):
                cur.execute(
                    "SELECT ST_AsGeoJSON(%s::geometry)",
                    (area['centroid_geom'],)
                )
                centroid_json = cur.fetchone()[0]

            cur.close()
            conn.close()

            if geom_json:
                properties = {
                    'id': area.get('id', 0),
                    'osm_id': area.get('osm_id', 0),
                    'district': area['city'],
                    'hotel_count': area['hotel_count'],
                    'avg_rating': float(area['avg_rating']) if area.get('avg_rating') else None,
                    'min_rating': float(area['min_rating']) if area.get('min_rating') else None,
                    'max_rating': float(area['max_rating']) if area.get('max_rating') else None,
                    'total_reviews': area.get('total_reviews', 0),
                    'five_star': area.get('total_five_star', 0),
                    'four_star': area.get('total_four_star', 0),
                    'three_star': area.get('total_three_star', 0),
                    'two_star': area.get('total_two_star', 0),
                    'one_star': area.get('total_one_star', 0),
                    'excellent': area.get('excellent_count', 0),
                    'very_good': area.get('very_good_count', 0),
                    'good': area.get('good_count', 0),
                    'fair': area.get('fair_count', 0),
                    'poor': area.get('poor_count', 0),
                    'rating_cat': area.get('rating_category', 'No Rating'),
                    'pct_excell': float(area['pct_excellent']) if area.get('pct_excellent') else 0,
                    'area_km2': float(area['area_km2']) if area.get('area_km2') else 0
                }

                feature = {
                    'type': 'Feature',
                    'properties': properties,
                    'geometry': json.loads(geom_json)
                }
                features.append(feature)

    geojson = {
        'type': 'FeatureCollection',
        'name': 'hotel_areas',
        'crs': {
            'type': 'name',
            'properties': {'name': 'urn:ogc:def:crs:OGC:1.3:CRS84'}
        },
        'features': features
    }

    # Write GeoJSON
    with open(geojson_path, 'w', encoding='utf-8') as f:
        json.dump(geojson, f, indent=2, ensure_ascii=False)

    print(f"GeoJSON created: {geojson_path} ({len(features)} areas)")

    # Convert to GeoPackage using ogr2ogr
    try:
        import subprocess
        result = subprocess.run(['which', 'ogr2ogr'], capture_output=True, text=True)
        if result.returncode == 0:
            # Remove existing gpkg if exists
            if os.path.exists(output_path):
                os.remove(output_path)

            subprocess.run([
                'ogr2ogr',
                '-f', 'GPKG',
                output_path,
                geojson_path,
                '-nln', 'hotel_areas'
            ], check=True)

            # Clean up temp file
            os.remove(geojson_path)

            print(f"GeoPackage exported: {output_path} ({len(features)} areas)")
            return True
        else:
            print("ogr2ogr not found. Keeping GeoJSON file.")
            # Rename temp file to final geojson
            final_geojson = output_path.replace('.gpkg', '.geojson')
            os.rename(geojson_path, final_geojson)
            print(f"GeoJSON saved as: {final_geojson}")
            return False
    except Exception as e:
        print(f"Error creating GeoPackage: {e}")
        return False


def export_to_geojson(areas, output_path):
    """Export areas to GeoJSON format."""
    features = []

    for area in areas:
        if area.get('polygon_geom'):
            # Convert WKB geometry to GeoJSON
            conn = get_connection()
            cur = conn.cursor()

            cur.execute(
                "SELECT ST_AsGeoJSON(%s::geometry)",
                (area['polygon_geom'],)
            )
            geom_json = cur.fetchone()[0]

            cur.close()
            conn.close()

            if geom_json:
                properties = {
                    'id': area.get('id', 0),
                    'osm_id': area.get('osm_id', 0),
                    'district': area['city'],
                    'hotel_count': area['hotel_count'],
                    'avg_rating': float(area['avg_rating']) if area.get('avg_rating') else None,
                    'min_rating': float(area['min_rating']) if area.get('min_rating') else None,
                    'max_rating': float(area['max_rating']) if area.get('max_rating') else None,
                    'total_reviews': area.get('total_reviews', 0),
                    'excellent_count': area.get('excellent_count', 0),
                    'very_good_count': area.get('very_good_count', 0),
                    'good_count': area.get('good_count', 0),
                    'fair_count': area.get('fair_count', 0),
                    'poor_count': area.get('poor_count', 0),
                    'rating_category': area.get('rating_category', 'No Rating'),
                    'pct_excellent': float(area['pct_excellent']) if area.get('pct_excellent') else 0,
                    'area_km2': float(area['area_km2']) if area.get('area_km2') else 0
                }

                feature = {
                    'type': 'Feature',
                    'properties': properties,
                    'geometry': json.loads(geom_json)
                }
                features.append(feature)

    geojson = {
        'type': 'FeatureCollection',
        'name': 'hotel_areas',
        'crs': {
            'type': 'name',
            'properties': {'name': 'urn:ogc:def:crs:OGC:1.3:CRS84'}
        },
        'features': features
    }

    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(geojson, f, indent=2, ensure_ascii=False)

    print(f"GeoJSON exported: {output_path} ({len(features)} areas)")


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
    print("Exporting Hotel Areas from OSM Boundaries (admin_level=7)")
    print("=" * 60)

    # Ensure admin boundaries view exists
    print("\nChecking admin boundaries view...")
    ensure_admin_boundaries_view()

    # Fetch areas using OSM boundaries
    print("\nCreating area polygons from OSM districts (okresy)...")
    areas = create_hotel_area_polygons()
    print(f"Created {len(areas)} area polygons")

    if not areas:
        print("No areas found!")
        return

    # Show statistics
    total_hotels = sum(a['hotel_count'] for a in areas)
    avg_rating_overall = sum(
        (a['avg_rating'] or 0) * a['hotel_count']
        for a in areas if a['avg_rating']
    ) / total_hotels if total_hotels > 0 else 0

    print(f"\nStatistics:")
    print(f"  - Total areas: {len(areas)}")
    print(f"  - Total hotels in areas: {total_hotels}")
    print(f"  - Overall average rating: {avg_rating_overall:.2f}")

    # Top 10 areas by hotel count
    print(f"\nTop 10 areas by hotel count:")
    for i, area in enumerate(areas[:10]):
        avg_str = f"{area['avg_rating']:.2f}" if area['avg_rating'] else 'N/A'
        print(f"  {i+1}. {area['city']}: {area['hotel_count']} hotels, avg rating: {avg_str}, area: {area['area_km2']} km²")

    # Export files
    timestamp = datetime.now().strftime("%Y%m%d")

    # GeoPackage
    gpkg_path = os.path.join(output_dir, f'hotel_areas_{timestamp}.gpkg')
    export_to_geopackage(areas, gpkg_path)

    # GeoJSON (as backup/alternative)
    geojson_path = os.path.join(output_dir, f'hotel_areas_{timestamp}.geojson')
    export_to_geojson(areas, geojson_path)

    print("\n" + "=" * 60)
    print("Export Complete!")
    print("=" * 60)
    print(f"\nOutput directory: {os.path.abspath(output_dir)}")
    print("\nFiles created:")
    if os.path.exists(gpkg_path):
        print(f"  - {os.path.basename(gpkg_path)} (GeoPackage)")
    print(f"  - {os.path.basename(geojson_path)} (GeoJSON)")

    print("\nPolygon source: OSM administrative boundaries (admin_level=7 = districts/okresy)")
    print("\nPolygon attributes:")
    print("  - district: District/okres name from OSM")
    print("  - osm_id: OpenStreetMap polygon ID")
    print("  - hotel_count: Number of hotels in area")
    print("  - avg_rating: Average rating (1-5)")
    print("  - min_rating, max_rating: Rating range")
    print("  - total_reviews: Sum of all reviews")
    print("  - excellent/very_good/good/fair/poor: Hotel counts by category")
    print("  - rating_category: Overall area rating category")
    print("  - pct_excellent: Percentage of excellent hotels")
    print("  - area_km2: Area in square kilometers")

    print("\nTo style in QGIS:")
    print("  1. Right-click layer > Properties > Symbology")
    print("  2. Choose 'Graduated' or 'Categorized'")
    print("  3. Column: 'avg_rating' or 'rating_cat'")
    print("  4. Apply color ramp (e.g., RdYlGn for ratings)")


if __name__ == "__main__":
    main()
