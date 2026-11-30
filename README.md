#

Плеер для YouTube Music и SoundCloud с общей библиотекой лайков,
персональным My Supermix, очередью и компактным окном поверх других программ.

## Скачать AppImage для Linux

Скачай `AuroraMusicPlayer-x86_64.AppImage` из
[релиза для Linux](https://github.com/worstlife123/my-music-player/releases/tag/linux-appimage).
В Dolphin открой **Свойства → Права доступа**, отметь **Исполняемый** и дважды
щёлкни файл. Python, Qt и Deno уже внутри. Для запуска из терминала открой папку
со скачанным файлом и выполни:

```bash
chmod +x AuroraMusicPlayer-x86_64.AppImage
./AuroraMusicPlayer-x86_64.AppImage
```

Если система сообщает об ошибке FUSE, запусти тот же файл с аргументом
`--appimage-extract-and-run`. Это распакует приложение во временную папку и
запустит его.

В разделе **Настройки → Общие → Обновление приложения (GitHub)** включи
**Автоматически скачивать обновления AppImage при запуске** и нажми **Сохранить**.
Когда Aurora скачает и проверит файл, нажми **Применить обновление**.
Новая версия откроется при следующем запуске плеера.

## Запуск из исходников на Linux

Для Linux x86-64 с glibc понадобятся Python 3.13, `uv` и `npm`.
Из корня репозитория выполни:

```bash
bash tools/setup_linux.sh
source .build-venv/bin/activate
python player.py
```

Для запуска окна нужен графический сеанс. Если Qt не может загрузить плагин
`xcb`, проверь системные библиотеки Qt. На Debian для `xcb` нужны в том числе
`libxcb-cursor0` и `libxkbcommon-x11-0`.

В том же Python-окружении можно проверить запуск и декодирование локального WAV
без экрана командой `python player.py --smoke-test`. Полный набор проверок
запускается командой `python -m unittest discover -s tests -v`.

Чтобы собрать AppImage самостоятельно, после установки зависимостей выполни
`bash tools/build_linux_appimage.sh`. Скрипт собирает файл в `dist/`, проверяет
запуск упакованного плеера и сохраняет SHA-256 рядом.

