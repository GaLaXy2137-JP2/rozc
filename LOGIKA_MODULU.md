# Moduł rozcieńczeń — opis techniczny

Dokument opisuje aktualną implementację aplikacji, a nie niezależnie zweryfikowaną procedurę laboratoryjną. Objętości są podawane w µl.

## 1. Architektura i dane

- [app.py](./app.py) uruchamia serwer Uvicorn na `127.0.0.1:8000` i otwiera przeglądarkę.
- [main.py](./main.py) definiuje aplikację FastAPI, wczytuje dane CSV, obsługuje żądania i przygotowuje model widoku.
- [silnik/rozcienczenia.py](./silnik/rozcienczenia.py) klasyfikuje badania i oblicza objętości oraz scenariusze.
- [silnik/constraint_engine.py](./silnik/constraint_engine.py) ocenia możliwość wykonania pojedynczego badania dla danego DF.
- [silnik/hil.py](./silnik/hil.py) definiuje wpływ hemolizy, lipemii i ikterii na dostępność oraz objętość badań.
- [silnik/rozcienczenia_loader.py](./silnik/rozcienczenia_loader.py) wczytuje parametry, a [silnik/kalkulator.py](./silnik/kalkulator.py) pomaga rozpoznawać ich nazwy.
- [templates/rozcienczenia.html](./templates/rozcienczenia.html) zawiera szablon i JavaScript obsługujący wybory, podsumowanie i instrukcję. Wspólny układ znajduje się w [templates/layout.html](./templates/layout.html).

Przy uruchomieniu serwer wczytuje:

- [parametry.csv](./parametry.csv): `Parametr`, bazową objętość `Olimpus B`, `Czy jon`, `Dilution mode` oraz kolumny reguł zawierające `:`, np. `1:1` i `1:2`. Pusta reguła oznacza brak dopuszczenia danego rozcieńczenia.
- [profile.csv](./profile.csv): pary `Profil`, `Parametr`; jeden profil może zawierać wiele badań.

Zmiana plików CSV wymaga ponownego uruchomienia procesu aplikacji. Nazwy parametrów są wyszukiwane najpierw dokładnie, a następnie przez indeks nazw znormalizowanych i aliasów z `hil.py`.

## 2. Przepływ użytkownika i żądań

1. `GET /` przekierowuje na `GET /rozcienczenia`. Pusty formularz umożliwia wpisanie objętości, wybór maksymalnie dwóch profili, pojedynczych parametrów i stanu HIL.
2. Przeglądarka na bieżąco pokazuje podgląd połączonych badań. Parametry już występujące w profilu nie są proponowane jako pojedyncze; parametry zablokowane przez HIL są usuwane z dostępnych wyborów.
3. `POST /rozcienczenia` przyjmuje formularz, łączy parametry profili i wybory pojedyncze, usuwa powtórzenia z zachowaniem kolejności i filtruje HIL. Następnie wywołuje `policz_rozcienczenia` i renderuje HTML z wynikami.
4. Widok udostępnia scenariusze, grupy badań, ręczny wybór sposobu wykonania i podsumowanie. Zmiana wyboru do wykonania bez rozcieńczenia powoduje ponowne wysłanie formularza i przeliczenie na serwerze. Wybór badań do wykonania z rozcieńczenia aktualizuje podsumowanie po stronie przeglądarki.
5. „Generuj instrukcje” tworzy z aktualnych wyborów instrukcję: badania bez rozcieńczenia, przygotowanie rozcieńczenia i badania z rozcieńczenia. Można ją skopiować. „Nowe obliczenie” wraca do pustego widoku.

`GET /rozcienczenia` obsługuje również parametry w URL, m.in. `objetosc`, `profil1`, `profil2`, `parametry` jako tablicę JSON, powtarzalne `selected_native`, `active_df_mode` i wartości HIL. Nieprawidłowy JSON `parametry` jest traktowany jak pusta lista. Niepoprawny typ objętości lub błędy obliczania powodują odpowiedź HTTP 422. W POST błędny format `workflow_selection_state` również powoduje 422.

Pole kodu kreskowego istnieje w formularzu, ale backend go nie przyjmuje ani nie wykorzystuje w obliczeniach. Formularz wymaga liczbowej objętości całkowitej, jednak nie definiuje minimum dodatniego; nie należy zakładać, że wartość dodatnia jest dodatkowo walidowana przez backend.

## 3. HIL

Wartości w formularzu:

| Cecha | Wartości | Współczynnik nasilenia |
|---|---|---|
| Hemoliza | `none`, `mild`, `high` | odpowiednio 0, 0,5, 1 |
| Lipemia | `none`, `mild`, `high` | odpowiednio 0, 0,5, 1 |
| Ikteria | `absent`, `present` | odpowiednio 0, 1 |

