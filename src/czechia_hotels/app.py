"""Flask application to display Czech Republic hotels on a map."""

from flask import Flask, render_template, jsonify, request, send_file
import folium
from folium.plugins import MarkerCluster
from models import HotelRepository
from route_generator import RouteGenerator
import os
import zipfile
import tempfile

app = Flask(__name__)
hotel_repo = HotelRepository()
route_generator = RouteGenerator()


@app.route('/')
def index():
    """Main page with hotel map."""
    try:
        # Check if filters are enabled
        with_evolution = request.args.get('with_evolution', 'false').lower() == 'true'
        show_areas = request.args.get('show_areas', 'false').lower() == 'true'

        # Get statistics
        stats = hotel_repo.get_hotel_statistics()

        # Create map centered on Czech Republic
        czechia_map = folium.Map(
            location=[49.8175, 15.4730],  # Center of Czech Republic
            zoom_start=8,
            tiles='OpenStreetMap'
        )

        # Add hotel area polygons if enabled
        if show_areas:
            import json
            areas = hotel_repo.get_hotel_areas()
            for area in areas:
                if area.get('geom_geojson'):
                    # Color based on average rating
                    avg_rating = area.get('avg_rating') or 0
                    if avg_rating >= 4.5:
                        fill_color = '#28a745'  # Green - Excellent
                    elif avg_rating >= 4.0:
                        fill_color = '#007bff'  # Blue - Very Good
                    elif avg_rating >= 3.5:
                        fill_color = '#fd7e14'  # Orange - Good
                    elif avg_rating >= 3.0:
                        fill_color = '#ffc107'  # Yellow - Fair
                    elif avg_rating > 0:
                        fill_color = '#dc3545'  # Red - Poor
                    else:
                        fill_color = '#6c757d'  # Gray - No rating

                    # Create popup for area
                    avg_rating_str = f"{area['avg_rating']:.2f}" if area['avg_rating'] else 'N/A'
                    avg_rating_short = f"{area['avg_rating']:.1f}" if area['avg_rating'] else 'N/A'
                    area_popup = f"""
                    <div style='width: 250px'>
                        <h4>{area['city']}</h4>
                        <p><strong>Hotels:</strong> {area['hotel_count']}</p>
                        <p><strong>Avg Rating:</strong> {avg_rating_str}/5.0</p>
                        <p><strong>Category:</strong> {area['rating_category']}</p>
                        <p><strong>Total Reviews:</strong> {area['total_reviews'] or 0:,}</p>
                        <hr>
                        <p><small>
                            Excellent: {area['excellent_count']} |
                            Very Good: {area['very_good_count']} |
                            Good: {area['good_count']}
                        </small></p>
                    </div>
                    """

                    # Add GeoJSON polygon
                    geojson_data = json.loads(area['geom_geojson'])
                    folium.GeoJson(
                        geojson_data,
                        style_function=lambda x, color=fill_color: {
                            'fillColor': color,
                            'color': color,
                            'weight': 2,
                            'fillOpacity': 0.3
                        },
                        popup=folium.Popup(area_popup, max_width=300),
                        tooltip=f"{area['city']}: {area['hotel_count']} hotels ({avg_rating_short})"
                    ).add_to(czechia_map)

        # Get hotels based on filter (limit to reasonable number for initial load)
        if with_evolution:
            hotels = hotel_repo.get_all_hotels_with_evolution(limit=1000)
        else:
            hotels = hotel_repo.get_all_hotels(limit=1000)

        # Create marker cluster for better performance
        marker_cluster = MarkerCluster().add_to(czechia_map)

        # Add markers for each hotel
        for hotel in hotels:
            if hotel['lat'] and hotel['lon']:
                # Create popup content with ratings
                popup_html = f"""
                <div style='width: 300px'>
                    <h4>{hotel['name']}</h4>
                """

                # Add rating if available
                if hotel.get('avg_rating'):
                    rating = float(hotel['avg_rating'])
                    stars = '⭐' * int(round(rating))
                    trend_emoji = {'improving': '📈', 'declining': '📉', 'stable': '➡️'}.get(hotel.get('rating_trend'), '')
                    popup_html += f"<p style='font-size: 16px;'><strong>{rating:.1f}/5.0</strong> {stars} {trend_emoji}</p>"
                    if hotel.get('total_reviews'):
                        popup_html += f"<p style='color: #666;'><small>{hotel['total_reviews']} reviews</small></p>"
                    # Add button to view rating history
                    escaped_name = hotel["name"].replace("'", "\\'")
                    popup_html += f"""
                    <button onclick='parent.showMapRatingEvolution({hotel["id"]}, "{escaped_name}");'
                            style='background: #007bff; color: white; border: none; padding: 5px 10px; border-radius: 3px; cursor: pointer; font-size: 12px; margin-bottom: 10px;'>
                        <i class='fas fa-chart-line'></i> View Rating History
                    </button>
                    """

                if hotel.get('city'):
                    popup_html += f"<p><strong>City:</strong> {hotel['city']}</p>"

                if hotel.get('region'):
                    popup_html += f"<p><strong>Region:</strong> {hotel['region']}</p>"

                if hotel.get('address'):
                    popup_html += f"<p><strong>Address:</strong><br><small>{hotel['address']}</small></p>"

                if hotel.get('url'):
                    popup_html += f"<p><a href='{hotel['url']}' target='_blank'>View on TripAdvisor</a></p>"

                popup_html += "</div>"

                # Color code markers based on rating
                if hotel.get('avg_rating'):
                    rating = float(hotel['avg_rating'])
                    if rating >= 4.5:
                        color = 'green'  # Excellent
                    elif rating >= 4.0:
                        color = 'blue'   # Very good
                    elif rating >= 3.5:
                        color = 'orange' # Good
                    elif rating >= 3.0:
                        color = 'lightred' # Fair
                    else:
                        color = 'red'    # Poor
                else:
                    color = 'gray'  # No rating

                # Create tooltip with rating
                tooltip_text = hotel['name']
                if hotel.get('avg_rating'):
                    tooltip_text += f" ({hotel['avg_rating']:.1f}⭐)"

                folium.Marker(
                    location=[hotel['lat'], hotel['lon']],
                    popup=folium.Popup(popup_html, max_width=350),
                    tooltip=tooltip_text,
                    icon=folium.Icon(color=color, icon='hotel', prefix='fa')
                ).add_to(marker_cluster)

        # Get map HTML
        map_html = czechia_map._repr_html_()

        return render_template(
            'index.html',
            map_html=map_html,
            stats=stats,
            hotel_count=len(hotels),
            with_evolution=with_evolution,
            show_areas=show_areas
        )

    except Exception as e:
        return render_template('error.html', error=str(e)), 500


