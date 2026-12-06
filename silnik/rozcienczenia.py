from math import ceil, floor

from silnik.constraint_engine import df_to_dilution_key
from silnik.constraint_engine import evaluate_parameter_details
from silnik.hil import get_adjusted_volume
from silnik.kalkulator import zbuduj_indeks_parametrow, znajdz_parametr

DEBUG = False

# =========================
# STAŁE SYSTEMU
# =========================

MARTWA = 50
BLOK_JONOWY_UL = 20
PIPETTE_TENS_UL = 10

JONY = ["Chlorki", "Potas", "Sód"]


def zbuduj_dostepne_tryby_df(max_df_value):
    if not max_df_value or max_df_value <= 1:
        return ["native"]

    return ["native"] + [df_to_dilution_key(df) for df in range(2, max_df_value + 1)]


def parametr_wstepnie_rozcienczalny(parametr):
    if "dilution_mode" in parametr:
        return parametr.get("dilution_mode") != "NATIVE_ONLY"

    return parametr.get("rozc", 0) == 1


def pobierz_dilution_mode(parametr):
    if parametr.get("dilution_mode"):
        return parametr["dilution_mode"]

    return "CONDITIONAL" if parametr_wstepnie_rozcienczalny(parametr) else "NATIVE_ONLY"


def zbuduj_constraint_entry(nazwa_parametru, ul, mode, status, df=0, rule=None, reason=None, selected_native=False, parametry=None):
    return {
        "name": nazwa_parametru,
        "nazwa": nazwa_parametru,
        "ul": ul,
        "df": df,
        "status": status,
        "current_status": status,
        "constraint_status": status,
        "rule": rule,
        "dilution_key": rule,
        "reason": reason,
        "mode": mode,
        "dilution_mode": mode,
        "selected_native": selected_native,
        "parametry": list(parametry or []),
    }


def debug_df_pipeline(sample_volume, native_ul, native_workflow_ul, remaining_sample, conditional_ul, target_ul, df):
    if not DEBUG:
        return

    print(
        "[rozcienczenia.py] "
        f"sample_volume={sample_volume} | "
        f"native_ul={native_ul} | "
        f"native_workflow_ul={native_workflow_ul} | "
        f"remaining_sample={remaining_sample} | "
        f"conditional_ul={conditional_ul} | "
        f"target_ul={target_ul} | "
        f"df={df}"
    )


def debug_native_selection(selected_native, native_reserved, native_used_ul, remaining_sample, df):
    if not DEBUG:
        return

    print(
        "[rozcienczenia.py] "
        f"selected_native={selected_native} | "
        f"native_reserved={native_reserved} | "
        f"native_used_ul={native_used_ul} | "
        f"remaining_sample={remaining_sample} | "
        f"calculated_df={df}"
    )


def round_down_to_pipette_tens(volume):
    if volume is None:
        return 0

    try:
        numeric = float(volume)
    except (TypeError, ValueError):
        return 0

    if numeric <= 0:
        return 0

    return int(floor(numeric / PIPETTE_TENS_UL) * PIPETTE_TENS_UL)


def policz_objetosc_koncowa_rozcienczenia(remaining_sample, df):
    if remaining_sample <= 0 or df <= 1:
        return 0, 0

    sample_volume = round_down_to_pipette_tens(remaining_sample)
    diluent_volume = round_down_to_pipette_tens(sample_volume * (df - 1))
    final_dilution_volume = sample_volume + diluent_volume
    return diluent_volume, final_dilution_volume


def zbuduj_pusty_wynik(sample_volume):
    return {
        "status": "OK",
        "sample_volume": sample_volume,
        "martwa": MARTWA,
        "native_ul": 0,
        "native_used_ul": 0,
        "native_workflow_ul": 0,
        "native_used_volume": 0,
        "remaining_sample": 0,
        "diluent_volume": 0,
        "final_dilution_volume": 0,
        "conditional_ul": 0,
        "full_profile_conditional_ul": 0,
        "full_profile_target_ul": 0,
        "full_profile_required_ul": 0,
        "target_ul": 0,
        "target_volume": 0,
        "selected_native": [],
        "native_reserved": [],
        "missing_volume": 0,
        "missing_ul": 0,
        "robocza": 0,
        "baza": 0,
        "df": 0,
        "potrzebne_ul": 0,
        "blok_jonowy": None,
        "native_required": [],
        "safe": [],
        "review": [],
        "blocked": [],
        "constraint_summary": {
            "sample_volume": sample_volume,
            "martwa": MARTWA,
            "robocza": 0,
            "native_volume": 0,
            "remaining_volume": 0,
            "diluent_volume": 0,
            "final_dilution_volume": 0,
            "calculated_df": 0,
            "conditional_ul": 0,
            "full_profile_conditional_ul": 0,
            "full_profile_target_volume": 0,
            "full_profile_required_volume": 0,
            "target_volume": 0,
            "dilution_key": None,
            "entries": [],
            "native_reserved": [],
            "safe": [],
            "review": [],
            "blocked": [],
            "native_required": [],
        },
        # minimal legacy fallbacki
        "nierozcienczalne": [],
        "nieroz_mieszczace": [],
        "tryb_nieroz": "brak",
        "bez_rozcienczenia": [],
        "do_rozcienczenia": [],
        "zablokowane_przez_constraints": [],
        "pelny_profil": False,
        "max_df": "native",
        "max_df_value": 1,
        "available_df_modes": ["native"],
    }


