from __future__ import annotations

import csv
import json
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from silnik.constraint_engine import evaluate_parameter_details
from silnik.hil import filter_available_params, get_param_block_rules
from silnik.kalkulator import znajdz_parametr, zbuduj_indeks_parametrow
from silnik.rozcienczenia import policz_rozcienczenia, round_down_to_pipette_tens
from silnik.rozcienczenia_loader import wczytaj_parametry_rozcienczen

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="Rozcieńczenia")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

parametry = wczytaj_parametry_rozcienczen(BASE_DIR / "parametry.csv")
profile: dict[str, list[str]] = {}
with (BASE_DIR / "profile.csv").open(newline="", encoding="utf-8-sig") as file:
    for row in csv.DictReader(file):
        profile_name = row["Profil"].strip()
        parameter_name = row["Parametr"].strip()
        profile.setdefault(profile_name, []).append(parameter_name)


def lista_profili():
    return sorted(profile.keys())


def lista_parametrow():
    return sorted(parametry.keys())


def filtruj_parametry_hil(parametry_lista, hemolysis="none", lipemia="none", icterus="absent"):
    return filter_available_params(parametry_lista, hemolysis, lipemia, icterus)


def pobierz_hil_z_query(request: Request):
    return {
        "hemolysis": request.query_params.get("hemolysis", "none"),
        "lipemia": request.query_params.get("lipemia", "none"),
        "icterus": request.query_params.get("icterus", "absent"),
    }


def parametry_z_profili(profil1, profil2, hemolysis="none", lipemia="none", icterus="absent"):
    lista = []
    if profil1 in profile:
        lista += profile[profil1]
    if profil2 in profile:
        lista += profile[profil2]
    return filtruj_parametry_hil(
        list(dict.fromkeys(lista)),
        hemolysis,
        lipemia,
        icterus,
    )


def format_ul(value):
    if value in (None, ""):
        return "0"

    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return str(value)

    if numeric.is_integer():
        return str(int(numeric))

    return f"{numeric:.1f}".rstrip("0").rstrip(".")


def build_pipette_ready_dilution_volumes(sample_volume, df):
    if df <= 1:
        prepared_sample = 0
        diluent_volume = 0
        final_dilution_volume = max(float(sample_volume or 0), 0)
    else:
        prepared_sample = round_down_to_pipette_tens(sample_volume)
        diluent_volume = round_down_to_pipette_tens(prepared_sample * (df - 1))
        final_dilution_volume = prepared_sample + diluent_volume

    return prepared_sample, diluent_volume, final_dilution_volume


def get_dilution_section_key(status):
    if status == "SAFE":
        return "safe"
    if status == "REVIEW":
        return "review"
    if status == "BLOCKED":
        return "blocked"
    return "native_required"


def format_dilution_ratio(dilution_key):
    if not dilution_key:
        return "Brak"

    return str(dilution_key)


def dilution_mode_to_df(mode):
    if not mode or mode == "native":
        return 1

    try:
        left, right = str(mode).split(":", 1)
        if left != "1":
            return 1
        return int(right) + 1
    except (TypeError, ValueError):
        return 1


def format_df_mode_label(mode):
    if not mode:
        return "native"

    return "native" if mode == "native" else str(mode)


