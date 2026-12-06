from silnik.hil import normalize_param_name


def zbuduj_indeks_parametrow(parametry):
    return {normalize_param_name(nazwa): nazwa for nazwa in parametry}


def znajdz_parametr(nazwa_parametru, parametry, indeks_parametrow=None):
    if nazwa_parametru in parametry:
        return nazwa_parametru

    if indeks_parametrow is None:
        indeks_parametrow = zbuduj_indeks_parametrow(parametry)

    return indeks_parametrow.get(normalize_param_name(nazwa_parametru))