def zaktualizuj_df_dla_listy(lista, df):
    for entry in lista:
        entry["df"] = df


def znormalizuj_selected_native(selected_native, parametry, indeks_parametrow):
    if not selected_native:
        return []

    wynik = []
    widziane = set()

    for nazwa in selected_native:
        parametr_key = znajdz_parametr(nazwa, parametry, indeks_parametrow)
        if not parametr_key or parametr_key in widziane:
            continue

        widziane.add(parametr_key)
        wynik.append(parametr_key)

    return wynik


def sklasyfikuj_parametry(lista_parametrow, parametry, indeks_parametrow, hemolysis=None, lipemia=None, icterus=None):
    native_required = []
    conditional = []
    jony_w_profilu = []

    for nazwa in lista_parametrow:
        if nazwa in JONY:
            jony_w_profilu.append(nazwa)

    blok_jonowy = None
    jony_w_bloku = set()

    if len(jony_w_profilu) >= 2:
        jony_w_bloku = set(jony_w_profilu)
        blok_jonowy = {
            "nazwa": "Blok jonowy",
            "parametry": jony_w_profilu,
        }
        native_required.append(
            zbuduj_constraint_entry(
                f"Blok jonowy ({', '.join(jony_w_profilu)})",
                BLOK_JONOWY_UL,
                "NATIVE_ONLY",
                "NATIVE_REQUIRED",
                reason="ion_block",
                parametry=jony_w_profilu,
            )
        )

    for nazwa in lista_parametrow:
        if nazwa in jony_w_bloku:
            continue

        parametr_key = znajdz_parametr(nazwa, parametry, indeks_parametrow)
        if not parametr_key:
            continue

        parametr = parametry[parametr_key]
        ul = get_adjusted_volume(
            parametr["ul"],
            parametr_key,
            hemolysis,
            lipemia,
            icterus,
        )
        mode = pobierz_dilution_mode(parametr)

        if mode == "NATIVE_ONLY":
            native_required.append(
                zbuduj_constraint_entry(
                    nazwa,
                    ul,
                    mode,
                    "NATIVE_REQUIRED",
                    reason="native_only",
                )
            )
        else:
            conditional.append(
                zbuduj_constraint_entry(nazwa, ul, mode, "PENDING")
            )

    return native_required, conditional, blok_jonowy


def zbuduj_native_reserved(native_required, conditional, selected_native):
    native_reserved = []
    conditional_candidates = []
    selected_native_set = set(selected_native)

    for entry in native_required:
        entry_copy = dict(entry)
        entry_targets = set(entry_copy.get("parametry") or [entry_copy["nazwa"]])
        is_selected_group = bool(entry_targets) and entry_targets.issubset(selected_native_set)

        if entry_copy["nazwa"] in selected_native_set or is_selected_group:
            entry_copy["status"] = "NATIVE_SELECTED"
            entry_copy["current_status"] = "NATIVE_SELECTED"
            entry_copy["reason"] = "selected_native"
            entry_copy["selected_native"] = True
            native_reserved.append(entry_copy)
        else:
            entry_copy["selected_native"] = False

    for entry in conditional:
        if entry["nazwa"] in selected_native_set:
            entry_copy = dict(entry)
            entry_copy["status"] = "NATIVE_SELECTED"
            entry_copy["current_status"] = "NATIVE_SELECTED"
            entry_copy["reason"] = "selected_native"
            entry_copy["selected_native"] = True
            native_reserved.append(entry_copy)
        else:
            entry_copy = dict(entry)
            entry_copy["selected_native"] = False
            conditional_candidates.append(entry_copy)

    native_reserved_names = [entry["nazwa"] for entry in native_reserved]
    return native_reserved, conditional_candidates, native_reserved_names


