-- Create hotels table from geocoded TSV data
-- This replaces the OSM data with TripAdvisor hotel data

-- Drop table if exists
DROP TABLE IF EXISTS hotels CASCADE;

-- Create hotels table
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
);

-- Create indexes for better query performance
CREATE INDEX idx_hotels_city ON hotels(city);
CREATE INDEX idx_hotels_region ON hotels(region);
CREATE INDEX idx_hotels_name ON hotels(hotel_name);
CREATE INDEX idx_hotels_geometry ON hotels USING GIST(geometry);
CREATE INDEX idx_hotels_url ON hotels(url);

-- Create a temporary table to load the TSV data
CREATE TEMP TABLE temp_hotels (
    url TEXT,
    hotel_name TEXT,
    city TEXT,
    region TEXT,
    query TEXT,
    lat TEXT,
    lon TEXT,
    formatted_address TEXT,
    place_id TEXT,
    location_type TEXT,
    partial_match TEXT,
    types TEXT,
    status TEXT,
    error_message TEXT,
    source TEXT
);

-- Copy data from TSV file (adjust path as needed)
\COPY temp_hotels FROM '/Users/otichy/czechia-hotels-postgis/data/geocoded_google.tsv' WITH (FORMAT csv, DELIMITER E'\t', HEADER true, NULL '');

-- Insert data into hotels table with proper type conversion
INSERT INTO hotels (
    url, hotel_name, city, region, query,
    lat, lon, formatted_address, place_id,
    location_type, partial_match, types,
    status, error_message, source, geometry
)
SELECT
    url,
    hotel_name,
    city,
    region,
    query,
    NULLIF(lat, '')::DOUBLE PRECISION,
    NULLIF(lon, '')::DOUBLE PRECISION,
    formatted_address,
    place_id,
    location_type,
    partial_match,
    types,
    status,
    error_message,
    source,
    CASE
        WHEN lat IS NOT NULL AND lon IS NOT NULL AND lat != '' AND lon != ''
        THEN ST_SetSRID(ST_MakePoint(NULLIF(lon, '')::DOUBLE PRECISION, NULLIF(lat, '')::DOUBLE PRECISION), 4326)
        ELSE NULL
    END as geometry
FROM temp_hotels
WHERE status = 'OK' AND lat IS NOT NULL AND lon IS NOT NULL AND lat != '' AND lon != '';

-- Drop temporary table
DROP TABLE temp_hotels;

-- Display statistics
SELECT
    COUNT(*) as total_hotels,
    COUNT(DISTINCT city) as cities,
    COUNT(DISTINCT region) as regions,
    COUNT(*) FILTER (WHERE lat IS NOT NULL AND lon IS NOT NULL) as with_coordinates
FROM hotels;

-- Show sample data
SELECT
    id, hotel_name, city, region, lat, lon
FROM hotels
LIMIT 5;
