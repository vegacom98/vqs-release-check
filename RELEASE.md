## Compare two verified releases

Use `diff` to list files added, removed or changed between two ZIPs or directories. Both payloads must match their own manifests. A comparison returns 0 for identical payloads, 1 for differences and 2 for invalid inputs.

```sh
python3 vqs_release.py diff old.zip new.zip --json
```

## Windows x64

Download `vqs-release-check-0.3.0-windows-x64.zip`, extract it and double-click `Run demo.cmd`. Drop a ZIP or folder onto `Check release.cmd`. The unsigned portable build includes `vqs-release.exe` and runs without a separate interpreter. No administrator access is required.

## По-русски

Команда `diff` сравнивает два архива или каталога, предварительно проверяя файлы каждого по собственному манифесту. Код 0 означает совпадение, 1 — различия, 2 — ошибку входных данных.

Распакуйте архив для Windows x64 и запустите `Run demo.cmd`. Перетащите ZIP или папку на `Check release.cmd`. Сборка без цифровой подписи. [Инструкция на русском](https://github.com/vegacom98/vqs-release-check/blob/v0.3.0/README.ru.md).

## Verification

The attached Windows and source packages contain VQS file manifests. Compare the downloaded ZIP against `SHA256SUMS` before use. The manifest checks consistency. It cannot authenticate the publisher. [Build and test history](https://github.com/vegacom98/vqs-release-check/actions/workflows/ci.yml).