def build_dilution_mode_view(
    lista_parametrow,
    wynik,
    live_wynik,
    parametry,
    entries_by_name,
    native_required_entries,
    native_reserved_entries,
    ordered_names,
    blok_jonowy_parametry,
    active_df_mode,
    mode,
):
    use_live_state = bool(live_wynik) and mode == active_df_mode
    state_wynik = live_wynik if use_live_state else wynik
    summary = state_wynik.get("constraint_summary") or {}
    indeks_parametrow = zbuduj_indeks_parametrow(parametry)
    native_required_names = {entry["nazwa"] for entry in native_required_entries}
    selected_native_names = set(state_wynik.get("selected_native") or []) if use_live_state else set()
    selected_df = dilution_mode_to_df(mode)
    sample_volume = summary.get("sample_volume", state_wynik.get("sample_volume", wynik.get("sample_volume", 0)))
    preserve_backend_statuses = mode == "native" and list(wynik.get("available_df_modes") or []) == ["native"]
    current_native_reserved_entries = list(summary.get("native_reserved") or []) if use_live_state else []

    grouped = {
        "safe": [],
        "review": [],
        "native_required": [],
        "blocked": [],
    }
    native_workflow_entries = []

    status_meta = {
        "SAFE": {"label": "SAFE", "tone": "safe"},
        "REVIEW": {"label": "REVIEW", "tone": "review"},
        "NATIVE_REQUIRED": {"label": "NATIVE REQUIRED", "tone": "native"},
        "BLOCKED": {"label": "BLOCKED", "tone": "blocked"},
    }

    for nazwa in ordered_names:
        entry = entries_by_name.get(nazwa)
        if not entry:
            continue

        toggle_targets = list(entry.get("parametry") or [nazwa])
        if entry.get("reason") == "ion_block" and blok_jonowy_parametry:
            toggle_targets = blok_jonowy_parametry

        is_native_required = nazwa in native_required_names
        is_selected_native = all(target in selected_native_names for target in toggle_targets)
        display_status = entry.get("status")
        display_rule = entry.get("dilution_key")
        display_reason = entry.get("reason")
        display_df = selected_df if selected_df > 1 else 0
        display_ratio = format_df_mode_label(mode)

        if is_native_required:
            display_status = "NATIVE_REQUIRED"
            display_rule = None
            display_df = 0
            display_ratio = "-"
        elif not preserve_backend_statuses:
            parametr_key = znajdz_parametr(nazwa, parametry, indeks_parametrow)
            if parametr_key:
                parametr_do_oceny = dict(parametry[parametr_key])
                parametr_do_oceny["name"] = nazwa
                ocena = evaluate_parameter_details(parametr_do_oceny, selected_df)
                display_status = ocena["status"]
                display_rule = ocena["dilution_key"]
                display_reason = ocena["reason"]
                display_df = selected_df if selected_df > 1 else 0
                display_ratio = format_df_mode_label(mode)

        if display_status == "NATIVE_SELECTED":
            display_status = "BLOCKED"
            if not display_reason:
                display_reason = "selected_native"

        section_key = get_dilution_section_key(display_status)
        meta = status_meta[display_status]

        item = {
            "name": nazwa,
            "nazwa": nazwa,
            "status": display_status,
            "status_label": meta["label"],
            "tone": meta["tone"],
            "ul": entry.get("ul", 0),
            "ul_label": format_ul(entry.get("ul", 0)),
            "df": display_df,
            "ratio_label": display_ratio,
            "rule": display_rule,
            "reason": display_reason,
            "selected_native": is_selected_native,
            "native_required": is_native_required,
            "toggle_targets": toggle_targets,
        }
        grouped[section_key].append(item)

        if is_selected_native:
            native_workflow_entries.append(item)

    sections = [
        {"key": "safe", "title": "SAFE", "entries": grouped["safe"]},
        {"key": "review", "title": "REVIEW", "entries": grouped["review"]},
        {"key": "native_required", "title": "NATIVE REQUIRED", "entries": grouped["native_required"]},
        {"key": "blocked", "title": "BLOCKED", "entries": grouped["blocked"]},
    ]

    counts = {section["key"]: len(section["entries"]) for section in sections}
    full_profile_required = summary.get("full_profile_required_volume", 0)
    full_profile_target = summary.get("full_profile_target_volume", 0)
    full_profile_native = max(full_profile_required - full_profile_target, 0)
    remaining_for_dilution = summary.get("remaining_volume", 0)
    current_native_usage = sum(entry.get("ul", 0) for entry in current_native_reserved_entries)
    dead_volume_minimum = summary.get("martwa", 50)
    minimum_required_for_df = dead_volume_minimum
    remaining_native_capacity = max(sample_volume - minimum_required_for_df - current_native_usage, 0)

    prepared_sample, diluent_volume, final_dilution_volume = build_pipette_ready_dilution_volumes(
        remaining_for_dilution,
        selected_df,
    )

    live_dilution_capacity = max(final_dilution_volume - dead_volume_minimum, 0)

    ratio_label = format_df_mode_label(mode)
    if selected_df <= 1:
        ratio_explanation = (
            f"Tryb native daje {format_ul(final_dilution_volume)} ul roboczej puli; pelny profil wymaga {format_ul(full_profile_target)} ul do rozc."
        )
    elif final_dilution_volume >= full_profile_target:
        ratio_explanation = (
            f"{ratio_label} wystarcza: daje {format_ul(final_dilution_volume)} ul, pelny profil wymaga {format_ul(full_profile_target)} ul."
        )
    else:
        ratio_explanation = (
            f"{ratio_label} za malo: daje {format_ul(final_dilution_volume)} ul, pelny profil wymaga {format_ul(full_profile_target)} ul."
        )

    available_warning = None
    if remaining_for_dilution <= dead_volume_minimum:
        available_warning = (
            f"{format_ul(dead_volume_minimum)} ul lub mniej: to martwa i praktyczne minimum pracy."
        )

    return {
        "summary": {
            "sample_volume": sample_volume,
            "sample_volume_value": sample_volume,
            "reserved_native_count": len(current_native_reserved_entries),
            "reserved_native_ul": format_ul(sum(entry.get("ul", 0) for entry in current_native_reserved_entries)),
            "reserved_native_value": current_native_usage,
            "available_for_dilution_ul": format_ul(remaining_for_dilution),
            "available_for_dilution_value": remaining_for_dilution,
            "prepared_sample_ul": format_ul(prepared_sample),
            "prepared_sample_value": prepared_sample,
            "diluent_volume": format_ul(diluent_volume),
            "final_dilution_volume": format_ul(final_dilution_volume),
            "final_dilution_volume_value": final_dilution_volume,
            "live_dilution_capacity_ul": format_ul(live_dilution_capacity),
            "live_dilution_capacity_value": live_dilution_capacity,
            "df": selected_df,
            "ratio_label": ratio_label,
            "full_profile_required_ul": format_ul(full_profile_required),
            "full_profile_required_value": full_profile_required,
            "full_profile_native_ul": format_ul(full_profile_native),
            "full_profile_target_ul": format_ul(full_profile_target),
            "full_profile_target_value": full_profile_target,
            "minimum_required_for_df_ul": format_ul(minimum_required_for_df),
            "minimum_required_for_df_value": minimum_required_for_df,
            "current_native_usage_ul": format_ul(current_native_usage),
            "current_native_usage_value": current_native_usage,
            "remaining_native_capacity_ul": format_ul(remaining_native_capacity),
            "remaining_native_capacity_value": remaining_native_capacity,
            "ratio_explanation": ratio_explanation,
            "available_warning": available_warning,
            "status": wynik.get("status", "OK"),
        },
        "counts": counts,
        "grouped_params": grouped,
        "sections": sections,
        "native_workflow_entries": native_workflow_entries,
    }