Dla każdej cechy i parametru z odpowiedniej mapy bazowej liczony jest mnożnik `1 + (wartość_bazowa - 1) × nasilenie`. Stosowany jest **największy** z trzech mnożników, nie ich iloczyn; jego standardowy limit to `1,35`. Wynikowa objętość to objętość bazowa razy ten mnożnik. Parametry z `EXCLUDED_PARAMS` nie otrzymują korekty HIL. Mnożniki, wyjątki i aliasy są zdefiniowane w `hil.py`.

Przykład: AST ma bazowo 10 µl, a bazowy mnożnik hemolizy wynosi 1,3. Przy `mild` otrzymujemy `10 × (1 + 0,3 × 0,5) = 11,5 µl`.

Niezależna reguła dostępności usuwa CRP przy lipemii `mild` lub `high`. Serwer filtruje zarówno parametry profili, jak i pojedyncze; przeglądarka używa przekazanych przez serwer reguł także do podglądu i listy wyboru.

## 4. Klasyfikacja i scenariusze

Silnik pomija nierozpoznane nazwy parametrów. Dla rozpoznanych:

- `NATIVE_ONLY` trafia do grupy wymagającej wykonania bez rozcieńczenia.
- Pozostałe trafiają do grupy warunkowej i są oceniane dla DF według reguł CSV.
- Co najmniej dwa z parametrów o dokładnych nazwach `Chlorki`, `Potas`, `Sód` tworzą wspólny blok jonowy wymagający wykonania bez rozcieńczenia. Blok ma łącznie 20 µl; nie sumuje się objętości jego składników. Wybranie bloku przekazuje jako `selected_native` nazwy jego składników.

Oznaczenie `1:n` oznacza jedną część próbki i `n` części rozcieńczalnika, więc liczbowy współczynnik `DF = n + 1`. Przykładowo `1:1` to DF 2, a `1:2` to DF 3. `native` oznacza brak rozcieńczenia.

Ocena w `constraint_engine.py`:

| Wynik | Znaczenie |
|---|---|
| `NATIVE_REQUIRED` | Parametr ma tryb `NATIVE_ONLY`, także dla DF 1. |
| `SAFE` | Dla parametru warunkowego DF ≤ 1 albo reguła CSV dla danego rozcieńczenia ma wartość `SAFE`. |
| `REVIEW` | Reguła CSV ma wartość `REVIEW`; badanie wymaga weryfikacji. |
| `BLOCKED` | Reguła CSV ma wartość `BLOCKED` albo jej brak; brak reguły ma powód `missing_rule`. |

Przy niewystarczającej pozostałej objętości silnik może oznaczyć parametry warunkowe jako `BLOCKED` z powodem `insufficient_sample`. W widoku dla kolejnych scenariuszy parametry są oceniane ponownie dla wybranego DF. `SAFE` i `REVIEW` w scenariuszu rozcieńczenia można wybrać do wykonania z rozcieńczenia; pozostałe pozycje są wybierane do wykonania bez rozcieńczenia. W scenariuszu `native` wszystkie wybierane pozycje trafiają do wykonania bez rozcieńczenia.

## 5. Obliczenia serwera

Stałe silnika: objętość martwa `M = 50 µl`, blok jonowy `20 µl`, krok pipetowania `10 µl`. Objętości poszczególnych badań uwzględniają HIL i mogą być ułamkowe.

1. Sumowane są objętości badań obowiązkowo natywnych oraz wszystkich badań warunkowych. Dla pełnego zestawu cel rozcieńczenia to suma warunkowych + `M`, o ile suma warunkowych jest większa od zera. Jest to informacja o pełnym zestawie, niezależna od ręcznego wyboru badań natywnych.
2. Tylko badania **wybrane** do wykonania natywnie (`selected_native`) tworzą rezerwację natywną. Dotyczy to również badań z grupy `NATIVE_ONLY`: sama klasyfikacja nie rezerwuje jeszcze ich objętości.
3. `N` = suma wybranych objętości natywnych; `remaining = max(objętość_próbki - N, 0)`. Jeżeli istnieje rezerwacja natywna, jej wymaganie wynosi `N + M`. Gdy przekracza objętość próbki, wynik ma status `INSUFFICIENT_NATIVE_VOLUME`, a brakująca objętość jest różnicą.
4. `C` = suma objętości parametrów warunkowych niewybranych natywnie; `target = C + M` dla `C > 0`, w przeciwnym razie 0. Jeżeli `C ≤ 0`, silnik kończy z `OK` i tylko scenariuszem `native`. Jeżeli `C > 0` i `remaining ≤ M`, wynik to `INSUFFICIENT_REMAINING_SAMPLE`, a parametry warunkowe są blokowane z powodu braku próbki.
5. W pozostałych przypadkach `DF = max(2, ceil(target / remaining))`. Dostępne scenariusze to `native` oraz kolejne `1:1`, `1:2` itd. do wyliczonego DF włącznie. Pole `max_df` jest nazwą tego wyliczonego końcowego scenariusza, a nie maksymalnym dopuszczonym przez reguły CSV rozcieńczeniem.
6. Objętość próbki do przygotowania jest zaokrąglana w dół do pełnych 10 µl: `P = floor(remaining / 10) × 10`. Rozcieńczalnik to `floor(P × (DF - 1) / 10) × 10`, a objętość końcowa to suma `P` i rozcieńczalnika. Parametry warunkowe są oceniane według reguł dla wyliczonego DF.

