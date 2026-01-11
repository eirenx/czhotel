"""
Route Generator - Creates shortest path routes from a point of interest to nearby hotels.

This module provides functionality to:
1. Find hotels within X kilometers of a given point
2. Calculate shortest road routes using pgRouting
3. Export routes as shapefiles

Usage:
    from route_generator import RouteGenerator

    generator = RouteGenerator()
    routes = generator.generate_routes_from_poi(
        lat=50.725,
        lon=15.61,
        radius_km=5,
        output_dir="./output"
    )
"""

import os
import json
import psycopg2
from psycopg2.extras import RealDictCursor
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
from config import DatabaseConfig

try:
    import shapefile
    HAS_SHAPEFILE = True
except ImportError:
    HAS_SHAPEFILE = False
    print("Warning: pyshp not installed. Install with: pip install pyshp")


@dataclass
class Route:
    """Represents a route from POI to hotel."""
    hotel_id: int
    hotel_name: str
    straight_distance_m: float
    road_distance_m: float
    road_segments: int
    route_coords: List[Tuple[float, float]]


class RouteGenerator:
    """Generates shortest path routes from a point of interest to nearby hotels."""

    def __init__(self):
        self.config = DatabaseConfig()

    def get_connection(self):
        """Get database connection."""
        return psycopg2.connect(self.config.get_connection_string())

    def find_nearest_vertex(self, lon: float, lat: float) -> Optional[int]:
        """Find the nearest routing vertex to a given point."""
        conn = self.get_connection()
        cur = conn.cursor()

        query = """
        SELECT id
        FROM spindl_ways_vertices_pgr
        ORDER BY geom <-> ST_SetSRID(ST_MakePoint(%s, %s), 4326)
        LIMIT 1
        """

        cur.execute(query, (lon, lat))
        result = cur.fetchone()

        cur.close()
        conn.close()

        return result[0] if result else None

    def find_hotels_in_radius(self, lon: float, lat: float, radius_km: float) -> List[Dict]:
        """Find all hotels within radius_km of the given point."""
        conn = self.get_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)

        query = """
        SELECT
            h.id,
            h.hotel_name as name,
            h.lat,
            h.lon,
            h.city,
            hr.avg_rating,
            hr.total_reviews,
            ST_Distance(
                ST_SetSRID(ST_MakePoint(h.lon, h.lat), 4326)::geography,
                ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography
            ) as straight_distance_m
        FROM hotels h
        LEFT JOIN hotel_ratings hr ON h.id = hr.hotel_id
        WHERE h.lat IS NOT NULL
          AND h.lon IS NOT NULL
          AND ST_DWithin(
                ST_SetSRID(ST_MakePoint(h.lon, h.lat), 4326)::geography,
                ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography,
                %s
            )
        ORDER BY straight_distance_m
        """

        cur.execute(query, (lon, lat, lon, lat, radius_km * 1000))
        results = cur.fetchall()

        cur.close()
        conn.close()

        return [dict(row) for row in results]

    def calculate_route(self, start_vertex: int, end_vertex: int) -> Optional[Dict]:
        """Calculate shortest path between two vertices."""
        conn = self.get_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)

        query = """
        WITH route AS (
            SELECT
                d.seq,
                d.edge,
                d.cost as segment_cost,
                w.length_m,
                w.geom
            FROM pgr_dijkstra(
                'SELECT id, source, target, cost, reverse_cost FROM spindl_ways',
                %s,
                %s,
                directed := true
            ) d
            LEFT JOIN spindl_ways w ON d.edge = w.id
            WHERE d.edge > 0
        )
        SELECT
            SUM(length_m) as total_distance_m,
            COUNT(*) as segments,
            ST_AsGeoJSON(ST_LineMerge(ST_Collect(geom ORDER BY seq))) as route_geojson
        FROM route
        """

        cur.execute(query, (start_vertex, end_vertex))
        result = cur.fetchone()

        cur.close()
        conn.close()

        if result and result['route_geojson']:
            geojson = json.loads(result['route_geojson'])
            coords = geojson.get('coordinates', [])
            return {
                'distance_m': result['total_distance_m'],
                'segments': result['segments'],
                'coordinates': coords
            }

        return None

    def generate_routes_from_poi(
        self,
        lat: float,
        lon: float,
        radius_km: float = 5.0,
        max_hotels: int = 50,
        output_dir: str = "./output"
    ) -> List[Route]:
        """
        Generate routes from a point of interest to all hotels within radius.

        Args:
            lat: Latitude of the point of interest
            lon: Longitude of the point of interest
            radius_km: Search radius in kilometers
            max_hotels: Maximum number of hotels to route to
            output_dir: Directory to save shapefiles

        Returns:
            List of Route objects with computed paths
        """
        print(f"Generating routes from POI ({lat}, {lon}) within {radius_km}km...")

        # Find nearest vertex to POI
        poi_vertex = self.find_nearest_vertex(lon, lat)
        if not poi_vertex:
            print("Error: Could not find routing vertex near POI")
            return []

        print(f"Found POI vertex: {poi_vertex}")

        # Find hotels in radius
        hotels = self.find_hotels_in_radius(lon, lat, radius_km)
        print(f"Found {len(hotels)} hotels within {radius_km}km")

        if not hotels:
            return []

        # Limit number of hotels
        hotels = hotels[:max_hotels]

        routes = []
        failed_routes = 0

        for i, hotel in enumerate(hotels):
            # Find nearest vertex to hotel
            hotel_vertex = self.find_nearest_vertex(hotel['lon'], hotel['lat'])

            if not hotel_vertex:
                failed_routes += 1
                continue

            # Calculate route
            route_data = self.calculate_route(poi_vertex, hotel_vertex)

            if route_data and route_data['distance_m']:
                route = Route(
                    hotel_id=hotel['id'],
                    hotel_name=hotel['name'],
                    straight_distance_m=hotel['straight_distance_m'],
                    road_distance_m=route_data['distance_m'],
                    road_segments=route_data['segments'],
                    route_coords=route_data['coordinates']
                )
                routes.append(route)

                if (i + 1) % 10 == 0:
                    print(f"  Processed {i + 1}/{len(hotels)} hotels...")
            else:
                failed_routes += 1

        print(f"Successfully computed {len(routes)} routes ({failed_routes} failed)")

        # Export to shapefiles
        if routes and output_dir:
            self.export_to_shapefile(routes, lat, lon, output_dir)
            self.export_to_geojson(routes, lat, lon, output_dir)

        return routes

    def export_to_shapefile(self, routes: List[Route], poi_lat: float, poi_lon: float, output_dir: str):
        """Export routes to shapefile format."""
        if not HAS_SHAPEFILE:
            print("Shapefile export skipped - pyshp not installed")
            return

        os.makedirs(output_dir, exist_ok=True)

        # Create shapefile for routes
        shp_path = os.path.join(output_dir, "routes_from_poi")

        w = shapefile.Writer(shp_path, shapeType=shapefile.POLYLINE)

        # Define fields
        w.field('hotel_id', 'N', 10)
        w.field('hotel_name', 'C', 100)
        w.field('straight_m', 'N', 10, 1)
        w.field('road_m', 'N', 10, 1)
        w.field('segments', 'N', 5)
        w.field('detour', 'N', 5, 2)

        for route in routes:
            if route.route_coords:
                # Handle both LineString and MultiLineString
                if isinstance(route.route_coords[0], list) and isinstance(route.route_coords[0][0], list):
                    # MultiLineString - flatten to single list of coords
                    all_coords = []
                    for line in route.route_coords:
                        all_coords.extend(line)
                    coords = all_coords
                else:
                    coords = route.route_coords

                # Write polyline
                w.line([coords])

                # Write attributes
                detour = route.road_distance_m / route.straight_distance_m if route.straight_distance_m > 0 else 0
                w.record(
                    route.hotel_id,
                    route.hotel_name[:100],
                    round(route.straight_distance_m, 1),
                    round(route.road_distance_m, 1),
                    route.road_segments,
                    round(detour, 2)
                )

        w.close()

        # Create .prj file for coordinate system (WGS84)
        prj_content = 'GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137,298.257223563]],PRIMEM["Greenwich",0],UNIT["Degree",0.017453292519943295]]'
        with open(shp_path + ".prj", "w") as prj:
            prj.write(prj_content)

        print(f"Shapefile exported to: {shp_path}.shp")

        # Also create a point shapefile for the POI
        poi_shp_path = os.path.join(output_dir, "poi_location")
        w_poi = shapefile.Writer(poi_shp_path, shapeType=shapefile.POINT)
        w_poi.field('name', 'C', 50)
        w_poi.field('lat', 'N', 12, 6)
        w_poi.field('lon', 'N', 12, 6)
        w_poi.field('hotels', 'N', 5)
        w_poi.point(poi_lon, poi_lat)
        w_poi.record('Point of Interest', poi_lat, poi_lon, len(routes))
        w_poi.close()

        with open(poi_shp_path + ".prj", "w") as prj:
            prj.write(prj_content)

        print(f"POI shapefile exported to: {poi_shp_path}.shp")

    def export_to_geojson(self, routes: List[Route], poi_lat: float, poi_lon: float, output_dir: str):
        """Export routes to GeoJSON format."""
        os.makedirs(output_dir, exist_ok=True)

        features = []

        # Add POI as a point feature
        features.append({
            "type": "Feature",
            "properties": {
                "type": "poi",
                "name": "Point of Interest",
                "lat": poi_lat,
                "lon": poi_lon,
                "hotels_in_range": len(routes)
            },
            "geometry": {
                "type": "Point",
                "coordinates": [poi_lon, poi_lat]
            }
        })

        # Add routes as line features
        for route in routes:
            if route.route_coords:
                # Determine geometry type
                if isinstance(route.route_coords[0], list) and isinstance(route.route_coords[0][0], list):
                    geom_type = "MultiLineString"
                    coords = route.route_coords
                else:
                    geom_type = "LineString"
                    coords = route.route_coords

                detour = route.road_distance_m / route.straight_distance_m if route.straight_distance_m > 0 else 0

                features.append({
                    "type": "Feature",
                    "properties": {
                        "type": "route",
                        "hotel_id": route.hotel_id,
                        "hotel_name": route.hotel_name,
                        "straight_distance_m": round(route.straight_distance_m, 1),
                        "road_distance_m": round(route.road_distance_m, 1),
                        "road_segments": route.road_segments,
                        "detour_ratio": round(detour, 2)
                    },
                    "geometry": {
                        "type": geom_type,
                        "coordinates": coords
                    }
                })

        geojson = {
            "type": "FeatureCollection",
            "name": "routes_from_poi",
            "crs": {
                "type": "name",
                "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"}
            },
            "features": features
        }

        output_path = os.path.join(output_dir, "routes_from_poi.geojson")
        with open(output_path, "w") as f:
            json.dump(geojson, f, indent=2)

        print(f"GeoJSON exported to: {output_path}")