@app.route('/api/hotels')
def api_hotels():
    """API endpoint to get hotels as JSON."""
    try:
        limit = request.args.get('limit', 1000, type=int)
        search = request.args.get('search', '', type=str)

        if search:
            hotels = hotel_repo.search_hotels_by_name(search, limit)
        else:
            hotels = hotel_repo.get_all_hotels(limit)

        return jsonify({
            'success': True,
            'count': len(hotels),
            'hotels': hotels
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/hotel-areas')
def api_hotel_areas():
    """API endpoint to get hotel areas as GeoJSON."""
    try:
        areas = hotel_repo.get_hotel_areas()

        features = []
        for area in areas:
            if area.get('geom_geojson'):
                import json
                feature = {
                    'type': 'Feature',
                    'properties': {
                        'id': area['id'],
                        'city': area['city'],
                        'region': area['region'],
                        'hotel_count': area['hotel_count'],
                        'avg_rating': area['avg_rating'],
                        'min_rating': area['min_rating'],
                        'max_rating': area['max_rating'],
                        'total_reviews': area['total_reviews'],
                        'rating_category': area['rating_category'],
                        'pct_excellent': area['pct_excellent'],
                        'excellent_count': area['excellent_count'],
                        'very_good_count': area['very_good_count'],
                        'good_count': area['good_count'],
                        'fair_count': area['fair_count'],
                        'poor_count': area['poor_count'],
                        'area_km2': area['area_km2']
                    },
                    'geometry': json.loads(area['geom_geojson'])
                }
                features.append(feature)

        return jsonify({
            'type': 'FeatureCollection',
            'features': features
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/hotels/bbox')
def api_hotels_bbox():
    """API endpoint to get hotels within a bounding box."""
    try:
        min_lat = request.args.get('min_lat', type=float)
        min_lon = request.args.get('min_lon', type=float)
        max_lat = request.args.get('max_lat', type=float)
        max_lon = request.args.get('max_lon', type=float)
        limit = request.args.get('limit', 500, type=int)

        if None in [min_lat, min_lon, max_lat, max_lon]:
            return jsonify({
                'success': False,
                'error': 'Missing bounding box parameters'
            }), 400

        hotels = hotel_repo.get_hotels_in_bbox(
            min_lat, min_lon, max_lat, max_lon, limit
        )

        return jsonify({
            'success': True,
            'count': len(hotels),
            'hotels': hotels
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/stats')
def api_stats():
    """API endpoint to get hotel statistics."""
    try:
        stats = hotel_repo.get_hotel_statistics()
        return jsonify({
            'success': True,
            'stats': stats
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/search')
def search():
    """Search page for hotels."""
    search_term = request.args.get('q', '')
    with_evolution = request.args.get('with_evolution', 'false').lower() == 'true'

    if not search_term:
        return render_template('search.html', hotels=[], query='', with_evolution=with_evolution)

    try:
        hotels = hotel_repo.search_hotels_by_name(search_term)

        # Filter to only hotels with rating evolution if requested
        if with_evolution:
            filtered_hotels = []
            for hotel in hotels:
                evolution = hotel_repo.get_rating_evolution(hotel['id'])
                if evolution:
                    filtered_hotels.append(hotel)
            hotels = filtered_hotels

        # Get statistics
        stats = hotel_repo.get_hotel_statistics()

        return render_template('search.html', hotels=hotels, query=search_term, stats=stats, with_evolution=with_evolution)
    except Exception as e:
        return render_template('error.html', error=str(e)), 500


@app.route('/hotel/<int:hotel_id>/rating-evolution')
def rating_evolution(hotel_id):
    """Get rating evolution data for a hotel as JSON."""
    try:
        evolution = hotel_repo.get_rating_evolution(hotel_id)
        return jsonify({
            'success': True,
            'evolution': evolution
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/routes/generate', methods=['POST'])
def generate_routes():
    """
    Generate routes from a clicked point to nearby hotels.

    POST JSON body:
        lat: Latitude of the point
        lon: Longitude of the point
        radius_km: Search radius in kilometers (default: 5)

    Returns:
        GeoJSON with routes and shapefile download links
    """
    try:
        data = request.get_json()
        lat = float(data.get('lat'))
        lon = float(data.get('lon'))
        radius_km = float(data.get('radius_km', 5.0))

        # Generate output directory based on coordinates
        output_dir = os.path.join(
            os.path.dirname(__file__),
            'output',
            f'routes_{lat:.4f}_{lon:.4f}'
        )

        # Generate routes
        routes = route_generator.generate_routes_from_poi(
            lat=lat,
            lon=lon,
            radius_km=radius_km,
            output_dir=output_dir
        )

        if not routes:
            return jsonify({
                'success': False,
                'error': 'No routes could be generated. The location may be outside the routing network.'
            }), 404

        # Build response with route data
        route_data = []
        for route in sorted(routes, key=lambda r: r.road_distance_m):
            route_data.append({
                'hotel_id': route.hotel_id,
                'hotel_name': route.hotel_name,
                'straight_distance_m': round(route.straight_distance_m, 1),
                'road_distance_m': round(route.road_distance_m, 1),
                'road_segments': route.road_segments,
                'detour_ratio': round(route.road_distance_m / route.straight_distance_m, 2) if route.straight_distance_m > 0 else 0
            })

        return jsonify({
            'success': True,
            'poi': {'lat': lat, 'lon': lon},
            'radius_km': radius_km,
            'routes_count': len(routes),
            'routes': route_data,
            'files': {
                'geojson': f'/api/routes/download/{lat:.4f}/{lon:.4f}/geojson',
                'shapefile': f'/api/routes/download/{lat:.4f}/{lon:.4f}/shapefile'
            }
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/routes/download/<lat>/<lon>/<format>')
def download_routes(lat, lon, format):
    """Download generated routes in specified format."""
    try:
        output_dir = os.path.join(
            os.path.dirname(__file__),
            'output',
            f'routes_{lat}_{lon}'
        )

        if format == 'geojson':
            file_path = os.path.join(output_dir, 'routes_from_poi.geojson')
            if os.path.exists(file_path):
                return send_file(
                    file_path,
                    mimetype='application/geo+json',
                    as_attachment=True,
                    download_name=f'routes_{lat}_{lon}.geojson'
                )

        elif format == 'shapefile':
            # Create a zip file with all shapefile components
            zip_path = os.path.join(output_dir, 'routes_shapefile.zip')

            with zipfile.ZipFile(zip_path, 'w') as zf:
                for ext in ['.shp', '.shx', '.dbf', '.prj']:
                    for prefix in ['routes_from_poi', 'poi_location']:
                        file_path = os.path.join(output_dir, f'{prefix}{ext}')
                        if os.path.exists(file_path):
                            zf.write(file_path, f'{prefix}{ext}')

            return send_file(
                zip_path,
                mimetype='application/zip',
                as_attachment=True,
                download_name=f'routes_{lat}_{lon}_shapefile.zip'
            )

        return jsonify({'success': False, 'error': 'File not found'}), 404

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


if __name__ == '__main__':
    # Check if data is imported
    try:
        stats = hotel_repo.get_hotel_statistics()
        if stats['total'] == 0:
            print("\n" + "=" * 60)
            print("WARNING: No hotel data found in database!")
            print("Please run the import script first:")
            print("  python src/czechia_hotels/import_osm.py")
            print("=" * 60 + "\n")
    except Exception as e:
        print("\n" + "=" * 60)
        print("ERROR: Could not connect to database!")
        print(f"Error: {e}")
        print("\nMake sure:")
        print("  1. PostgreSQL is running")
        print("  2. Database 'geofabrik' exists")
        print("  3. PostGIS extension is enabled")
        print("  4. .env file is configured correctly")
        print("=" * 60 + "\n")

    app.run(debug=True, host='0.0.0.0', port=8080)
