
import zipfile

zip_path = "data/TB_tickets_Nov25_Oct26.zip"

with zipfile.ZipFile(zip_path, "r") as z:
    monthly_files = sorted(
        name for name in z.namelist()
        if name.startswith("TB_tickets_")
        and name.endswith(".csv")
    )

print("MONTHLY FILES")

for file in monthly_files:
    print(file)

print("\nTotal monthly files:", len(monthly_files))

if len(monthly_files) != 13:
    raise ValueError("Expected exactly 13 monthly files")
