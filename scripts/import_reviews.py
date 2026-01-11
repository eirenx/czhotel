#!/usr/bin/env python3
"""
Import hotel reviews from HotelRecCzech.txt and calculate ratings.
"""

import sys
import os
import json
import psycopg2
from psycopg2.extras import execute_values
from datetime import datetime

# Add parent directory to path to import config
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src', 'czechia_hotels'))
from config import DatabaseConfig


def import_reviews():
    """Import reviews from JSON lines file into database."""

    # Get database connection
    config = DatabaseConfig()
    conn = psycopg2.connect(config.get_connection_string())
    cur = conn.cursor()

    print("Connected to database")

    # Drop existing reviews table if it exists
    print("Dropping existing reviews table...")
    cur.execute("DROP TABLE IF EXISTS reviews CASCADE")
    cur.execute("DROP TABLE IF EXISTS hotel_ratings CASCADE")
    cur.execute("DROP TABLE IF EXISTS hotel_yearly_ratings CASCADE")

    # Create reviews table
    print("Creating reviews table...")
    cur.execute("""
        CREATE TABLE reviews (
            id SERIAL PRIMARY KEY,
            hotel_url TEXT NOT NULL,
            author TEXT,
            date DATE,
            rating FLOAT,
            title TEXT,
            review_text TEXT,
            rooms_rating FLOAT,
            service_rating FLOAT,
            cleanliness_rating FLOAT,
            sleep_quality_rating FLOAT,
            location_rating FLOAT,
            value_rating FLOAT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Create indexes
    print("Creating indexes...")
    cur.execute("CREATE INDEX idx_reviews_hotel_url ON reviews(hotel_url)")
    cur.execute("CREATE INDEX idx_reviews_date ON reviews(date)")
    cur.execute("CREATE INDEX idx_reviews_rating ON reviews(rating)")

    # Create hotel_ratings table for aggregated data
    print("Creating hotel_ratings table...")
    cur.execute("""
        CREATE TABLE hotel_ratings (
            hotel_id INTEGER PRIMARY KEY REFERENCES hotels(id),
            hotel_url TEXT UNIQUE NOT NULL,
            avg_rating FLOAT,
            total_reviews INTEGER,
            five_star INTEGER DEFAULT 0,
            four_star INTEGER DEFAULT 0,
            three_star INTEGER DEFAULT 0,
            two_star INTEGER DEFAULT 0,
            one_star INTEGER DEFAULT 0,
            latest_review_date DATE,
            rating_trend TEXT,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Create yearly ratings table for evolution tracking
    print("Creating hotel_yearly_ratings table...")
    cur.execute("""
        CREATE TABLE hotel_yearly_ratings (
            id SERIAL PRIMARY KEY,
            hotel_url TEXT NOT NULL,
            year INTEGER NOT NULL,
            avg_rating FLOAT,
            review_count INTEGER,
            UNIQUE(hotel_url, year)
        )
    """)
    cur.execute("CREATE INDEX idx_yearly_ratings_hotel ON hotel_yearly_ratings(hotel_url)")
    cur.execute("CREATE INDEX idx_yearly_ratings_year ON hotel_yearly_ratings(year)")

    conn.commit()

    # Find the reviews file
    reviews_path = os.path.join(
        os.path.dirname(__file__),
        '..',
        'data',
        'HotelRecCzech.txt'
    )

    if not os.path.exists(reviews_path):
        print(f"Error: Reviews file not found at {reviews_path}")
        sys.exit(1)

    print(f"Reading reviews from {reviews_path}...")

    # Read and import reviews
    reviews_data = []
    line_count = 0
    error_count = 0

    with open(reviews_path, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, start=1):
            line_count += 1
            try:
                review = json.loads(line.strip())

                # Extract property ratings if available
                property_dict = review.get('property_dict', {})

                # Parse date
                date_str = review.get('date', '')
                try:
                    review_date = datetime.fromisoformat(date_str.replace('T00:00:00', '')).date()
                except:
                    review_date = None

                reviews_data.append((
                    review.get('hotel_url', ''),
                    review.get('author', ''),
                    review_date,
                    float(review.get('rating', 0)) if review.get('rating') else None,
                    review.get('title', ''),
                    review.get('text', ''),
                    float(property_dict.get('rooms', 0)) if property_dict.get('rooms') else None,
                    float(property_dict.get('service', 0)) if property_dict.get('service') else None,
                    float(property_dict.get('cleanliness', 0)) if property_dict.get('cleanliness') else None,
                    float(property_dict.get('sleep quality', 0)) if property_dict.get('sleep quality') else None,
                    float(property_dict.get('location', 0)) if property_dict.get('location') else None,
                    float(property_dict.get('value', 0)) if property_dict.get('value') else None,
                ))

            except json.JSONDecodeError as e:
                error_count += 1
                if error_count <= 5:
                    print(f"Warning: JSON error on line {line_num}: {e}")
                continue
            except Exception as e:
                error_count += 1
                if error_count <= 5:
                    print(f"Warning: Error processing line {line_num}: {e}")
                continue

    print(f"Processed {line_count} lines, found {len(reviews_data)} valid reviews")
    if error_count > 0:
        print(f"Skipped {error_count} lines due to errors")

    print(f"Importing {len(reviews_data)} reviews...")

    # Insert reviews in batches
    execute_values(
        cur,
        """
        INSERT INTO reviews (
            hotel_url, author, date, rating, title, review_text,
            rooms_rating, service_rating, cleanliness_rating,
            sleep_quality_rating, location_rating, value_rating
        ) VALUES %s
        """,
        reviews_data,
        page_size=1000
    )

    conn.commit()

    # Calculate average ratings per hotel
    print("Calculating average ratings per hotel...")
    cur.execute("""
        INSERT INTO hotel_ratings (hotel_id, hotel_url, avg_rating, total_reviews,
                                    five_star, four_star, three_star, two_star, one_star,
                                    latest_review_date, rating_trend)
        SELECT
            h.id,
            r.hotel_url,
            ROUND(AVG(r.rating)::numeric, 2)::float as avg_rating,
            COUNT(*)::integer as total_reviews,
            COUNT(*) FILTER (WHERE r.rating >= 4.5)::integer as five_star,
            COUNT(*) FILTER (WHERE r.rating >= 3.5 AND r.rating < 4.5)::integer as four_star,
            COUNT(*) FILTER (WHERE r.rating >= 2.5 AND r.rating < 3.5)::integer as three_star,
            COUNT(*) FILTER (WHERE r.rating >= 1.5 AND r.rating < 2.5)::integer as two_star,
            COUNT(*) FILTER (WHERE r.rating < 1.5)::integer as one_star,
            MAX(r.date) as latest_review_date,
            CASE
                WHEN AVG(CASE WHEN r.date >= CURRENT_DATE - INTERVAL '1 year' THEN r.rating END) >
                     AVG(CASE WHEN r.date < CURRENT_DATE - INTERVAL '1 year' THEN r.rating END)
                THEN 'improving'
                WHEN AVG(CASE WHEN r.date >= CURRENT_DATE - INTERVAL '1 year' THEN r.rating END) <
                     AVG(CASE WHEN r.date < CURRENT_DATE - INTERVAL '1 year' THEN r.rating END)
                THEN 'declining'
                ELSE 'stable'
            END as rating_trend
        FROM reviews r
        JOIN hotels h ON h.url LIKE '%' || r.hotel_url
        WHERE r.rating IS NOT NULL
        GROUP BY h.id, r.hotel_url
    """)

    # Calculate yearly ratings for evolution
    print("Calculating yearly rating evolution...")
    cur.execute("""
        INSERT INTO hotel_yearly_ratings (hotel_url, year, avg_rating, review_count)
        SELECT
            hotel_url,
            EXTRACT(YEAR FROM date)::integer as year,
            ROUND(AVG(rating)::numeric, 2)::float as avg_rating,
            COUNT(*)::integer as review_count
        FROM reviews
        WHERE rating IS NOT NULL AND date IS NOT NULL
        GROUP BY hotel_url, EXTRACT(YEAR FROM date)
        ORDER BY hotel_url, year
    """)

    conn.commit()

    # Get statistics
    cur.execute("SELECT COUNT(*) FROM reviews")
    total_reviews = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM hotel_ratings")
    hotels_with_ratings = cur.fetchone()[0]

    cur.execute("SELECT AVG(avg_rating) FROM hotel_ratings")
    overall_avg = cur.fetchone()[0]

    cur.execute("""
        SELECT COUNT(*)
        FROM hotel_ratings
        WHERE avg_rating >= 4.5
    """)
    excellent_hotels = cur.fetchone()[0]

    print("\n" + "="*60)
    print("Import completed successfully!")
    print("="*60)
    print(f"Total reviews imported: {total_reviews}")
    print(f"Hotels with ratings: {hotels_with_ratings}")
    print(f"Overall average rating: {overall_avg:.2f}/5.0")
    print(f"Excellent hotels (≥4.5): {excellent_hotels}")
    print("="*60)

    # Show top rated hotels
    print("\nTop 10 highest rated hotels (minimum 10 reviews):")
    cur.execute("""
        SELECT h.hotel_name, h.city, hr.avg_rating, hr.total_reviews
        FROM hotel_ratings hr
        JOIN hotels h ON h.id = hr.hotel_id
        WHERE hr.total_reviews >= 10
        ORDER BY hr.avg_rating DESC, hr.total_reviews DESC
        LIMIT 10
    """)
    for row in cur.fetchall():
        print(f"  {row[0]} ({row[1]}): {row[2]:.2f} ⭐ ({row[3]} reviews)")

    # Show rating distribution
    print("\nRating distribution:")
    cur.execute("""
        SELECT
            SUM(five_star) as five_star,
            SUM(four_star) as four_star,
            SUM(three_star) as three_star,
            SUM(two_star) as two_star,
            SUM(one_star) as one_star
        FROM hotel_ratings
    """)
    dist = cur.fetchone()
    print(f"  ⭐⭐⭐⭐⭐ (5 stars): {dist[0]}")
    print(f"  ⭐⭐⭐⭐   (4 stars): {dist[1]}")
    print(f"  ⭐⭐⭐     (3 stars): {dist[2]}")
    print(f"  ⭐⭐       (2 stars): {dist[3]}")
    print(f"  ⭐         (1 star):  {dist[4]}")

    cur.close()
    conn.close()

    print("\n✅ Reviews imported! You can now see ratings on the map.")


if __name__ == "__main__":
    try:
        import_reviews()
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