def ocen_parametry_conditional(conditional, parametry, indeks_parametrow, df):
    safe = []
    review = []
    blocked = []

    for entry in conditional:
        parametr_key = znajdz_parametr(entry["nazwa"], parametry, indeks_parametrow)
        if not parametr_key:
            continue

        parametr_do_oceny = dict(parametry[parametr_key])
        parametr_do_oceny["name"] = entry["nazwa"]
        ocena = evaluate_parameter_details(parametr_do_oceny, df)

        wynik_entry = zbuduj_constraint_entry(
            entry["nazwa"],
            entry["ul"],
            entry["mode"],
            ocena["status"],
            df,
            ocena["dilution_key"],
            ocena["reason"],
            entry.get("selected_native", False),
        )

        if ocena["status"] == "SAFE":
            safe.append(wynik_entry)
        elif ocena["status"] == "REVIEW":
            review.append(wynik_entry)
        else:
            blocked.append(wynik_entry)

    return safe, review, blocked


def zablokuj_parametry_conditional(conditional, reason):
    blocked = []

    for entry in conditional:
        blocked.append(
            zbuduj_constraint_entry(
                entry["nazwa"],
                entry["ul"],
                entry["mode"],
                "BLOCKED",
                0,
                None,
                reason,
                entry.get("selected_native", False),
            )
        )

    return blocked


def zbuduj_constraint_summary(wynik, lista_parametrow_debug, blok_jonowy=None):
    df = wynik.get("df", 0)
    dilution_key = df_to_dilution_key(df) if df > 1 else None
    entries_map = {}

    for entry in wynik["native_reserved"]:
        entries_map[entry["nazwa"]] = entry

    for grupa in ("native_required", "safe", "review", "blocked"):
        for entry in wynik[grupa]:
            entries_map[entry["nazwa"]] = entry

    summary = {
        "sample_volume": wynik["sample_volume"],
        "martwa": wynik["martwa"],
        "robocza": wynik["robocza"],
        "native_volume": wynik["native_ul"],
        "remaining_volume": wynik["remaining_sample"],
        "diluent_volume": wynik["diluent_volume"],
        "final_dilution_volume": wynik["final_dilution_volume"],
        "calculated_df": df,
        "conditional_ul": wynik["conditional_ul"],
        "full_profile_conditional_ul": wynik["full_profile_conditional_ul"],
        "full_profile_target_volume": wynik["full_profile_target_ul"],
        "full_profile_required_volume": wynik["full_profile_required_ul"],
        "target_volume": wynik["target_ul"],
        "dilution_key": dilution_key,
        "entries": [],
        "native_reserved": list(wynik["native_reserved"]),
        "safe": list(wynik["safe"]),
        "review": list(wynik["review"]),
        "blocked": list(wynik["blocked"]),
        "native_required": list(wynik["native_required"]),
    }

    if blok_jonowy:
        summary["entries"].append(wynik["native_required"][0])

    for nazwa in lista_parametrow_debug:
        entry = entries_map.get(nazwa)
        if entry:
            summary["entries"].append(entry)

    wynik["constraint_summary"] = summary


