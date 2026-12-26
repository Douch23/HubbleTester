#!/usr/bin/env bash
# Запуск HubbleTester: bash start.sh
# В первый раз и после обновлений сам ставит все нужное, потом сразу открывает программу в браузере.
# Все внутри функции: bash читает файл по частям, а обновление может заменить его во время работы.
set -e
cd "$(dirname "$(readlink -f "$0")")"
environment="$HOME/.hubbletester"
python="$environment/bin/python"

# Окно, открытое ярлыком, при ошибке закрылось бы раньше, чем ее успели прочитать
wait_on_error() {
    if [ "$1" != 0 ] && [ -t 0 ]; then
        echo
        echo "RU: Программа остановилась из-за ошибки. Скопируйте текст выше и пришлите разработчику. Enter закроет окно."
        echo "KZ: Бағдарлама қате салдарынан тоқтады. Жоғарыдағы мәтінді көшіріп, әзірлеушіге жіберіңіз. Enter терезені жабады."
        echo "EN: The program stopped because of an error. Copy the text above and send it to the developer. Enter closes the window."
        read -r
    fi
}

install_needed() {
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
    # python есть, а pip нет: прошлая установка прервалась на полпути
    "$python" -m pip --version > /dev/null 2>&1 || python3 -m venv --clear "$environment"
    "$python" -m pip install -r requirements.txt
    PATH="$environment/bin:$PATH" "$python" -m hubbletester.install
    cp requirements.txt "$environment/installed.txt"
}

main() {
    trap 'wait_on_error $?' EXIT
    # requirements.txt копируется в окружение, когда все установлено: совпадает, значит, ставить нечего
    cmp -s requirements.txt "$environment/installed.txt" || install_needed

    # Ярлык создается один раз для каждой папки с программой: если его удалили, сам он не вернется
    if grep -qi microsoft /proc/version && [ "$(cat "$environment/shortcut.txt" 2> /dev/null)" != "$PWD" ]; then
        if "$python" -m hubbletester.ui.desktop; then
            echo "$PWD" > "$environment/shortcut.txt"
        else
            echo "RU: Ярлык на рабочем столе создать не получилось. Закройте программу (Ctrl+C) и вставьте в PowerShell команду, которая стоит ниже."
            echo "KZ: Жұмыс үстелінде таңбаша жасау мүмкін болмады. Бағдарламаны жауып (Ctrl+C), төмендегі команданы PowerShell терезесіне қойыңыз."
            echo "EN: The desktop shortcut could not be created. Close the program (Ctrl+C) and paste the command below into PowerShell."
            echo "    wsl -u $(id -un) bash \"$PWD/start.sh\""
        fi
    fi

    # в WSL можно пропустить создание пользователя, тогда все работает от root, а MPI без этого разрешения откажется считать
    if [ "$(id -u)" = 0 ]; then
        export OMPI_ALLOW_RUN_AS_ROOT=1 OMPI_ALLOW_RUN_AS_ROOT_CONFIRM=1
    fi

    code=0
    "$python" -m hubbletester "$@" || code=$?
    if [ "$code" = 3 ]; then        # программа обновилась
        exec bash start.sh --same-page
    fi
    exit "$code"
}

main "$@"
