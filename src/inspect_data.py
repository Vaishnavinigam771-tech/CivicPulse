
import zipfile
import pandas as pd

zip_path = "data/raw/TB_tickets_Nov25_Oct26.zip"
csv_name = "TB_tickets_2025_11.csv"

with zipfile.ZipFile(zip_path, "r") as z:
    with z.open(csv_name) as file:
        df = pd.read_csv(file)

print("First 5 rows:")
print(df.head())

print("\nColumn names:")
print(df.columns.tolist())

print("\nTotal rows and columns:")
print(df.shape)

print("\nData Types:")
print(df.dtypes)

print("\nMissing Values:")
print(df.isnull().sum())

print("\nDuplicate Ticket IDs:")
print(df["TICKET_ID"].duplicated().sum())

created_dates = pd.to_datetime(
    df["CREATED"],
    format="%d-%m-%Y %H:%M",
    errors="coerce"
)

closed_dates = pd.to_datetime(
    df["CLOSED"],
    format="%d-%m-%Y %H:%M",
    errors="coerce"
)

print("\nInvalid CREATED dates:")
print(created_dates.isna().sum())

print("\nInvalid CLOSED dates:")
print(closed_dates.isna().sum())

print("\nCREATED dates that failed parsing:")
print(df.loc[created_dates.isna(), "CREATED"].head(15).to_string(index=False))

print("\nCLOSED parsing failures:")
print(closed_dates.isna().sum())

print("\nCLOSED date examples that failed:")
print(df.loc[closed_dates.isna() & df["CLOSED"].notna(), "CLOSED"].head(15).to_string(index=False))

print("\nDuplicate Ticket ID details:")
print("Duplicate rows:", df["TICKET_ID"].duplicated().sum())
print("Unique duplicated IDs:", df.loc[df["TICKET_ID"].duplicated(keep=False), "TICKET_ID"].nunique())

def parse_dates(series):
    values = series.astype("string").str.strip()
    result = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")

    formats = [
        "%d-%m-%Y %H:%M",
        "%Y-%m-%dT%H:%M:%S",
        "%d/%m/%y %I:%M %p"
    ]

    for fmt in formats:
        mask = result.isna() & values.notna() & values.ne("")
        parsed = pd.to_datetime(values.loc[mask], format=fmt, errors="coerce")
        result.loc[mask] = parsed

    return result


created_dates = parse_dates(df["CREATED"])
closed_dates = parse_dates(df["CLOSED"])

print("\nDate Parsing Results:")
print("CREATED successfully parsed:", created_dates.notna().sum())
print("CREATED invalid non-empty:", (created_dates.isna() & df["CREATED"].notna()).sum())

print("CLOSED successfully parsed:", closed_dates.notna().sum())
print("CLOSED missing:", df["CLOSED"].isna().sum())
print("CLOSED invalid non-empty:", (closed_dates.isna() & df["CLOSED"].notna()).sum())

business_cols = [
    "CREATED",
    "CLOSED",
    "ISSUE",
    "AREA",
    "STATE",
    "VIA",
    "PLAN"
]

duplicates = df[df.duplicated("TICKET_ID", keep=False)]

print("\nDuplicate Investigation:")
print("Total duplicate rows:", len(duplicates))
print("Unique duplicated Ticket IDs:", duplicates["TICKET_ID"].nunique())

duplicate_summary = duplicates.groupby("TICKET_ID").agg(
    row_count=("TICKET_ID", "size"),
    **{
        f"{col}_versions": (col, "nunique")
        for col in business_cols
    }
)

conflicts = duplicate_summary[
    duplicate_summary[[f"{col}_versions" for col in business_cols]].gt(1).any(axis=1)
]

print("\nIDs with conflicting records:", len(conflicts))
print("IDs with identical business values:", len(duplicate_summary) - len(conflicts))
