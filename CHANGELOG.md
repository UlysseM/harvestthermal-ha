# Changelog

All notable changes to this project will be documented in this file.

## [1.1.0] - 2026-12-24

- Added login authentication support (`POST /login` + `ia_session` session cookie) for Harvest Thermal Pod firmware `v2.5.24+`.
- Updated initial setup to a 2-step config flow: enter the pod address first, then review the auto-detected pod name (prefilled from the pod's web page) and enter the password.
- Added Home Assistant reauthentication flow (`ConfigEntryAuthFailed` -> reauth prompt) and updated reconfigure flow to support changing pod name and password.

## [1.0.0] - 2026-12-21

- Original release
