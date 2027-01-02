## Trace changes from Git to the release ZIP

Thanks to [Yu Lin](https://github.com/orgs/community/discussions/217081#discussioncomment-21002447) for the three-way comparison. A checksum mismatch can now be traced to checkout, a later build step or both. The new diagnostic can also reveal two changes that cancel each other out.

- Run `vqs-release snapshot checkout.json --all` from the root of a clean Git checkout before building. You can list individual tracked paths in place of `--all`.
- Run `vqs-release trace checkout.json release.zip` or point it at a staging directory. Add `--json` for full SHA-256 values. Only the snapshot step needs Git.
- Keep using `check` to validate the complete manifest. The release build now runs both checks on the source ZIP. This repository pins LF for text and CRLF for Windows command scripts.

[Worked example and exit codes](https://github.com/vegacom98/vqs-release-check/blob/v0.4.0/README.md#where-did-the-bytes-change)

## Windows x64

Extract `vqs-release-check-0.4.0-windows-x64.zip` and double-click `Run demo.cmd`. Drop a ZIP or folder onto `Check release.cmd`. The portable build is unsigned and includes `vqs-release.exe`. No separate Python installation or administrator access is required.

## По-русски

Новые команды помогают выяснить, когда изменился файл. Сразу после получения чистой рабочей копии выполните `vqs-release snapshot checkout.json --all`. После сборки выполните `vqs-release trace checkout.json release.zip`. В отчёте видны даже две смены переносов строк, которые вернули файл к исходному виду. Только первая команда требует Git. Для полной проверки архива по манифесту используйте `check`.

Распакуйте архив для Windows x64 и запустите `Run demo.cmd`. Перетащите ZIP или папку на `Check release.cmd`. Сборка без цифровой подписи. [Примеры на русском](https://github.com/vegacom98/vqs-release-check/blob/v0.4.0/README.ru.md).

## Verification

The attached Windows and source packages contain VQS file manifests. Compare the downloaded ZIP against `SHA256SUMS` before use. The manifest checks consistency. It cannot authenticate the publisher. [Build and test history](https://github.com/vegacom98/vqs-release-check/actions/workflows/ci.yml).
