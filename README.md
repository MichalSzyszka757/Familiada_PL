# Familiada: Poland Edition

Lokalna gra dla dwóch drużyn na integrację Surge Twente: pięć rund, finał ×2
i opcjonalny pojedynek na remis. Interfejs i pytania są po angielsku. Python,
Flask, HTML/CSS i niewielki JavaScript; bez Node.js, kont i usług zewnętrznych.
Po instalacji gra działa bez internetu. Wymagany **Python 3.10+**.

## Instalacja i uruchomienie

W terminalu przejdź do katalogu projektu. Windows / PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py --questions questions/friday.json
```

Linux / macOS:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py --questions questions/friday.json
```

Nie trzeba aktywować środowiska. Otwórz:

- Panel prowadzącego: **http://127.0.0.1:5000/host**
- Tablica uczestników: **http://127.0.0.1:5000/board**

Serwer nasłuchuje wyłącznie na `127.0.0.1`. Uruchom jedną instancję serwera.
Zakończ ją przez Ctrl+C. Zajęty port? Dodaj `--port 5001` i użyj tego portu
w obu adresach. Ostrzeżenie Flask o serwerze deweloperskim jest oczekiwane:
to aplikacja na jednym laptopie, bez wystawiania do sieci.

## Laptop i projektor

1. Podłącz projektor. Windows: **Win+P → Rozszerz / Extend**. Linux: w ustawieniach
   ekranów wybierz rozszerzony pulpit, bez klonowania obrazu.
2. Na laptopie zostaw `/host`. Kliknij **Open live board**, aby otworzyć `/board`
   w drugiej karcie, i przeciągnij tę kartę do osobnego okna.
3. Przenieś wyłącznie okno `/board` na projektor. Włącz pełny ekran przez **F11**.
   Tablica jest projektowana dla 1280×720 lub większej rozdzielczości.
4. Panel zawiera wszystkie odpowiedzi i notatki — zostaje na laptopie. Sprawdź
   oba ekrany przed wpuszczeniem uczestników. Wyłącz usypianie laptopa.

Nie trzeba podłączać laptopa do internetu ani projektora do serwera przez sieć.
Oba okna pytają lokalny serwer co około 400 ms. Po utracie połączenia pokazują
komunikat i próbują połączyć się ponownie. Po restarcie serwera odśwież `/host`.

## Prowadzenie gry (25–30 minut)

- **2 min:** wprowadzenie, nazwy drużyn i zasady. Przykładowy zestaw ma wyraźne
  oznaczenie **DEMO POINTS**. To wymyślone punkty, nie wyniki przeprowadzonej ankiety.
- **Rundy 1–4, po około 4 min:** kliknij **Start round**. Po jednej osobie z każdej
  drużyny podchodzi na pojedynek. Sygnał to dzwonek lub uderzenie w stół.
  Odsłoń trafione odpowiedzi, potem wskaż drużynę przyciskami **… starts**.
  W pojedynku nie ma pudeł. Odpowiedzi z pojedynku wchodzą do puli.
- Podczas gry klikaj trafione odpowiedzi albo **Strike**. Po trzech pudłach
  druga drużyna ma **jedną** próbę. Odsłoń jej odpowiedź i kliknij
  **Steal successful**; jej punkty także wchodzą do puli. Jeśli nie zgadła,
  kliknij **Steal failed**. Nieudana próba oddaje pulę aktywnej drużynie.
- Jeśli drużyna odkryje całą tablicę, kliknij **Confirm team win**.
  Punkty trafiają na konto dopiero po zatwierdzeniu, tylko raz. Pozostałe
  odpowiedzi możesz później odkryć dla zabawy — nie zmienią puli ani wyniku.
- **Runda 5, około 5 min:** ×2 stosuje się raz do całej puli. Przykład:
  12 + 7 + udane przejęcie za 5 → (12 + 7 + 5) × 2 = **48** dla przejmujących.
- **2 min na zakończenie:** po piątej rundzie **End game**. Przy remisie wybierz
  **Start tiebreak** albo zakończ remisem. W dogrywce odsłoń odpowiedzi obu graczy
  i ręcznie wskaż zwycięzcę według wyżej punktowanej odpowiedzi. Dogrywka nie
  zmienia sum punktów. Równe odpowiedzi? Przeprowadź kolejną próbę na żywo.

Uznawaj równoważne określenia według decyzji prowadzącego. „Polish dumplings”
może oznaczać „Pierogi”; wymowa nie jest testem. Nie ma automatycznego
rozpoznawania odpowiedzi ani obowiązkowego dźwięku.

**Undo last action** cofa także przyznanie punktów, przejście do następnego
pytania i reset. Historia ostatnich 200 akcji zapisuje się razem z grą.
Przy błędnym kliknięciu podczas przejęcia cofnij odpowiedź, zanim wybierzesz inną
lub oznaczysz przejęcie jako nieudane. **Reset game** wymaga potwierdzenia.

## Własne pytania i prawdziwa ankieta

