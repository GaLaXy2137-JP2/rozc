import csv


def _is_dilution_column(column_name):
    return ":" in column_name if column_name else False


def _legacy_rozc_from_mode(dilution_mode):
    return 0 if dilution_mode == "NATIVE_ONLY" else 1

def wczytaj_parametry_rozcienczen(csv_path):
    """
    Loader parametrów rozcieńczeń z dynamicznym wykrywaniem dilution rules.
    Zwraca dict:
    {
        "ALT": {
            "ul": 10,
            "czy_jon": 0,
            "dilution_mode": "CONDITIONAL",
            "dilution_rules": {
                "1:1": "SAFE",
                "1:2": "SAFE"
            }
        },
        ...
    }
    """
    parametry = {}
    with open(csv_path, newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or []
        dilution_cols = [col for col in fieldnames if _is_dilution_column(col)]

        for row in reader:
            nazwa = row["Parametr"].strip()
            ul = float(row["Olimpus B"])
            czy_jon = int(row["Czy jon"])
            dilution_mode = row["Dilution mode"].strip()
            dilution_rules = {col: row[col].strip() for col in dilution_cols}

            parametry[nazwa] = {
                "ul": ul,
                "jon": czy_jon,
                "rozc": _legacy_rozc_from_mode(dilution_mode),
                "czy_jon": czy_jon,
                "dilution_mode": dilution_mode,
                "dilution_rules": dilution_rules
            }
    return parametry
