
import runpy
from src.eda.load_month_data import load 
from src.eda.check_rows import check

def main():
    # runpy.run_path("src/eda/load_month_data.py", run_name="__main__")

    data = load()
    # print("DATA Return: ", data)
    check(data)

if __name__ == "__main__":
    main()
