import zipfile
from pathlib import Path

import pandas as pd
import pytest

from src.eda import load_month_data


def write_zip(path, csv_name):
    rows = {
        "TICKET_ID": ["T1"],
        "CREATED": ["2025-11-01 10:00"],
        "CLOSED": ["2025-11-01 11:00"],
        "ISSUE": ["NO INTERNET"],
        "AREA": ["ALUVA"],
        "STATE": ["CLOSED"],
        "VIA": ["PHONE"],
        "CUST_ID": ["C1"],
        "PLAN": ["HOME"]
    }
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(csv_name, pd.DataFrame(rows).to_csv(index=False))


def write_csv(path):
    rows = {
        "TICKET_ID": ["T1"],
        "CREATED": ["2025-11-01 10:00"],
        "CLOSED": ["2025-11-01 11:00"],
        "ISSUE": ["NO INTERNET"],
        "AREA": ["ALUVA"],
        "STATE": ["CLOSED"],
        "VIA": ["PHONE"],
        "CUST_ID": ["C1"],
        "PLAN": ["HOME"]
    }
    pd.DataFrame(rows).to_csv(path, index=False)


def test_load_uses_explicit_zip_paths(tmp_path):
    zip_path = tmp_path / "tickets.zip"
    write_zip(zip_path, "TB_tickets_2025_11.csv")

    loaded = load_month_data.load([zip_path])

    assert len(loaded) == 1
    assert loaded[0]["csv_name"] == "TB_tickets_2025_11.csv"
    assert loaded[0]["reporting_month"] == pd.Timestamp("2025-11-01")


def test_load_uses_explicit_csv_path(tmp_path):
    csv_path = tmp_path / "TB_tickets_2025_11.csv"
    write_csv(csv_path)

    loaded = load_month_data.load(csv_path)

    assert len(loaded) == 1
    assert loaded[0]["csv_name"] == csv_path.name


def test_load_uses_mixed_csv_and_zip_paths(tmp_path):
    csv_path = tmp_path / "TB_tickets_2025_11.csv"
    zip_path = tmp_path / "tickets.zip"
    write_csv(csv_path)
    write_zip(zip_path, "TB_tickets_2025_12.csv")

    loaded = load_month_data.load([csv_path, zip_path])

    assert [item["csv_name"] for item in loaded] == [
        csv_path.name,
        "TB_tickets_2025_12.csv"
    ]


def test_load_opens_popup_when_paths_are_not_supplied(monkeypatch, tmp_path):
    zip_path = tmp_path / "tickets.zip"
    write_zip(zip_path, "TB_tickets_2025_11.csv")
    monkeypatch.setattr(
        load_month_data,
        "select_data_files",
        lambda: [zip_path]
    )

    loaded = load_month_data.load()

    assert len(loaded) == 1


def test_select_data_files_uses_file_dialog(monkeypatch, tmp_path):
    selected = [
        tmp_path / "first.csv",
        tmp_path / "second.zip"
    ]

    class FakeRoot:
        def withdraw(self):
            pass

        def destroy(self):
            pass

    dialog_options = {}

    def fake_askopenfilenames(**kwargs):
        dialog_options.update(kwargs)
        return tuple(str(path) for path in selected)

    monkeypatch.setattr(load_month_data.tk, "Tk", FakeRoot)
    monkeypatch.setattr(
        load_month_data.filedialog,
        "askopenfilenames",
        fake_askopenfilenames
    )

    assert load_month_data.select_data_files() == selected
    assert dialog_options["filetypes"][0] == (
        "CSV and ZIP files",
        "*.csv *.zip"
    )


def test_load_rejects_cancellation(monkeypatch):
    monkeypatch.setattr(load_month_data, "select_data_files", lambda: [])

    with pytest.raises(FileNotFoundError, match="No files selected"):
        load_month_data.load()
