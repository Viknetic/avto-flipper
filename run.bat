@echo off
cd /d "%~dp0"
echo ========================================
echo   Avto Flipper - avto.net Deal Finder
echo ========================================
echo.
echo 1) Quick scan (popular brands, up to 5000€)
echo 2) Custom budget scan
echo 3) Private sellers only
echo 4) Watch mode (with email alerts)
echo 5) Setup email
echo 6) Test email
echo 7) Setup recurring cron job
echo 8) Show browser (debug mode)
echo 9) Exit
echo.
set /p choice="Choose (1-9): "

if "%choice%"=="1" (
    python run.py --brand popular --budget-max 5000 --year-min 2010 --show 20
    goto done
)
if "%choice%"=="2" (
    set /p budget="Max budget (€): "
    python run.py --budget-max %budget% --year-min 2010 --show 20
    goto done
)
if "%choice%"=="3" (
    python run.py --private-only --brand popular --budget-max 5000 --year-min 2010 --show 20
    goto done
)
if "%choice%"=="4" (
    python run.py --watch --brand popular --budget-max 5000 --year-min 2010
    goto done
)
if "%choice%"=="5" (
    python run.py --setup-email
    goto done
)
if "%choice%"=="6" (
    python run.py --test-email
    goto done
)
if "%choice%"=="7" (
    python run.py --setup-cron --budget-max 5000
    goto done
)
if "%choice%"=="8" (
    python run.py --visible --brand popular --budget-max 5000 --pages 1 --show 20
    goto done
)

:done
echo.
echo ========================================
if "%choice%" neq "9" (
    echo Press any key to exit...
    pause >nul
)
