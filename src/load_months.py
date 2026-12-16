
import zipfile
import duckdb

from validate_data import validate_month

zip_path = "data/raw/TB_tickets_Nov25_Oct26.zip"

con = duckdb.connect("data/civicpulse_nov25_v2.duckdb")

with zipfile.ZipFile(zip_path, "r") as z:
    monthly_files = sorted(
        name for name in z.namelist()
        if name.startswith("TB_tickets_")
        and name.endswith(".csv")
    )

if len(monthly_files) != 12:
    raise ValueError("Expected 12 monthly files")

# Initially load only the first two files
files_to_load = monthly_files[:2]

for csv_name in files_to_load:
    print(f"\nLoading: {csv_name}")
    validate_month(csv_name, con)

con.close()
