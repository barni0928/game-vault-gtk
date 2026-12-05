# Game Vault GTK

**Game Vault** — лёгкий десктопный каталог игр, менеджер загрузок (`aria2`) и библиотека запуска Windows-игр через **Proton / Wine** для **Linux** (написан на Python 3 и GTK 3).

> **Game Vault** is a lightweight GTK3 game catalog, download manager (`aria2`), and Proton/Wine library launcher for Linux.

---

## Возможности / Features

- **Каталог игр (RAWG API + локальный кэш SQLite):** поиск, фильтрация по жанрам, платформам, годам выпуска и сортировка (популярность, рейтинг, дата выхода, название).
- **Менеджер загрузок:** встроенная интеграция с `aria2c` (поддержка magnet-ссылок, пауза/возобновление, отслеживание сидов, пиров и скорости).
- **Библиотека и запуск через Proton / Wine:**
  - Автоматическая загрузка и установка **GE-Proton**, **Proton-CachyOS** и **Kron4ek Wine** с GitHub.
  - Поддержка `umu-run`, `MangoHud` и `GameMode`.
  - Встроенные инструменты префикса (`winecfg`, `winetricks`) и установка `.exe` / `.msi` в изолированный `WINEPREFIX`.
  - Учёт наигранного времени и резервное копирование сохранений в `.tar.gz`.
- **Двуязычный интерфейс:** переключение между русским (`RU`) и английским (`EN`) языками на лету.

---

## Системные требования / Requirements

- **ОС:** Linux (Debian 12/13, Ubuntu 22.04+, Arch Linux и производные)
- **Обязательные зависимости:**
  - Python 3.10+
  - GTK 3 и PyGObject (`python3-gi`, `gir1.2-gtk-3.0`)
  - `aria2` (для загрузок)
  - `zstd` (для распаковки архивов `.tar.zst` с Proton)
- **Опционально (для запуска игр):** `wine`, `umu-launcher`, `winetricks`, `mangohud`, `gamemode`

### Установка зависимостей

**Debian / Ubuntu:**

`sudo apt update && sudo apt install -y python3 python3-gi gir1.2-gtk-3.0 aria2 zstd wine winetricks mangohud gamemode`

**Arch Linux:**

`sudo pacman -S --needed python python-gobject gtk3 aria2 zstd wine winetricks mangohud gamemode`

---

## Установка и запуск / Installation & Usage

`git clone https://github.com/barni0928/game-vault-gtk.git && cd game-vault-gtk && python3 -m game_vault.main`

### Настройка ключа RAWG API (опционально)

Для загрузки онлайн-каталога, описаний и скриншотов игр получите бесплатный ключ на `rawg.io/apidocs` и сохраните его в `~/.config/game-vault/env`:

`mkdir -p ~/.config/game-vault && echo 'RAWG_API_KEY=ваш_ключ_api' > ~/.config/game-vault/env`

Без ключа приложение продолжит работать с локальной базой игр.
