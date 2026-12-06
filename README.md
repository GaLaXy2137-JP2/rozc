# Rozcieńczenia — samodzielna aplikacja

Niezależna aplikacja FastAPI/Jinja2 wyodrębniona z brancha `rozcenczenia_new`,
commit `8b58dc4da35201be8fe44a1121ae73333ef424ce`.

Możesz też uruchomić `app.py` bezpośrednio po zainstalowaniu zależności:

```powershell
python app.py
```

## Uruchomienie (Windows)

Wymagany jest zainstalowany Python 3. Uruchom `run.bat` z tego folderu
(dwuklikiem lub z terminala). Skrypt utworzy lokalne środowisko `.venv`,
zainstaluje pakiety z `requirements.txt` i uruchomi [app.py](./app.py), który
startuje serwer i otwiera aplikację w domyślnej przeglądarce. Przy pierwszym
uruchomieniu wymagane jest połączenie z internetem do pobrania zależności.

Przeglądarka otworzy `http://127.0.0.1:8000/`, a aplikacja przekieruje do
modułu Rozcieńczenia. Jeśli przeglądarka nie otworzy się automatycznie,
wpisz ten adres ręcznie. Okno terminala musi pozostać otwarte podczas
korzystania z aplikacji; zamknij je lub naciśnij `Ctrl+C`, aby zatrzymać serwer.
Aplikacja zawsze używa jasnego motywu, niezależnie od ustawień systemu.

`run.bat` i cała aplikacja używają ścieżek względem własnego folderu, więc
można przenieść cały folder projektu poza repozytorium `kalkulator`. Jeśli
przeniesiesz również istniejący `.venv` i środowisko przestanie działać,
usuń folder `.venv` i ponownie uruchom `run.bat`, aby odtworzyć je w nowej
lokalizacji.

### Uruchomienie bez `run.bat`

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

Obliczenia korzystają wyłącznie z plików CSV i kodu w tym folderze. Aplikacja
nie łączy się z bazą danych, nie zapisuje historii ani wyników. Stan wyborów
interfejsu jest przesyłany w ukrytym polu formularza i istnieje tylko w pamięci
bieżącego żądania/strony; aplikacja nie używa `localStorage` ani `sessionStorage`.
Przycisk edycji przewija do formularza zamiast umieszczać dane wejściowe w URL.