def build_dilution_ui_model(lista_parametrow, wynik, parametry, active_df_mode=None, live_wynik=None):
    if not wynik:
        return None

    live_wynik = live_wynik or wynik
    summary = wynik.get("constraint_summary") or {}
    live_summary = live_wynik.get("constraint_summary") or {}
    blok_jonowy = wynik.get("blok_jonowy") or {}
    blok_jonowy_parametry = list(blok_jonowy.get("parametry") or [])
    native_required_entries = list(summary.get("native_required", []))
    native_reserved_entries = list(live_summary.get("native_reserved", []))

    entries_by_name = {}
    for entry in summary.get("entries", []):
        entries_by_name[entry["nazwa"]] = entry
    for entry in native_required_entries + native_reserved_entries:
        entries_by_name.setdefault(entry["nazwa"], entry)

    ordered_names = list(dict.fromkeys(
        list(lista_parametrow or [])
        + [entry["nazwa"] for entry in native_required_entries]
        + [entry["nazwa"] for entry in native_reserved_entries]
    ))

    available_df_modes = list(wynik.get("available_df_modes") or ["native"])
    default_active_mode = wynik.get("max_df") or available_df_modes[-1]
    if active_df_mode not in available_df_modes:
        active_df_mode = default_active_mode

    mode_views = {}
    for mode in available_df_modes:
        mode_views[mode] = build_dilution_mode_view(
            lista_parametrow,
            wynik,
            live_wynik,
            parametry,
            entries_by_name,
            native_required_entries,
            native_reserved_entries,
            ordered_names,
            blok_jonowy_parametry,
            active_df_mode,
            mode,
        )

    active_view = mode_views[active_df_mode]

    return {
        "summary": active_view["summary"],
        "counts": active_view["counts"],
        "native_info": {
            "required_names": [entry["nazwa"] for entry in native_required_entries],
            "reserved_names": [entry["nazwa"] for entry in native_reserved_entries],
            "required_ul": format_ul(sum(entry.get("ul", 0) for entry in native_required_entries)),
        },
        "grouped_params": active_view["grouped_params"],
        "sections": active_view["sections"],
        "active_df_mode": active_df_mode,
        "available_df_modes": available_df_modes,
        "max_df": wynik.get("max_df") or default_active_mode,
        "mode_views": mode_views,
    }


