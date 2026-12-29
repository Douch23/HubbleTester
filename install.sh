#!/usr/bin/env bash
# Установка HubbleTester одной командой, она есть в начале README.
# Скачивает программу в папку HubbleTester и запускает start.sh, который ставит все остальное.
set -e

newest() {
    git -C "$folder" tag --list "v*" --sort=-version:refname | head -n 1
}

main() {
    folder="$HOME/HubbleTester"
    if ! command -v git > /dev/null; then
        sudo apt-get update
        sudo apt-get install -y git
    fi
    if [ ! -d "$folder/.git" ]; then
        if [ -e "$folder" ]; then
            echo "RU: Папка $folder уже есть, но программа попала туда другим способом. Переименуйте ее и повторите команду."
            echo "KZ: $folder папкасы бұрыннан бар, бірақ бағдарлама оған басқа жолмен түскен. Оның атын өзгертіп, команданы қайталаңыз."
            echo "EN: The folder $folder already exists, but it was not created by this command. Rename it and try again."
            exit 1
        fi
        git clone https://github.com/Douch23/HubbleTester.git "$folder"
        version=$(newest)
        if [ -n "$version" ]; then
            git -C "$folder" checkout --quiet --detach "$version"
        fi
    else
        # повторный запуск, например после неудачной установки: в новой версии ошибка может быть уже исправлена
        git -C "$folder" fetch --quiet --tags origin || true
        version=$(newest)
        if [ -n "$version" ]; then
            git -C "$folder" merge --quiet --ff-only "$version" || true
        fi
    fi
    # вопросы и ответы идут через окно терминала: обычный ввод занят самим этим файлом
    exec bash "$folder/start.sh" < /dev/tty
}

main
