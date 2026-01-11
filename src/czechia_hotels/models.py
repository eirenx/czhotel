"""Database models and query functions for hotels."""

import psycopg2
from psycopg2.extras import RealDictCursor
from typing import List, Dict, Optional, Tuple
from config import DatabaseConfig


class HotelRepository:
    """Repository for querying hotel data from PostGIS."""

    def __init__(self):
        self.config = DatabaseConfig()

    def get_connection(self):
        """Get database connection."""
        return psycopg2.connect(self.config.get_connection_string())

    def get_all_hotels(self, limit: int = 1000) -> List[Dict]:
        """
        Get all hotels from the database.

        Args:
            limit: Maximum number of hotels to return

        Returns:
            List of hotel dictionaries with id, name, lat, lon, url, city, region, and address
        """
        conn = self.get_connection()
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
            hr.rating_trend
        FROM hotels h
        LEFT JOIN hotel_ratings hr ON h.id = hr.hotel_id
        WHERE h.lat IS NOT NULL
          AND h.lon IS NOT NULL
          AND h.hotel_name IS NOT NULL
        ORDER BY h.hotel_name
        LIMIT %s
        """

        cur.execute(query, (limit,))
        results = cur.fetchall()

        cur.close()
        conn.close()

        # Convert to list of dicts
        hotels = []
        for row in results:
            hotel = dict(row)
            # Clean up None values
            for key, value in hotel.items():
                if value is None:
                    hotel[key] = ""
            hotels.append(hotel)

        return hotels

    def get_all_hotels_with_evolution(self, limit: int = 1000) -> List[Dict]:
        """
        Get all hotels that have rating evolution data available.

        Args:
            limit: Maximum number of hotels to return

        Returns:
            List of hotel dictionaries that have entries in hotel_yearly_ratings
        """
        conn = self.get_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)

        query = """
        SELECT DISTINCT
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
            hr.rating_trend
        FROM hotels h
        LEFT JOIN hotel_ratings hr ON h.id = hr.hotel_id
        INNER JOIN hotel_yearly_ratings hyr ON h.url LIKE '%%' || hyr.hotel_url
        WHERE h.lat IS NOT NULL
          AND h.lon IS NOT NULL
          AND h.hotel_name IS NOT NULL
        ORDER BY h.hotel_name
        LIMIT %s
        """

        cur.execute(query, (limit,))
        results = cur.fetchall()

        cur.close()
        conn.close()

        # Convert to list of dicts
        hotels = []
        for row in results:
            hotel = dict(row)
            # Clean up None values
            for key, value in hotel.items():
                if value is None:
                    hotel[key] = ""
            hotels.append(hotel)

        return hotels

    def search_hotels_by_name(self, search_term: str, limit: int = 100) -> List[Dict]:
        """
        Search hotels by name.

        Args:
            search_term: Search term for hotel name
            limit: Maximum number of results

        Returns:
            List of matching hotels
        """
        conn = self.get_connection()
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
            hr.rating_trend
        FROM hotels h
        LEFT JOIN hotel_ratings hr ON h.id = hr.hotel_id
        WHERE h.hotel_name ILIKE %s
          AND h.lat IS NOT NULL
          AND h.lon IS NOT NULL
        ORDER BY h.hotel_name
        LIMIT %s
        """

        search_pattern = f"%{search_term}%"
        cur.execute(query, (search_pattern, limit))
        results = cur.fetchall()

        cur.close()
        conn.close()

        return [dict(row) for row in results]

    def search_hotels_by_city(self, city: str, limit: int = 100) -> List[Dict]:
        """
        Search hotels by city.

        Args:
            city: City name
            limit: Maximum number of results

        Returns:
            List of matching hotels
        """
        conn = self.get_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)

        query = """
        SELECT
            id,
            url,
            hotel_name as name,
            city,
            region,
            lat,
            lon,
            formatted_address as address,
            place_id,
            source
        FROM hotels
        WHERE city ILIKE %s
          AND lat IS NOT NULL
          AND lon IS NOT NULL
        ORDER BY hotel_name
        LIMIT %s
        """

        search_pattern = f"%{city}%"
        cur.execute(query, (search_pattern, limit))
        results = cur.fetchall()

        cur.close()
        conn.close()

        return [dict(row) for row in results]

    def get_hotels_in_bbox(
        self,
        min_lat: float,
        min_lon: float,
        max_lat: float,
        max_lon: float,
        limit: int = 500
    ) -> List[Dict]:
        """
        Get hotels within a bounding box.

        Args:
            min_lat: Minimum latitude
            min_lon: Minimum longitude
            max_lat: Maximum latitude
            max_lon: Maximum longitude
            limit: Maximum number of hotels

        Returns:
            List of hotels in the bounding box
        """
        conn = self.get_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)

        query = """
        SELECT
            id,
            url,
            hotel_name as name,
            city,
            region,
            lat,
            lon,
            formatted_address as address,
            place_id,
            source
        FROM hotels
        WHERE lat BETWEEN %s AND %s
          AND lon BETWEEN %s AND %s
          AND lat IS NOT NULL
          AND lon IS NOT NULL
        LIMIT %s
        """

        cur.execute(query, (min_lat, max_lat, min_lon, max_lon, limit))
        results = cur.fetchall()

        cur.close()
        conn.close()

        return [dict(row) for row in results]

    def get_hotel_by_id(self, hotel_id: int) -> Optional[Dict]:
        """
        Get a specific hotel by ID.

        Args:
            hotel_id: Hotel ID

        Returns:
            Hotel dictionary or None if not found
        """
        conn = self.get_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)

        query = """
        SELECT
            id,
            url,
            hotel_name as name,
            city,
            region,
            lat,
            lon,
            formatted_address as address,
            place_id,
            location_type,
            types,
            source
        FROM hotels
        WHERE id = %s
        """

        cur.execute(query, (hotel_id,))
        result = cur.fetchone()

        cur.close()
        conn.close()

        return dict(result) if result else None

    def get_rating_evolution(self, hotel_id: int) -> List[Dict]:
        """
        Get rating evolution by year for a specific hotel.

        Args:
            hotel_id: Hotel ID

        Returns:
            List of yearly ratings
        """
        conn = self.get_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)

        query = """
        SELECT
            hyr.year,
            hyr.avg_rating,
            hyr.review_count
        FROM hotel_yearly_ratings hyr
        JOIN hotels h ON h.url LIKE '%%' || hyr.hotel_url
        WHERE h.id = %s
        ORDER BY hyr.year
        """

        cur.execute(query, (hotel_id,))
        results = cur.fetchall()

        cur.close()
        conn.close()

        return [dict(row) for row in results]

    def get_hotel_statistics(self) -> Dict:
        """Get statistics about hotels in the database."""
        conn = self.get_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)

        stats = {}

        # Total hotels
        cur.execute("SELECT COUNT(*) as total FROM hotels WHERE lat IS NOT NULL AND lon IS NOT NULL")
        stats['total'] = cur.fetchone()['total']

        # Hotels by city (top 10)
        cur.execute("""
            SELECT city, COUNT(*) as count
            FROM hotels
            WHERE city IS NOT NULL
              AND lat IS NOT NULL
              AND lon IS NOT NULL
            GROUP BY city
            ORDER BY count DESC
            LIMIT 10
        """)
        stats['by_city'] = [dict(row) for row in cur.fetchall()]

        # Hotels by region
        cur.execute("""
            SELECT region, COUNT(*) as count
            FROM hotels
            WHERE region IS NOT NULL
              AND lat IS NOT NULL
              AND lon IS NOT NULL
            GROUP BY region
            ORDER BY count DESC
        """)
        stats['by_region'] = [dict(row) for row in cur.fetchall()]

        # Hotels with names
        cur.execute("""
            SELECT COUNT(*) as with_names
            FROM hotels
            WHERE hotel_name IS NOT NULL
              AND hotel_name != ''
              AND lat IS NOT NULL
              AND lon IS NOT NULL
        """)
        stats['with_names'] = cur.fetchone()['with_names']

        # Total cities
        cur.execute("""
            SELECT COUNT(DISTINCT city) as total_cities
            FROM hotels
            WHERE city IS NOT NULL
        """)
        stats['total_cities'] = cur.fetchone()['total_cities']

        # Total regions
        cur.execute("""
            SELECT COUNT(DISTINCT region) as total_regions
            FROM hotels
            WHERE region IS NOT NULL
        """)
        stats['total_regions'] = cur.fetchone()['total_regions']

        cur.close()
        conn.close()

        return stats

    def get_hotel_areas(self) -> List[Dict]:
        """
        Get all hotel area polygons with statistics.

        Returns:
            List of area dictionaries with geometry as GeoJSON
        """
        conn = self.get_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)

        query = """
        SELECT
            id,
            city,
            hotel_count,
            avg_rating,
            min_rating,
            max_rating,
            total_reviews,
            five_star,
            four_star,
            three_star,
            two_star,
            one_star,
            excellent_count,
            very_good_count,
            good_count,
            fair_count,
            poor_count,
            rating_category,
            pct_excellent,
            area_km2,
            ST_AsGeoJSON(geom) as geom_geojson,
            ST_Y(centroid) as centroid_lat,
            ST_X(centroid) as centroid_lon
        FROM hotel_areas
        ORDER BY hotel_count DESC
        """

        cur.execute(query)
        results = cur.fetchall()

        cur.close()
        conn.close()

        return [dict(row) for row in results]
