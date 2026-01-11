# Hotel Reviews & Ratings Guide

This guide explains how to import and use TripAdvisor reviews data with rating visualizations.

## Quick Start

### Import Reviews

```bash
# Run the reviews import script
poetry run python scripts/import_reviews.py
```

This will:
1. Create `reviews`, `hotel_ratings`, and `hotel_yearly_ratings` tables
2. Import all reviews from `HotelRecCzech.txt`
3. Calculate average ratings per hotel
4. Calculate rating evolution by year
5. Determine rating trends (improving/declining/stable)

## Features Added

### 1. Color-Coded Map Markers

Hotels are now color-coded based on their ratings:
- **Green** (≥4.5⭐): Excellent hotels
- **Blue** (≥4.0⭐): Very good hotels
- **Orange** (≥3.5⭐): Good hotels
- **Light Red** (≥3.0⭐): Fair hotels
- **Red** (<3.0⭐): Poor hotels
- **Gray**: No rating yet

### 2. Enhanced Hotel Information

Map popups now show:
- Average rating with stars (e.g., "4.5/5.0 ⭐⭐⭐⭐⭐")
- Total number of reviews
- Rating trend (📈 Improving / 📉 Declining / ➡️ Stable)

### 3. Rating Evolution Graphs

Click "View rating history" on any hotel card to see:
- Line chart showing rating evolution over time
- Dual y-axis chart with:
  - Average rating per year (left axis)
  - Number of reviews per year (right axis)
- Interactive Chart.js visualization

## Database Schema

### Reviews Table

```sql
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
);
```

### Hotel Ratings Table (Aggregated)

```sql
CREATE TABLE hotel_ratings (
    hotel_id INTEGER PRIMARY KEY,
    hotel_url TEXT UNIQUE NOT NULL,
    avg_rating FLOAT,
    total_reviews INTEGER,
    five_star INTEGER,
    four_star INTEGER,
    three_star INTEGER,
    two_star INTEGER,
    one_star INTEGER,
    latest_review_date DATE,
    rating_trend TEXT,  -- 'improving', 'declining', or 'stable'
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### Hotel Yearly Ratings Table (Evolution)

```sql
CREATE TABLE hotel_yearly_ratings (
    id SERIAL PRIMARY KEY,
    hotel_url TEXT NOT NULL,
    year INTEGER NOT NULL,
    avg_rating FLOAT,
    review_count INTEGER,
    UNIQUE(hotel_url, year)
);
```

## Rating Calculation Logic

### Average Rating
- Calculated from all reviews for each hotel
- Rounded to 2 decimal places
- Stored in `hotel_ratings.avg_rating`

### Rating Distribution
- Reviews categorized into 5 groups:
  - 5-star: rating ≥ 4.5
  - 4-star: 3.5 ≤ rating < 4.5
  - 3-star: 2.5 ≤ rating < 3.5
  - 2-star: 1.5 ≤ rating < 2.5
  - 1-star: rating < 1.5

### Rating Trend
Compares recent vs. older reviews:
- **Improving**: Recent year avg > older years avg
- **Declining**: Recent year avg < older years avg
- **Stable**: Similar averages

## API Endpoints

### Get Rating Evolution

```http
GET /hotel/<hotel_id>/rating-evolution
```

Response:
```json
{
  "success": true,
  "evolution": [
    {
      "year": 2018,
      "avg_rating": 4.5,
      "review_count": 25
    },
    {
      "year": 2019,
      "avg_rating": 4.7,
      "review_count": 30
    }
  ]
}
```

## Query Examples

### Get Top Rated Hotels

```sql
SELECT h.hotel_name, h.city, hr.avg_rating, hr.total_reviews
FROM hotel_ratings hr
JOIN hotels h ON h.id = hr.hotel_id
WHERE hr.total_reviews >= 10
ORDER BY hr.avg_rating DESC, hr.total_reviews DESC
LIMIT 10;
```

### Get Hotels with Improving Ratings

```sql
SELECT h.hotel_name, h.city, hr.avg_rating, hr.total_reviews
FROM hotel_ratings hr
JOIN hotels h ON h.id = hr.hotel_id
WHERE hr.rating_trend = 'improving'
ORDER BY hr.avg_rating DESC;
```

### Get Rating Evolution for Specific Hotel

```sql
SELECT year, avg_rating, review_count
FROM hotel_yearly_ratings
WHERE hotel_url = 'Hotel_Review-g274707-d7375411-Reviews-Hotel_Golden_Crown-Prague_Bohemia.html'
ORDER BY year;
```

### Get Hotels by Rating Range

```sql
-- Excellent hotels (≥4.5)
SELECT h.hotel_name, h.city, hr.avg_rating
FROM hotel_ratings hr
JOIN hotels h ON h.id = hr.hotel_id
WHERE hr.avg_rating >= 4.5
ORDER BY hr.avg_rating DESC;
```

## Statistics After Import

Example output:
```
============================================================
Import completed successfully!
============================================================
Total reviews imported: 45,123
Hotels with ratings: 1,234
Overall average rating: 4.2/5.0
Excellent hotels (≥4.5): 456
============================================================

