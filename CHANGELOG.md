# Changelog

## 1.0.0
- First release: hide single messages, clear chat locally, history/restore modal, banner, separators cleanup.
- Fix: chat bar buttons called a React hook after an early return (hook order changed when `isMainChat` flipped).

## 1.0.1
- Fix: compatibility with Vencord 1.15.17 (`Button` now imported from `@components/Button`).

## 1.0.2
- Builds and runs in Equicord/Equibop; checked against Discord build 697750 (December 2026).
- Check, four times a day, of Discord's code that opens an issue when the plugin stops fitting.