Przykład dla 60 µl próbki i samego ALT (10 µl, bez HIL, bez rezerwacji natywnej): `C = 10`, `target = 60`, `remaining = 60`, więc `DF = 2`, scenariusze to `native` i `1:1`; przygotowanie z całej pozostałej próbki daje 60 µl próbki + 60 µl rozcieńczalnika = 120 µl. Dostępna pula rozcieńczenia w podsumowaniu wynosi 120 − 50 = 70 µl.

Ważne: DF jest wyznaczany przed zaokrągleniem objętości próbki do kroku pipety. Dlatego nie należy zakładać, że końcowa objętość po zaokrągleniu zawsze osiąga `target`.

## 6. Interaktywny stan i instrukcja

`workflow_selection_state` to ukryte pole JSON o strukturze:

```json
{
  "dilution": {"1:1": ["ALT"]},
  "native": {"1:1": ["T4 całkowita"]}
}
```

Mapy przechowują wybory osobno dla każdego scenariusza. Serwer sprawdza, czy stan jest obiektem zawierającym mapy scenariuszy do tablic napisów; nie interpretuje tych map jako wejścia do samego silnika. Do przeliczenia silnik otrzymuje osobne pola `selected_native`. Dla aktywnego scenariusza przeglądarka synchronizuje je z wybranymi pozycjami natywnymi, a dla bloku jonowego przesyła nazwy składników.

Widok utrzymuje dwie pule: zużycie natywne oraz dostępną pulę rozcieńczenia `max(objętość_końcowa - 50, 0)`. Przycisk nowej pozycji jest oznaczany jako niedostępny, jeśli jej objętość przekracza odpowiednią pozostałą pulę; użytkownik otrzymuje komunikat. Wybrane pozycje można odznaczyć.

Dla scenariusza rozcieńczenia rezerwacja próbki w JavaScript wynosi co najmniej 50 µl; przy wybranych badaniach z rozcieńczenia jest to `max(50, floor(ceil((zużycie_rozcieńczenia + 50) / DF) / 10) × 10)`. Pozostała pojemność natywna to `max(objętość_próbki - rezerwacja_próbki - zużycie_natywne, 0)`. W scenariuszu `native` rezerwacja próbki na rozcieńczenie wynosi 0. Przeglądarka używa tej rezerwacji również w instrukcji przygotowania, więc liczby w instrukcji dotyczą **wybranych badań**, a niekoniecznie przygotowania z całej pozostałej próbki z obliczenia serwera.

Przełączenie scenariusza zmienia aktywny widok i synchronizuje jego wybory w przeglądarce. Po wybraniu pozycji natywnej formularz jest wysyłany ponownie, co może zmienić dostępne scenariusze i pojemności. Stan nie jest zapisywany w bazie, `localStorage` ani `sessionStorage`; istnieje w stronie i danych formularza.

## 7. Istotne ograniczenia implementacji

- Obliczenie, ocena reguł CSV i limity interaktywne są oddzielnymi etapami. Wyliczony DF nie dowodzi, że wszystkie badania są dla niego `SAFE`, ani że zaokrąglona objętość pokrywa cały cel.
- Wybór w widoku nie jest automatyczny: status `NATIVE_REQUIRED` określa wymagany sposób wykonania, ale objętość jest rezerwowana dopiero po wyborze.
- Kontrole pojemności w JavaScript służą interfejsowi; serwer przelicza rezerwację natywną i jej minimum osobno. W szczególności scenariusz `native` w interfejsie nie rezerwuje próbki na rozcieńczenie, natomiast silnik przy niepustej rezerwacji natywnej uwzględnia dodatkowe 50 µl.
- Nieznane nazwy badań są pomijane przez silnik, a nieznane nazwy profili dają pustą listę badań z profilu. Odpowiedzialność za poprawność danych CSV i interpretację `REVIEW` pozostaje poza tym modułem.
- Testy w [tests/test_rozcienczenia.py](./tests/test_rozcienczenia.py) obejmują m.in. zaokrąglanie, wybrane reguły, wczytywanie danych i format stanu wyboru; nie stanowią pełnej walidacji klinicznej ani kompletnego testu interfejsu.
