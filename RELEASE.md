## Create and verify a release ZIP in one pass

Run `vqs-release.exe pack stage output.zip` against a reviewed folder with no existing manifest. The tool writes hashes for the exact bytes it copies, then checks the finished archive without extracting it. Source files stay untouched. It refuses to overwrite a ZIP or put it inside the input directory. File order and ZIP timestamps are fixed. Byte-for-byte reproducibility requires the same compression library.

## Windows x64

Download `vqs-release-check-0.2.0-windows-x64.zip`, extract it and double-click `Run demo.cmd`. Drop a ZIP or folder onto `Check release.cmd`. The unsigned portable build includes `vqs-release.exe` and runs without a separate interpreter. No administrator access is required.

## По-русски

Запустите `vqs-release.exe pack stage output.zip` для подготовленной папки без манифеста. Утилита вычисляет SHA-256 по записываемым байтам и повторно проверяет готовый ZIP без распаковки. Содержимое исходной папки сохраняется. В архив входят и скрытые файлы, заранее проверьте состав папки. Нельзя заменить существующий ZIP или создать его внутри исходной папки.

Распакуйте архив для Windows x64 и запустите `Run demo.cmd`. Перетащите ZIP или папку на `Check release.cmd`. Сборка без цифровой подписи. [Инструкция на русском](https://github.com/vegacom98/vqs-release-check/blob/v0.2.0/README.ru.md).

## Verification

The attached Windows and source packages contain VQS file manifests. Compare the downloaded ZIP against `SHA256SUMS` before use. The manifest checks consistency. It cannot authenticate the publisher. [Build and test history](https://github.com/vegacom98/vqs-release-check/actions/workflows/ci.yml).
