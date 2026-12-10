
import zipfile
import pandas as pd

zip_path = "data/raw/TB_tickets_Nov25_Oct26.zip"
csv_name = "TB_tickets_2025_11.csv"

with zipfile.ZipFile(zip_path, "r") as z:
    if csv_name not in z.namelist():
        raise FileNotFoundError(f"{csv_name} not found in ZIP file")

    with z.open(csv_name) as file:
        df = pd.read_csv(file, dtype={"CUST_ID": "string"})

required_columns = [
    "TICKET_ID",
    "CREATED",
    "CLOSED",
    "ISSUE",
    "AREA",
    "STATE",
    "VIA",
    "PLAN",
    "CUST_ID"
]

missing_columns = [
    col for col in required_columns
    if col not in df.columns
]

if missing_columns:
    raise ValueError(f"Missing columns: {missing_columns}")

print("\nDATA OVERVIEW")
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
print("Duplicate rows:", df["TICKET_ID"].duplicated(keep=False).sum())
print(
    "Unique duplicate IDs:",
    df.loc[
        df["TICKET_ID"].duplicated(keep=False),
        "TICKET_ID"
    ].nunique()
)


def parse_dates(series):
    values = series.astype("string").str.strip()
    values = values.replace("", pd.NA)

    result = pd.Series(
        pd.NaT,
        index=series.index,
        dtype="datetime64[ns]"
    )

    formats = [
        "%d-%m-%Y %H:%M",
        "%Y-%m-%dT%H:%M:%S",
        "%d/%m/%y %I:%M %p"
    ]

    for fmt in formats:
        mask = result.isna() & values.notna()

        parsed = pd.to_datetime(
            values.loc[mask],
            format=fmt,
            errors="coerce"
        )

        result.loc[mask] = parsed

    return result, values


created_dates, created_values = parse_dates(df["CREATED"])
closed_dates, closed_values = parse_dates(df["CLOSED"])

print("\nDATE VALIDATION")

print("CREATED successfully parsed:", created_dates.notna().sum())
print("CREATED missing or blank:", created_values.isna().sum())
print(
    "CREATED invalid:",
    (created_dates.isna() & created_values.notna()).sum()
)

print("\nCLOSED successfully parsed:", closed_dates.notna().sum())
print("CLOSED missing or blank:", closed_values.isna().sum())
print(
    "CLOSED invalid:",
    (closed_dates.isna() & closed_values.notna()).sum()
)

print("\nCREATED parsing failures:")
print(
    df.loc[
        created_dates.isna() & created_values.notna(),
        "CREATED"
    ].head(15).to_string(index=False)
)

print("\nCLOSED parsing failures:")
print(
    df.loc[
        closed_dates.isna() & closed_values.notna(),
        "CLOSED"
    ].head(15).to_string(index=False)
)


for col in ["ISSUE", "STATE", "VIA", "AREA", "PLAN"]:
    normalized_col = f"{col}_NORMALIZED"

    df[normalized_col] = (
        df[col]
        .astype("string")
        .str.strip()
        .str.upper()
        .replace("", pd.NA)
    )

    print(f"\n{col} CATEGORIES:")
    print(
        df[normalized_col]
        .value_counts(dropna=False)
        .to_string()
    )


business_cols = [
    "CREATED",
    "CLOSED",
    "ISSUE_NORMALIZED",
    "AREA_NORMALIZED",
    "STATE_NORMALIZED",
    "VIA_NORMALIZED",
    "PLAN_NORMALIZED"
]

valid_ticket_ids = (
    df["TICKET_ID"].notna() &
    df["TICKET_ID"].str.strip().ne("")
)

duplicates = df[
    valid_ticket_ids &
    df.duplicated("TICKET_ID", keep=False)
].copy()
print("\nDUPLICATE INVESTIGATION")

print("Total duplicate rows:", len(duplicates))

print(
    "Unique duplicated Ticket IDs:",
    duplicates["TICKET_ID"].nunique()
)

duplicate_summary = duplicates.groupby("TICKET_ID").agg(
    row_count=("TICKET_ID", "size"),
    **{
        f"{col}_versions": (
            col,
            lambda s: s.nunique(dropna=False)
        )
        for col in business_cols
    }
)

version_cols = [
    f"{col}_versions"
    for col in business_cols
]

duplicate_summary["HAS_CONFLICT"] = (
    duplicate_summary[version_cols].gt(1).any(axis=1)
)

print("\nDuplicate Investigation Summary:")
print("Duplicate IDs:", len(duplicate_summary))
print("IDs with conflicts:", duplicate_summary["HAS_CONFLICT"].sum())
print(
    "IDs without conflicts:",
    (~duplicate_summary["HAS_CONFLICT"]).sum()
)

print("\nConflicting Duplicate IDs:")
print(
    duplicate_summary[
        duplicate_summary["HAS_CONFLICT"]
    ].head(20).to_string()
)

print("\nINSPECTION COMPLETED")
print("Total records inspected:", len(df))