Skopiuj `questions/friday.json`, np. do `questions/my-survey.json`. Plik jest
w UTF-8 i obsługuje polskie znaki. `demo: true` oznacza punkty demonstracyjne;
ustaw **`"demo": false`** dla własnych wyników ankiety (usuwa oznaczenie demo).
Pominięcie `demo` także oznacza `false`.

Skrócony schemat jednej rundy:

```json
{
  "question": "Your English question?",
  "multiplier": 1,
  "answers": [
    {"text": "First answer", "points": 40, "note": "Optional host-only explanation"},
    {"text": "Second answer", "points": 25},
    {"text": "Third answer", "points": 10}
  ]
}
```

Główny obiekt zawiera `title`, `demo`, listę **dokładnie pięciu** pozycji `rounds`
i osobne `tiebreak` (taka sama struktura rundy) albo `null`, jeśli dogrywki nie ma.
Rundy 1–4 mają `multiplier: 1`, piąta ma `multiplier: 2`, dogrywka ma `1`.
Każda pozycja ma 3–5 odpowiedzi, posortowanych malejąco według punktów
(remisy dozwolone). Punkty są dodatnimi liczbami całkowitymi do 10000, a nie
procentami, i nie muszą sumować się do 100. Limity: pytanie 240 znaków,
odpowiedź 80, nazwa drużyny 24, tytuł 100. Krótsze odpowiedzi są czytelniejsze
na projektorze. Błąd danych zatrzymuje start z konkretnym komunikatem, np.
`Round 3, answer 2: points must be a positive integer (maximum 10000)`.

Windows:

```powershell
.\.venv\Scripts\python.exe app.py --questions questions/my-survey.json --state data/my-survey-state.json
```

Linux:

```bash
.venv/bin/python app.py --questions questions/my-survey.json --state data/my-survey-state.json
```

## Zapis i wznowienie

Domyślny zapis to `data/game-state.json` w katalogu projektu. Każda udana
akcja zapisuje stan i historię cofania atomowo do pliku. Odświeżenie okien niczego
nie kasuje. Po zamknięciu programu uruchom **tę samą komendę** z tym samym
plikiem pytań i `--state`; gra wróci do ostatniej zapisanej akcji. Nie edytuj
pytań w trakcie gry. Zapis ma odcisk zestawu pytań, więc zmieniony zestaw nie
nadpisze po cichu rozpoczętej gry. Aby zagrać od nowa, użyj **Reset game** lub
nowej nazwy pliku `--state`. Przy uszkodzonym zapisie zachowaj kopię pliku
i uruchom nowy plik stanu; aplikacja nie kasuje go automatycznie.

Tablica i `/api/board` dostają tylko bieżące publiczne dane. Zakryte miejsca
zawierają numer i znacznik zakrycia, bez tekstu, punktów ani notatek.
Kolejne pytanie nie jest wysyłane przed **Start round**. `/host` jest lokalnym
panelem dla zaufanych prowadzących, bez logowania. Token panelu zabezpiecza
akcje przed przypadkowym wysłaniem z obcej strony; nie jest kontem ani hasłem.

## Testy i struktura

Windows:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Linux:

```bash
.venv/bin/python -m pytest -q
```

- `game.py`: reguły, walidacja zestawu, publiczny widok, cofanie i zapis.
- `app.py`: lokalny serwer Flask i walidacja żądań.
- `templates/`, `static/`: dwa widoki w zieleni Surge Twente, odpytywanie serwera i lokalna grafika Royalistiq (PNG).
- `questions/friday.json`: pięć polskich rund i pytanie na remis, z notatkami.
- `tests/`: punktacja, przejęcia, podwójne kliknięcia, dogrywka, zapis, API i prywatność.

Testy klienta Flask sprawdzają oba widoki i całą grę, także restart i cofanie.
Nie zastępują próby z rzeczywistym projektorem, dzwonkiem i ekranem rozszerzonym.

Weryfikacja podczas budowy: **51 testów zakończonych powodzeniem** oraz pełne
pięć rund w Edge przy 1280×720, z panelem i tablicą otwartymi jednocześnie.
Próba przeglądarkowa zakończyła się wynikiem 500:77, bez błędów JavaScript
i bez przewijania tablicy. Fizycznego projektora nie sprawdzano.

Opcjonalna próba w prawdziwej przeglądarce (Windows z zainstalowanym Edge):

```powershell
.\.venv\Scripts\python.exe -m pip install playwright
.\.venv\Scripts\python.exe tools/browser_rehearsal.py
```

Skrypt otwiera panel i tablicę jednocześnie w bezgłowym Edge w rozdzielczości
1280×720. Przechodzi pięć rund, przejęcie, cofnięcie punktów i odświeżenie
okien; sprawdza synchronizację, mnożnik i brak błędów JavaScript. Używa
tymczasowego zapisu, nie zmienia właściwej gry. Zrzuty obu widoków trafiają do
ignorowanego przez Git katalogu `test-results/`. Playwright służy wyłącznie
do tej próby i nie jest potrzebny podczas imprezy.
