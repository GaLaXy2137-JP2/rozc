DEBUG = False


def df_to_dilution_key(df):
    return f"1:{df - 1}"


def evaluate_parameter_details(parameter, df):
    dilution_mode = parameter.get("dilution_mode")
    parameter_name = parameter.get("name", "PARAMETR")

    if dilution_mode == "NATIVE_ONLY":
        if DEBUG:
            print(f"{parameter_name} -> DF {df} -> native_only -> NATIVE_REQUIRED")
        return {
            "status": "NATIVE_REQUIRED",
            "df": df,
            "dilution_key": None,
            "dilution_mode": dilution_mode,
            "reason": "native_only",
        }

    if df <= 1:
        if DEBUG:
            print(f"{parameter_name} -> DF {df} -> native -> SAFE")
        return {
            "status": "SAFE",
            "df": df,
            "dilution_key": None,
            "dilution_mode": dilution_mode,
            "reason": None,
        }

    dilution_key = df_to_dilution_key(df)
    dilution_rules = parameter.get("dilution_rules", {})
    status = dilution_rules.get(dilution_key)

    if status:
        status = status.strip()

    if not status:
        status = "BLOCKED"
        reason = "missing_rule"
    else:
        reason = None

    if DEBUG:
        print(f"{parameter_name} -> DF {df} -> {dilution_key} -> {status}")

    return {
        "status": status,
        "df": df,
        "dilution_key": dilution_key,
        "dilution_mode": dilution_mode,
        "reason": reason,
    }


def evaluate_parameter(parameter, df):
    return evaluate_parameter_details(parameter, df)["status"]


if __name__ == "__main__":
    parametr = {
        "name": "ALT",
        "ul": 10,
        "czy_jon": 0,
        "dilution_mode": "CONDITIONAL",
        "dilution_rules": {
            "1:1": "SAFE",
            "1:2": "BLOCKED",
            "1:5": "REVIEW",
        },
    }

    for df in (1, 2, 3, 6):
        wynik = evaluate_parameter(parametr, df)
        print(f"wynik={wynik}")