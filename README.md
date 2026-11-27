# AI DETEKTYW

Lokalna aplikacja detektywistyczna dla Windows 11. Akta i postęp są przechowywane na tym komputerze w PostgreSQL uruchomionym przez Docker Desktop. Po wybraniu dostawcy i zapisaniu klucza API pytania online trafiają do tego dostawcy wraz z profilem rozmówcy, przedstawionym dowodem i maksymalnie 10 ostatnimi wiadomościami. Aplikacja pokazuje tę informację w widoku przesłuchania i nie pyta ponownie o zgodę przy każdym pytaniu.

## Widoki śledztwa

- Gabinet i tablica spraw z lokalnie zapisanym układem akt.
- Szczegóły sprawy, przesłuchania i archiwum dowodów z lokalnymi adnotacjami.
- Tablica dedukcji z pozycjami, warstwami, połączeniami i własnymi notatkami zapisywanymi w sesji.
- Chronologia dostępnych dowodów i własnych rekonstrukcji; ukryta prawda scenariusza nie trafia do tego widoku.
- Dziennik detektywa z edytowalnymi wpisami oraz powiązaniami z dowodami.

Zdjęcia i kroje pisma są dołączone lokalnie. Ich źródła i licencje znajdują się w `app/ui/assets/CREDITS.md`.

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
