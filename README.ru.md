# VQS Release Check

[![CI](https://github.com/vegacom98/vqs-release-check/actions/workflows/ci.yml/badge.svg)](https://github.com/vegacom98/vqs-release-check/actions/workflows/ci.yml) · [Windows x64](https://github.com/vegacom98/vqs-release-check/releases/latest) · [Сообщить об ошибке](https://github.com/vegacom98/vqs-release-check/issues/new?template=bug.md)

[English](README.md) · [Пример релиза](examples/bundle) · [Тесты](tests/test_release.py) · [MIT](LICENSE)

Утилита сравнивает содержимое папки или ZIP-архива со списком файлов и их контрольных сумм SHA-256. За один запуск она показывает, какие файлы пропали, какие добавились и какие изменились. Если расхождение объясняется переносами строк Windows или Unix, в отчёте будет подсказка.

Утилита выросла из проверок исходников и релизов Vega Quality System. Её можно использовать отдельно в проектах на любом языке.

## Сравнение двух проверенных релизов

Команда `diff` сравнивает два архива или каталога, предварительно проверяя файлы каждого по собственному манифесту. Код 0 означает совпадение, 1 — различия, 2 — ошибку входных данных.

```sh
python3 vqs_release.py diff old.zip new.zip --json
```

![Сравнение двух комплектов файлов в VQS](docs/release-diff.png)

Запустите `python3 examples/compare_releases.py` из каталога исходников. Скрипт создаёт два временных архива и сравнивает их. Обе проверки проходят успешно. Сравнение обнаруживает, что появился `help.txt`, исчез `legacy.ini`, изменился `app.ini`, а `COPYING` сохранился.

При `--json` поле `ok` показывает, удалось ли сверить оба комплекта с манифестами. При успешной сверке появляется поле `identical`. Если оно ложно, массивы `added`, `removed` и `changed` перечисляют различия. Поле `unchanged` содержит число совпавших файлов. Если сверка не удалась, сначала запустите `check` отдельно для каждого комплекта.

Сравниваются только пути и содержимое файлов. Переименование выглядит как удаление и добавление. Время, права файлов и способ сжатия не влияют на результат. Для сравнения с предыдущим выпуском используйте заведомо доверенную копию.

## Создание и проверка архива одной командой

Запустите `vqs-release.exe pack stage output.zip` для подготовленной папки без манифеста. Утилита вычисляет SHA-256 по записываемым байтам и повторно проверяет готовый ZIP без распаковки. Содержимое исходной папки сохраняется. В архив входят и скрытые файлы, заранее проверьте состав папки. Нельзя заменить существующий ZIP или создать его внутри исходной папки.

```sh
python3 vqs_release.py pack stage output.zip
python3 vqs_release.py check output.zip --json
```

### Windows x64

В разделе [Releases](https://github.com/vegacom98/vqs-release-check/releases/latest) скачайте архив с окончанием `-windows-x64.zip`. Распакуйте и дважды нажмите `Run demo.cmd`. Перетащите ZIP или папку на `Check release.cmd`. В архиве есть `vqs-release.exe`. Установка интерпретатора и права администратора не нужны. Сборка без цифровой подписи.

## Быстрый запуск

Нужен Python 3.10 или новее. Для запуска скрипта достаточно стандартной библиотеки. В Windows вместо `python3` можно использовать `py -3`.

```sh
python3 vqs_release.py check examples/bundle
```

```text
PASS  checked=2/2  changed=0  missing=0  extra=0
```

Оба файла из примера совпадают с манифестом. Чтобы установить команду `vqs-release`, выполните в виртуальном окружении `python3 -m pip install .`.

## Проверка своего релиза

1. Соберите в новой папке `stage` только файлы, которые планируете выпустить. Проверьте и скрытые файлы.
2. Создайте манифест и проверьте папку. Команда `create` сохраняет список файлов с контрольными суммами и отказывается перезаписывать его.
3. Упакуйте папку вместе с манифестом. Проверьте готовый архив перед публикацией.

```sh
python3 vqs_release.py create stage
python3 vqs_release.py check stage
python3 -m zipfile -c release.zip stage
python3 vqs_release.py check release.zip --json
```

В ZIP файлы могут лежать в корне или в одной общей папке. Утилита читает архив без распаковки. Проверка не меняет исходные данные. Регистр букв в именах важен. Пустые каталоги не учитываются.

## Как читать отчёт

Например, при упаковке в папку попал лишний журнал, а в файле настроек изменились переносы строк.

```text
FAIL  checked=2/2  changed=1  missing=0  extra=1
  extra   'build.log'
  changed 'app.toml'  (matches after conversion to LF)
```

Подсказка `LF` означает, что после замены переносов строк на LF контрольная сумма совпала бы. Исходный файл по-прежнему считается изменённым. Сначала выясните, на каком этапе поменялись байты. Подсказка доступна для файлов размером до 8 МиБ без нулевых байтов.

| Код завершения | Что произошло |
| --- | --- |
| 0 | Все файлы совпали и лишних нет либо манифест создан |
| 1 | Есть изменённые, пропущенные или лишние файлы |
| 2 | Некорректные данные, ошибка аргументов, чтения или записи |

Режим `check --json` выводит результат для автоматической обработки. Поле `matches_after_eol` связывает путь с ожидаемым форматом переносов строк. Для сборочного конвейера используйте код завершения команды.

## Формат и ограничения

- Имя по умолчанию — `SOURCE-MANIFEST-SHA256.txt`. Для другого имени укажите, например, `--manifest SHA256SUMS` в обеих командах.
- В каждой строке UTF-8 записаны 64 шестнадцатеричные цифры SHA-256, два пробела и относительный путь. Допускаются BOM, разделители путей Windows, префикс `./` и маркер ` *`. Экранированные имена GNU не поддерживаются.
- Утилита отклоняет повторы файлов, символьные ссылки, выход за пределы каталога, зашифрованные записи ZIP, пустой манифест и ссылку манифеста на самого себя.
- Ограничения для манифеста — 8 МиБ и 49 999 путей. Для ZIP — 50 000 записей и 8 ГиБ заявленного размера после распаковки. Проверяйте собственные сборки и папки, которые во время проверки не меняются.
- Совпадение с вложенным манифестом подтверждает внутреннюю согласованность. Если одновременно заменить файлы и их контрольные суммы, проверка тоже пройдёт. Для подтверждения происхождения релиза отдельно проверяйте подпись издателя.

## Проверка на двух архивах с исходниками

В Linux мы проверили два ZIP-архива по уже вложенным в них манифестам. В первом совпали все 835 файлов. Во втором побайтно совпали 534 файла из 986. Для остальных 452 файлов совпадение удалось получить только после преобразования переносов строк в LF в памяти. Архив не прошёл проверку.

Оба архива закрыты. В [наборе тестов](tests/test_release.py) случай с переносами строк воспроизводится на вымышленных данных. Там же есть примеры с пропавшими и лишними файлами, дубликатами путей и повреждённым ZIP.

## Открытые примеры проверки релизов

Эти четыре проекта того же автора используют VQS при подготовке релизов. В таблице приведены результаты проверки исходных файлов версии 0.2.0. Скачай архив с окончанием `-source.zip`. Он содержит `SOURCE-MANIFEST-SHA256.txt`. Автоматические архивы GitHub с пометкой *Source code* собираются отдельно, в них этот манифест не входит.

| Проект | Исходный код | Проверено файлов | Windows x64 |
| --- | --- | ---: | --- |
| [VegaClient Inventory](https://github.com/vegacom98/vega-client-inventory) | [vega-client-inventory-0.2.0-source.zip](https://github.com/vegacom98/vega-client-inventory/releases/download/v0.2.0/vega-client-inventory-0.2.0-source.zip) | 17/17 | [ZIP](https://github.com/vegacom98/vega-client-inventory/releases/download/v0.2.0/vega-client-inventory-0.2.0-windows-x64.zip) |
| [VegaServer Inventory](https://github.com/vegacom98/vega-server-inventory) | [vega-server-inventory-0.2.0-source.zip](https://github.com/vegacom98/vega-server-inventory/releases/download/v0.2.0/vega-server-inventory-0.2.0-source.zip) | 17/17 | [ZIP](https://github.com/vegacom98/vega-server-inventory/releases/download/v0.2.0/vega-server-inventory-0.2.0-windows-x64.zip) |
| [AutoPilotVPN Selector](https://github.com/vegacom98/autopilotvpn-selector) | [autopilotvpn-selector-0.2.0-source.zip](https://github.com/vegacom98/autopilotvpn-selector/releases/download/v0.2.0/autopilotvpn-selector-0.2.0-source.zip) | 16/16 | [ZIP](https://github.com/vegacom98/autopilotvpn-selector/releases/download/v0.2.0/autopilotvpn-selector-0.2.0-windows-x64.zip) |
| [Vega Network Monitor](https://github.com/vegacom98/vega-network-monitor) | [vega-network-monitor-0.2.0-source.zip](https://github.com/vegacom98/vega-network-monitor/releases/download/v0.2.0/vega-network-monitor-0.2.0-source.zip) | 17/17 | [ZIP](https://github.com/vegacom98/vega-network-monitor/releases/download/v0.2.0/vega-network-monitor-0.2.0-windows-x64.zip) |

```sh
python3 vqs_release.py check vega-client-inventory-0.2.0-source.zip
```

```text
PASS  checked=17/17  changed=0  missing=0  extra=0
```

[Сквозной тест на Windows](https://github.com/vegacom98/vqs-release-check/actions/workflows/windows-integration.yml) скачивает пять ZIP-архивов, включая VQS, и сверяет SHA-256 каждого до распаковки. Затем он проверяет манифесты, передаёт демонстрационный снимок VegaClient в VegaServer, сверяет отчёты JSON, CSV и HTML и запускает примеры двух других утилит. Отдельная проверка меняет LF на CRLF и ожидает код возврата 1 с указанием причины.

### Добавление проверки в GitHub Actions

Добавь эти два шага в задание с Python 3.10 или новее после создания `dist/release.zip` с манифестом. Версия VQS закреплена за коммитом релиза 0.2.0.

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
  with:
    repository: vegacom98/vqs-release-check
    ref: b8b1ba69d6c63f5cf02863e6e1b734fe0db48847
    path: .vqs-tool
    persist-credentials: false
- run: python .vqs-tool/vqs_release.py check dist/release.zip --json
```

## Участие в разработке

```sh
python3 -m unittest discover -s tests -v
```

В сообщении об ошибке укажите ОС, версию Python, ожидаемый результат и небольшой воспроизводимый пример с вымышленными данными. Уберите из примера личные пути, закрытые сборки и учётные данные. К исправлению приложите тест, который можно запустить без сети.

## Как повторить автоматические проверки

GitHub Actions запускает тесты и сгенерированные сценарии на Linux и Windows при изменениях в main, в запросах на слияние и ежедневно в 00:07 UTC. Для повтора с той же версией среды укажите идентификатор запуска из отчёта в `VEGA_SEED`. Журналы упавших тестов хранятся 14 дней. Ежедневный запуск имеет доступ только на чтение и не публикует релизы.
