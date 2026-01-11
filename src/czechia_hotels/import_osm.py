"""Script to download and import OpenStreetMap data for Czech Republic hotels."""

import os
import subprocess
import sys
from pathlib import Path
import requests
from dotenv import load_dotenv

load_dotenv()


class OSMImporter:
    """Handles downloading and importing OSM data into PostGIS."""

    def __init__(self):
        self.data_dir = Path("data")
        self.osm_file = self.data_dir / "czech-republic-latest.osm.pbf"
        self.geofabrik_url = "https://download.geofabrik.de/europe/czech-republic-latest.osm.pbf"

        # Database connection details
        self.db_name = os.getenv("DB_NAME", "geofabrik")
        self.db_user = os.getenv("DB_USER", "otichy")
        self.db_host = os.getenv("DB_HOST", "localhost")
        self.db_port = os.getenv("DB_PORT", "5432")
        self.db_password = os.getenv("DB_PASSWORD", "")

    def create_data_directory(self):
        """Create data directory if it doesn't exist."""
        self.data_dir.mkdir(exist_ok=True)
        print(f"✓ Data directory ready: {self.data_dir}")

    def download_osm_data(self):
        """Download OSM data from Geofabrik."""
        if self.osm_file.exists():
            print(f"✓ OSM file already exists: {self.osm_file}")
            response = input("Download again? (y/N): ")
            if response.lower() != 'y':
                return

        print(f"Downloading OSM data from Geofabrik...")
        print(f"URL: {self.geofabrik_url}")

        response = requests.get(self.geofabrik_url, stream=True)
        response.raise_for_status()

        total_size = int(response.headers.get('content-length', 0))
        block_size = 8192
        downloaded = 0

        with open(self.osm_file, 'wb') as f:
            for chunk in response.iter_content(block_size):
                f.write(chunk)
                downloaded += len(chunk)
                if total_size > 0:
                    progress = (downloaded / total_size) * 100
                    print(f"\rProgress: {progress:.1f}%", end='', flush=True)

        print(f"\n✓ Downloaded: {self.osm_file} ({downloaded / 1024 / 1024:.1f} MB)")

    def check_osm2pgsql(self):
        """Check if osm2pgsql is installed."""
        try:
            result = subprocess.run(
                ["osm2pgsql", "--version"],
                capture_output=True,
                text=True
            )
            print(f"✓ osm2pgsql found: {result.stdout.strip()}")
            return True
        except FileNotFoundError:
            print("✗ osm2pgsql not found!")
            print("Install with: brew install osm2pgsql")
            return False

    def import_to_postgis(self):
        """Import OSM data into PostGIS using osm2pgsql."""
        if not self.osm_file.exists():
            print(f"✗ OSM file not found: {self.osm_file}")
            return False

        print(f"\nImporting OSM data to PostGIS...")
        print(f"Database: {self.db_name}")
        print(f"This may take several minutes...\n")

        # Build osm2pgsql command
        cmd = [
            "osm2pgsql",
            "-d", self.db_name,
            "-U", self.db_user,
            "-H", self.db_host,
            "-P", self.db_port,
            "--hstore",  # Store all tags in hstore
            "--slim",    # Use slim mode for updates
            "-C", "2000",  # Cache size in MB
            str(self.osm_file)
        ]

        # Set password if provided
        env = os.environ.copy()
        if self.db_password:
            env["PGPASSWORD"] = self.db_password

        try:
            result = subprocess.run(
                cmd,
                env=env,
                check=True
            )
            print("\n✓ Import completed successfully!")
            return True
        except subprocess.CalledProcessError as e:
            print(f"\n✗ Import failed: {e}")
            return False

    def verify_import(self):
        """Verify that data was imported by checking hotel count."""
        import psycopg2
        from config import DatabaseConfig

        config = DatabaseConfig()

        try:
            conn = psycopg2.connect(config.get_connection_string())
            cur = conn.cursor()

            # Check hotels in points
            cur.execute("""
                SELECT COUNT(*)
                FROM planet_osm_point
                WHERE tags->'tourism' = 'hotel'
            """)
            point_count = cur.fetchone()[0]

            # Check hotels in polygons
            cur.execute("""
                SELECT COUNT(*)
                FROM planet_osm_polygon
                WHERE tourism = 'hotel'
            """)
            polygon_count = cur.fetchone()[0]

            total = point_count + polygon_count

            print(f"\n✓ Verification complete:")
            print(f"  - Hotels (points): {point_count}")
            print(f"  - Hotels (polygons): {polygon_count}")
            print(f"  - Total hotels: {total}")

            cur.close()
            conn.close()

            return True
        except Exception as e:
            print(f"\n✗ Verification failed: {e}")
            return False

    def run(self):
        """Run the complete import process."""
        print("=" * 60)
        print("OpenStreetMap Data Importer for Czech Republic Hotels")
        print("=" * 60)
        print()

        # Step 1: Check osm2pgsql
        if not self.check_osm2pgsql():
            return False

        # Step 2: Create data directory
        self.create_data_directory()

        # Step 3: Download OSM data
        try:
            self.download_osm_data()
        except Exception as e:
            print(f"\n✗ Download failed: {e}")
            return False

        # Step 4: Import to PostGIS
        if not self.import_to_postgis():
            return False

        # Step 5: Verify import
        self.verify_import()

        print("\n" + "=" * 60)
        print("Import process completed!")
        print("=" * 60)

        return True


if __name__ == "__main__":
    importer = OSMImporter()
    success = importer.run()
    sys.exit(0 if success else 1)