def generate_routes_from_click(lat: float, lon: float, radius_km: float = 5.0, output_dir: str = None):
    """
    Convenience function to generate routes from a clicked point.

    Args:
        lat: Latitude of the clicked point
        lon: Longitude of the clicked point
        radius_km: Search radius in kilometers (default: 5km)
        output_dir: Output directory for shapefiles (default: ./output/routes_<lat>_<lon>)

    Returns:
        List of Route objects
    """
    if output_dir is None:
        output_dir = f"./output/routes_{lat:.4f}_{lon:.4f}"

    generator = RouteGenerator()
    routes = generator.generate_routes_from_poi(
        lat=lat,
        lon=lon,
        radius_km=radius_km,
        output_dir=output_dir
    )

    if routes:
        print(f"\n=== Route Summary ===")
        print(f"POI Location: ({lat}, {lon})")
        print(f"Search Radius: {radius_km}km")
        print(f"Routes Generated: {len(routes)}")
        print(f"\nClosest hotels by road:")
        for i, route in enumerate(sorted(routes, key=lambda r: r.road_distance_m)[:10]):
            print(f"  {i+1}. {route.hotel_name}: {route.road_distance_m:.0f}m (straight: {route.straight_distance_m:.0f}m)")
        print(f"\nOutput files saved to: {output_dir}")

    return routes


# Example usage and CLI interface
if __name__ == "__main__":
    import sys

    if len(sys.argv) >= 3:
        # Usage: python route_generator.py <lat> <lon> [radius_km]
        lat = float(sys.argv[1])
        lon = float(sys.argv[2])
        radius_km = float(sys.argv[3]) if len(sys.argv) > 3 else 5.0

        routes = generate_routes_from_click(lat, lon, radius_km)
    else:
        # Default: Špindlerův Mlýn ski area
        print("Usage: python route_generator.py <lat> <lon> [radius_km]")
        print("\nRunning with default location (Špindlerův Mlýn)...")

        routes = generate_routes_from_click(
            lat=50.725,
            lon=15.61,
            radius_km=5.0
        )
