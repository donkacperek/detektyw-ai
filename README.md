# AI DETEKTYW

Lokalna aplikacja detektywistyczna dla Windows 11. Akta i postęp są przechowywane na tym komputerze w PostgreSQL uruchomionym przez Docker Desktop. Po wybraniu dostawcy pytania online trafiają do niego wraz z profilem postaci, jej dozwoloną wiedzą i sekretami, pokazanymi dowodami, maksymalnie 12 ostatnimi wiadomościami oraz krótką pamięcią wcześniejszych przesłuchań tej samej postaci. Aplikacja pokazuje tę informację w widoku przesłuchania.

## Konta graczy i tabela wyników

- Gra startuje od ekranu logowania. Gracz wpisuje swój nick i klika „Graj jako ten detektyw” albo „Załóż nowe konto”. Nie ma hasła: konto rozpoznaje się wyłącznie po nicku.
- Nick jest unikalny bez względu na wielkość liter i spacje („Adam”, „adam” i „ ADAM ” to to samo konto). Gdy nick jest zajęty, przycisk zakładania konta jest zablokowany, a baza dodatkowo pilnuje unikalności.
- Każde konto ma własny, osobny postęp w całej puli spraw: śledztwa, notatki i statusy dowodów, dziennik, rekonstrukcje w chronologii, tablicę dedukcji z czerwonymi sznurkami oraz rozmowy i pamięć postaci.
- Przycisk „Wyloguj” w panelu bocznym wraca do ekranu logowania.
- „Tabela wyników” (w menu i na ekranie logowania) układa graczy według procentu rozwiązania. Domyślnie to średnia ze wszystkich spraw (nierozpoczęte liczą się jako 0%), ale można też wybrać jedną sprawę.
- Procent liczy się sam z zapisanego postępu, według kryteriów rozwiązania sprawy: 30% kluczowe dowody oznaczone jako przeanalizowane, 25% ujawnione sprzeczności (pokazanie postaci właściwych dowodów), 20% przesłuchane postacie, 15% kluczowe dowody połączone sznurkiem na tablicy, 10% własne wnioski (do 5 notatek). Szczegóły widać w panelu „Twój postęp”.
- Śledztwa zapisane przed wprowadzeniem kont zostają w bazie, ale nie są przypisane do żadnego konta, więc każdy gracz zaczyna od zera.

## Widoki śledztwa

- Gabinet i tablica spraw z lokalnie zapisanym układem akt.
- Szczegóły sprawy, przesłuchania i archiwum dowodów z lokalnymi adnotacjami.
- Tablica dedukcji z pozycjami, warstwami, połączeniami i własnymi notatkami zapisywanymi w sesji.
- Chronologia dostępnych dowodów i własnych rekonstrukcji; ukryta prawda scenariusza nie trafia do tego widoku.
- Dziennik detektywa z edytowalnymi wpisami oraz powiązaniami z dowodami.

Zdjęcia i kroje pisma są dołączone lokalnie. Ich źródła i licencje znajdują się w `app/ui/assets/CREDITS.md`.

## Przesłuchania AI

- Każde przesłuchanie jest osobną, wznawialną rozmową przypisaną do sprawy i postaci. Historia oraz pamięć postaci są zapisywane lokalnie.
- Model otrzymuje tylko fakty i kłamstwa przypisane przesłuchiwanej postaci. Prawda sprawy i prywatne rozmowy innych osób nie są przekazywane w całości.
- Klucze faktów i dowodów w odpowiedzi są ograniczane do bieżącego kontekstu. Niepoprawna odpowiedź nie trafia do protokołu; aplikacja może wykonać jedną ograniczoną próbę korekty.
- Limit zapytań i długość odpowiedzi ustawia się w panelu AI. Klucze API są przechowywane w systemowym magazynie poświadczeń Windows.
- Symulator offline jest wyłącznie trybem testowym; nie udaje prawdziwej rozmowy z postacią.

## Wymagania

- Windows 11 x64
- Python 3.12 lub nowszy
- Docker Desktop z uruchomionym silnikiem i obsługą WSL 2

## Przygotowanie bazy

W PowerShellu, w katalogu projektu:

```powershell
Copy-Item .env.example .env
notepad .env
```

Zmień `POSTGRES_PASSWORD` na długie, losowe hasło. Plik `.env` jest lokalny i wykluczony z Git.

Sprawdź Docker Desktop i WSL 2:

```powershell
docker info
wsl --status
wsl --list --verbose
```

Uruchom PostgreSQL i sprawdź stan:

```powershell
docker compose up -d db
docker compose ps
docker compose logs --tail 50 db
```

Baza jest dostępna lokalnie pod `127.0.0.1:54329`. Port i adres możesz zmienić w `.env`.

Zatrzymaj lub uruchom bazę ponownie:

```powershell
docker compose stop db
docker compose start db
```

Zatrzymanie zachowuje wolumen `postgres_data`. Nie używaj `docker compose down -v`, jeśli chcesz zachować lokalne dane.

## Kopia zapasowa i odtworzenie

Utworzenie kopii w katalogu `backups/`:

```powershell
.\.venv\Scripts\python.exe scripts\db_backup.py
```

Odtworzenie wymaga potwierdzenia `RESTORE`, ponieważ zastępuje obiekty w lokalnej bazie:

```powershell
.\.venv\Scripts\python.exe scripts\db_restore.py .\backups\ai-detektyw-YYYYMMDD-HHMMSS.dump
```

Kopie są lokalne i wykluczone z Git. Przechowuj dodatkową kopię poza katalogiem projektu.

## Środowisko Pythona

Utwórz wirtualne środowisko i zainstaluj zależności:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Po uruchomieniu bazy zastosuj migracje:

```powershell
.\.venv\Scripts\alembic.exe upgrade head
```

Uruchomienie aplikacji:

```powershell
.\.venv\Scripts\python.exe -m app.main
```

Przy pierwszym uruchomieniu aplikacja sprawdzi lokalną bazę i załaduje sprawę „Cisza przed północą” tylko wtedy, gdy nie istnieje już zablokowany scenariusz o kodzie `AID-001`. Nie nadpisuje istniejącego postępu.

## Testy

```powershell
.\.venv\Scripts\python.exe -m pytest
```