def build_dilution_page_context(request, objetosc, profil1, profil2, parametry_wybrane, selected_native, hemolysis, lipemia, icterus, wynik, lista_dla_wyniku, active_df_mode=None, left_panel_locked=False, workflow_selection_state=None):
    ui_wynik = wynik
    if wynik and selected_native:
        try:
            objetosc_int = int(objetosc)
        except (TypeError, ValueError):
            objetosc_int = None

        if objetosc_int is not None:
            ui_wynik = policz_rozcienczenia(
                objetosc_int,
                lista_dla_wyniku,
                parametry,
                hemolysis,
                lipemia,
                icterus,
                selected_native=[],
            )

    return {
        "request": request,
        "profile": lista_profili(),
        "profile_param_map": profile,
        "parametry_lista": lista_parametrow(),
        "hil_param_block_rules": get_param_block_rules(),
        "wynik": wynik,
        "ui_model": build_dilution_ui_model(lista_dla_wyniku, ui_wynik, parametry, active_df_mode=active_df_mode, live_wynik=wynik),
        "objetosc": objetosc,
        "profil1": profil1,
        "profil2": profil2,
        "parametry_wybrane": parametry_wybrane,
        "selected_native": selected_native,
        "active_df_mode": active_df_mode,
        "hemolysis": hemolysis,
        "lipemia": lipemia,
        "icterus": icterus,
        "left_panel_locked": left_panel_locked,
        "workflow_selection_state": workflow_selection_state or {"dilution": {}, "native": {}},
    }


def parse_workflow_selection_state(value):
    try:
        state = json.loads(value or "{}")
    except json.JSONDecodeError as error:
        raise HTTPException(status_code=422, detail="Nieprawidłowy stan wyboru.") from error

    if not isinstance(state, dict):
        raise HTTPException(status_code=422, detail="Nieprawidłowy stan wyboru.")

    normalized_state = {}
    for selection_type in ("dilution", "native"):
        mode_selections = state.get(selection_type, {})
        if not isinstance(mode_selections, dict):
            raise HTTPException(status_code=422, detail="Nieprawidłowy stan wyboru.")

        normalized_state[selection_type] = {}
        for mode, names in mode_selections.items():
            if (
                not isinstance(mode, str)
                or not isinstance(names, list)
                or any(not isinstance(name, str) for name in names)
            ):
                raise HTTPException(status_code=422, detail="Nieprawidłowy stan wyboru.")
            normalized_state[selection_type][mode] = names

    return normalized_state


@app.get("/", include_in_schema=False)
def index():
    return RedirectResponse(url="/rozcienczenia", status_code=307)