Top 10 highest rated hotels (minimum 10 reviews):
  Hotel Golden Crown (Prague): 4.8 ⭐ (125 reviews)
  Grandior Hotel (Prague): 4.7 ⭐ (98 reviews)
  ...

Rating distribution:
  ⭐⭐⭐⭐⭐ (5 stars): 12,345
  ⭐⭐⭐⭐   (4 stars): 18,567
  ⭐⭐⭐     (3 stars): 8,901
  ⭐⭐       (2 stars): 3,210
  ⭐         (1 star):  2,100
```

## UI Components

### Search Results Page

Each hotel card shows:
```
Hotel Name
City, Region

[Rating Box - Color Coded]
4.5/5.0 ⭐⭐⭐⭐⭐
125 reviews 📈 Improving
[View rating history]

Address: ...
[View on TripAdvisor] [Google Maps]
```

### Map Markers

Hover tooltip:
```
Hotel Name (4.5⭐)
```

Click popup:
```
Hotel Name
4.5/5.0 ⭐⭐⭐⭐⭐ 📈
125 reviews

City: Prague
Region: Bohemia
Address: ...
[View on TripAdvisor]
```

### Rating Evolution Chart

Modal dialog with:
- Hotel name in title
- Line chart showing:
  - Rating trend over years (teal line, left axis 0-5)
  - Review volume over years (orange line, right axis)
- Interactive hover tooltips
- Responsive design

## Troubleshooting

### No Reviews Imported

```bash
# Check file exists
ls -lh data/HotelRecCzech.txt

# Check file format (should be JSON lines)
head -1 data/HotelRecCzech.txt | python -m json.tool
```

### Ratings Not Showing

```bash
# Check if hotel_ratings table exists
psql -d geofabrik -c "\dt hotel_ratings"

# Check rating counts
psql -d geofabrik -c "SELECT COUNT(*) FROM hotel_ratings;"

# Check if hotels have ratings
psql -d geofabrik -c "
  SELECT COUNT(*) as with_ratings,
         (SELECT COUNT(*) FROM hotels) as total_hotels
  FROM hotels h
  JOIN hotel_ratings hr ON h.id = hr.hotel_id;
"
```

### URL Matching Issues

The import script matches hotels by URL pattern:
```sql
JOIN hotels h ON h.url LIKE '%' || r.hotel_url
```

If hotels don't match:
```sql
-- Check hotel URLs
SELECT url FROM hotels LIMIT 5;

-- Check review URLs
SELECT DISTINCT hotel_url FROM reviews LIMIT 5;

-- Manual match test
SELECT h.hotel_name, h.url, r.hotel_url
FROM hotels h
JOIN reviews r ON h.url LIKE '%' || r.hotel_url
LIMIT 5;
```

## Performance Tips

### Indexes

Already created by import script:
```sql
CREATE INDEX idx_reviews_hotel_url ON reviews(hotel_url);
CREATE INDEX idx_reviews_date ON reviews(date);
CREATE INDEX idx_reviews_rating ON reviews(rating);
CREATE INDEX idx_yearly_ratings_hotel ON hotel_yearly_ratings(hotel_url);
CREATE INDEX idx_yearly_ratings_year ON hotel_yearly_ratings(year);
```

### Query Optimization

```sql
-- Use EXPLAIN ANALYZE to check query performance
EXPLAIN ANALYZE
SELECT h.hotel_name, hr.avg_rating
FROM hotels h
JOIN hotel_ratings hr ON h.id = hr.hotel_id
WHERE hr.avg_rating >= 4.5;
```

## Updating Reviews

To update with new reviews:

1. Add new reviews to `HotelRecCzech.txt`
2. Re-run import script:
   ```bash
   poetry run python scripts/import_reviews.py
   ```

The script drops and recreates all tables, so it's a full reimport.

For incremental updates, modify the script to:
- Not drop existing tables
- Use `INSERT ... ON CONFLICT` for upserts
- Recalculate aggregations after insert

## Customization

### Change Rating Thresholds

Edit [app.py](src/czechia_hotels/app.py:66-79):
```python
if rating >= 4.5:
    color = 'green'  # Excellent
elif rating >= 4.0:
    color = 'blue'   # Very good
# etc...
```

### Add More Rating Categories

Update `hotel_ratings` table:
```sql
ALTER TABLE hotel_ratings
ADD COLUMN excellent_count INTEGER,
ADD COLUMN poor_count INTEGER;
```

### Custom Chart Colors

Edit [search.html](src/czechia_hotels/templates/search.html:187-195):
```javascript
borderColor: 'rgb(75, 192, 192)',  // Change line color
backgroundColor: 'rgba(75, 192, 192, 0.2)',  // Change fill
```

## Next Steps

Potential enhancements:
1. Add review text search
2. Show recent reviews in popups
3. Filter map by rating range
4. Add sentiment analysis
5. Show rating comparison with city average
6. Export ratings to CSV
7. Add user review submission form
8. Create rating heatmap by region

## Resources

- Chart.js Documentation: https://www.chartjs.org/
- Bootstrap Modal: https://getbootstrap.com/docs/5.3/components/modal/
- PostgreSQL Aggregation: https://www.postgresql.org/docs/current/functions-aggregate.html
