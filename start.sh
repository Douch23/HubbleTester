#!/usr/bin/env bash
# Запуск HubbleTester: bash start.sh
# В первый раз и после обновлений сам ставит все нужное, потом сразу открывает программу в браузере.
set -e
cd "$(dirname "$(readlink -f "$0")")"
environment="$HOME/.hubbletester"
python="$environment/bin/python"

# requirements.txt копируется в окружение, когда все установлено: совпадает, значит, ставить нечего
if ! cmp -s requirements.txt "$environment/installed.txt"; then
    echo "RU: Готовлю программу, это займет несколько минут. Если появится вопрос о пароле, при вводе он не виден."
    echo "KZ: Бағдарлама дайындалып жатыр, бұл бірнеше минут алады. Құпиясөз сұралса, енгізген кезде ол көрінбейді."
    echo "EN: Setting up, this takes a few minutes. If you are asked for a password, it is not shown while you type."
    missing=
    for tool in make g++ gfortran mpicc mpirun; do
        command -v "$tool" > /dev/null || missing=yes
    done
    python3 -c "import ensurepip" 2> /dev/null || missing=yes
    if [ -n "$missing" ]; then
        sudo apt-get update
        sudo apt-get install -y python3-venv build-essential gfortran python3-dev openmpi-bin libopenmpi-dev
    fi
    [ -x "$python" ] || python3 -m venv "$environment"
    "$python" -m pip install -r requirements.txt
    PATH="$environment/bin:$PATH" "$python" -m hubbletester.install
    cp requirements.txt "$environment/installed.txt"
fi
exec "$python" -m hubbletester