def policz_rozcienczenia(objetosc, lista_parametrow, parametry, hemolysis=None, lipemia=None, icterus=None, selected_native=None):
    indeks_parametrow = zbuduj_indeks_parametrow(parametry)
    lista_parametrow = [
        p for p in lista_parametrow if znajdz_parametr(p, parametry, indeks_parametrow)
    ]
    selected_native = znormalizuj_selected_native(selected_native, parametry, indeks_parametrow)

    wynik = zbuduj_pusty_wynik(objetosc)
    wynik["selected_native"] = list(selected_native)

    native_required, conditional, blok_jonowy = sklasyfikuj_parametry(
        lista_parametrow,
        parametry,
        indeks_parametrow,
        hemolysis,
        lipemia,
        icterus,
    )

    wynik["blok_jonowy"] = blok_jonowy
    wynik["native_required"] = native_required
    wynik["nierozcienczalne"] = list(native_required)

    full_profile_native_ul = sum(p["ul"] for p in native_required)
    full_profile_conditional_ul = sum(p["ul"] for p in conditional)
    full_profile_target_ul = full_profile_conditional_ul + MARTWA if full_profile_conditional_ul > 0 else 0
    full_profile_required_ul = full_profile_native_ul + full_profile_target_ul

    wynik["full_profile_conditional_ul"] = full_profile_conditional_ul
    wynik["full_profile_target_ul"] = full_profile_target_ul
    wynik["full_profile_required_ul"] = full_profile_required_ul
    wynik["max_df"] = "native"
    wynik["max_df_value"] = 1
    wynik["available_df_modes"] = ["native"]

    native_reserved, conditional_candidates, native_reserved_names = zbuduj_native_reserved(
        native_required,
        conditional,
        selected_native,
    )
    wynik["native_reserved"] = native_reserved

    native_used_ul = sum(p["ul"] for p in native_reserved)
    native_workflow_ul = native_used_ul + MARTWA if native_reserved else 0
    remaining_sample = max(objetosc - native_used_ul, 0)
    conditional_ul = sum(p["ul"] for p in conditional_candidates)
    target_ul = conditional_ul + MARTWA if conditional_ul > 0 else 0

    wynik["native_ul"] = native_used_ul
    wynik["native_used_ul"] = native_used_ul
    wynik["native_workflow_ul"] = native_workflow_ul
    wynik["native_used_volume"] = native_used_ul
    wynik["remaining_sample"] = remaining_sample
    wynik["conditional_ul"] = conditional_ul
    wynik["target_ul"] = target_ul
    wynik["target_volume"] = target_ul
    wynik["robocza"] = remaining_sample
    wynik["baza"] = remaining_sample

    if native_workflow_ul > objetosc:
        wynik["status"] = "INSUFFICIENT_NATIVE_VOLUME"
        wynik["missing_volume"] = native_workflow_ul - objetosc
        wynik["missing_ul"] = native_workflow_ul - objetosc
        wynik["blocked"] = []
        wynik["safe"] = []
        wynik["review"] = []
        wynik["potrzebne_ul"] = 0

        debug_native_selection(selected_native, list(native_reserved_names), native_used_ul, remaining_sample, 0)
        debug_df_pipeline(objetosc, native_used_ul, native_workflow_ul, remaining_sample, conditional_ul, target_ul, 0)
        zbuduj_constraint_summary(wynik, lista_parametrow, blok_jonowy)
        return wynik

    if conditional_ul <= 0:
        wynik["status"] = "OK"
        wynik["pelny_profil"] = True

        debug_native_selection(selected_native, list(native_reserved_names), native_used_ul, remaining_sample, 0)
        debug_df_pipeline(objetosc, native_used_ul, native_workflow_ul, remaining_sample, conditional_ul, target_ul, 0)
        zbuduj_constraint_summary(wynik, lista_parametrow, blok_jonowy)
        return wynik

    if remaining_sample <= MARTWA:
        wynik["status"] = "INSUFFICIENT_REMAINING_SAMPLE"
        wynik["blocked"] = zablokuj_parametry_conditional(conditional_candidates, "insufficient_sample")
        wynik["zablokowane_przez_constraints"] = list(wynik["blocked"])
        wynik["potrzebne_ul"] = 0

        debug_native_selection(selected_native, list(native_reserved_names), native_used_ul, remaining_sample, 0)
        debug_df_pipeline(objetosc, native_used_ul, native_workflow_ul, remaining_sample, conditional_ul, target_ul, 0)
        zbuduj_constraint_summary(wynik, lista_parametrow, blok_jonowy)
        return wynik

    df = ceil(target_ul / remaining_sample)
    if df < 2:
        df = 2

    wynik["df"] = df
    wynik["max_df"] = df_to_dilution_key(df)
    wynik["max_df_value"] = df
    wynik["available_df_modes"] = zbuduj_dostepne_tryby_df(df)
    wynik["status"] = "OK"
    wynik["diluent_volume"], wynik["final_dilution_volume"] = policz_objetosc_koncowa_rozcienczenia(
        remaining_sample,
        df,
    )

    zaktualizuj_df_dla_listy(wynik["native_required"], df)
    zaktualizuj_df_dla_listy(wynik["native_reserved"], df)

    safe, review, blocked = ocen_parametry_conditional(conditional_candidates, parametry, indeks_parametrow, df)
    wynik["safe"] = safe
    wynik["review"] = review
    wynik["blocked"] = blocked
    wynik["do_rozcienczenia"] = list(safe) + list(review)
    wynik["zablokowane_przez_constraints"] = list(blocked)
    wynik["potrzebne_ul"] = sum(p["ul"] for p in wynik["do_rozcienczenia"])

    debug_native_selection(selected_native, list(native_reserved_names), native_used_ul, remaining_sample, df)
    debug_df_pipeline(objetosc, native_used_ul, native_workflow_ul, remaining_sample, conditional_ul, target_ul, df)
    zbuduj_constraint_summary(wynik, lista_parametrow, blok_jonowy)
    return wynik