@app.get("/rozcienczenia", response_class=HTMLResponse)
def rozcienczenia_strona(request: Request):
    objetosc = request.query_params.get("objetosc")
    profil1 = request.query_params.get("profil1")
    profil2 = request.query_params.get("profil2")
    parametry_qs = request.query_params.get("parametry")
    if parametry_qs:
        try:
            parsed_params = json.loads(parametry_qs)
        except json.JSONDecodeError:
            parsed_params = []
        parametry_wybrane = parsed_params if isinstance(parsed_params, list) else []
    else:
        parametry_wybrane = []

    selected_native = request.query_params.getlist("selected_native")
    active_df_mode = request.query_params.get("active_df_mode")
    hil = pobierz_hil_z_query(request)
    parametry_wybrane = filtruj_parametry_hil(
        parametry_wybrane,
        hil["hemolysis"],
        hil["lipemia"],
        hil["icterus"],
    )
    wynik = None
    lista = []

    if objetosc:
        try:
            objetosc_int = int(objetosc)
            lista = list(dict.fromkeys(
                parametry_z_profili(
                    profil1,
                    profil2,
                    hil["hemolysis"],
                    hil["lipemia"],
                    hil["icterus"],
                ) + parametry_wybrane
            ))
            wynik = policz_rozcienczenia(
                objetosc_int,
                lista,
                parametry,
                hil["hemolysis"],
                hil["lipemia"],
                hil["icterus"],
                selected_native=selected_native,
            )
        except (TypeError, ValueError, KeyError) as error:
            raise HTTPException(
                status_code=422,
                detail=f"Nie można obliczyć rozcieńczenia: {error}",
            ) from error

    context = build_dilution_page_context(
        request,
        objetosc,
        profil1,
        profil2,
        parametry_wybrane,
        selected_native,
        hil["hemolysis"],
        hil["lipemia"],
        hil["icterus"],
        wynik,
        lista,
        active_df_mode=active_df_mode,
        left_panel_locked=False,
    )
    return templates.TemplateResponse(
        request=request,
        name="rozcienczenia.html",
        context=context,
    )


@app.post("/rozcienczenia", response_class=HTMLResponse)
def oblicz_rozcienczenia(
    request: Request,
    objetosc: int = Form(...),
    profil1: str = Form(""),
    profil2: str = Form(""),
    parametry_input: str = Form(""),
    selected_native: list[str] = Form([]),
    active_df_mode: str = Form(""),
    hemolysis: str = Form("none"),
    lipemia: str = Form("none"),
    icterus: str = Form("absent"),
    workflow_selection_state: str = Form("{}"),
):
    selection_state = parse_workflow_selection_state(workflow_selection_state)

    if parametry_input:
        parametry_wybrane = [parameter.strip() for parameter in parametry_input.split(",")]
    else:
        parametry_wybrane = []
    parametry_wybrane = filtruj_parametry_hil(
        parametry_wybrane,
        hemolysis,
        lipemia,
        icterus,
    )
    lista = list(dict.fromkeys(
        parametry_z_profili(profil1, profil2, hemolysis, lipemia, icterus)
        + parametry_wybrane
    ))

    try:
        wynik = policz_rozcienczenia(
            objetosc,
            lista,
            parametry,
            hemolysis,
            lipemia,
            icterus,
            selected_native=selected_native,
        )
    except (TypeError, ValueError, KeyError) as error:
        raise HTTPException(
            status_code=422,
            detail=f"Nie można obliczyć rozcieńczenia: {error}",
        ) from error

    context = build_dilution_page_context(
        request,
        objetosc,
        profil1,
        profil2,
        parametry_wybrane,
        selected_native,
        hemolysis,
        lipemia,
        icterus,
        wynik,
        lista,
        active_df_mode=active_df_mode or None,
        left_panel_locked=False,
        workflow_selection_state=selection_state,
    )
    return templates.TemplateResponse(
        request=request,
        name="rozcienczenia.html",
        context=context,
    )
