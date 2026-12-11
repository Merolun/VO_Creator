# VO_Creator

Desktop tool (Windows, Python + tkinter) that turns a VO spreadsheet (.xlsx) into ElevenLabs placeholder voice-over files and a ready-to-edit REAPER project.

## Languages

- Code identifiers and comments: English.
- User interface text: French.

## Commands

- Install: `pip install -r requirements.txt` (only dependency: `openpyxl`).
- Tests: `python -m unittest` (from the repo root; `python -W error -m unittest` to fail on warnings).
- Run: `python -m vo_creator`, or double-click `Lancer VO Creator.bat` (installs `openpyxl` if missing, starts with `pythonw`).

## Module map (`vo_creator/`)

Each module is one file with a documented public contract; error types live in `errors.py`.

- `errors.py`: typed error hierarchy (base `VoCreatorError`).
- `models.py`: shared types `VoEntry`, `SheetContents`, `OnomatopoeiaRule`, `PromptSettings`, `PromptResult`.
- `spreadsheet.py`: `list_sheets`, `read_sheet` (.xlsx -> entries + characters).
- `prompt.py`: `build_prompt` (entry + settings -> text sent to eleven_v3).
- `existing.py`: `find_character_folders`, `find_existing_names`.
- `layout.py`: output folder layout of a run (`run_paths`, `character_output_folder`).
- `audio.py`: `pcm_to_wav`, `pcm_duration_seconds` (16-bit mono PCM).
- `http_transport.py`: `HttpTransport` protocol + `UrllibTransport`.
- `elevenlabs.py`: protocols `SpeechSynthesizer`, `VoiceDesigner`, `AccountChecker`; `OutputFormat`, `SynthesisResult`, `VoicePreview`, `Credits`; `raise_for_status`.
- `elevenlabs_tts.py`, `elevenlabs_voice_design.py`, `elevenlabs_account.py` (credits, used by "Tester la clé"): real HTTP clients.
- `fake_elevenlabs.py`: `FakeElevenLabs`, deterministic test double of the three protocols.
- `reaper.py`: `build_project` (template + items -> .rpp text).
- `pipeline.py`: `plan_run` (no network), `execute_run` (client, clock, progress callback and `should_stop` cancellation check injected).
- `config.py`: `AppConfig`, `load_config`, `save_config`, `default_config_path` (`%APPDATA%\VO_Creator\config.json`; never the API key).
- `ui.py`: tkinter `main` (main window, voice dialog, preview-before-generation dialog, end-of-run report).
- `ui_state.py`: non-graphical UI logic (character list, form validation, row status, preview rows, French messages); unit-tested.

## User documentation

- `README.md` (overview, quick start) and `docs/HOW_TO.md` (step-by-step guide, French), screenshots in `docs/images/`.
- Screenshots show synthetic demo data only (`Testchar`, `Otherchar`, drive `V:`): never real project names or personal paths.
- Any UI change must be reflected in `docs/HOW_TO.md` (and its screenshots when the window changes).

Test fixtures: `tests/fixture_files.py` (`build_test_workbook`, `TEMPLATE_PATH` -> `tests/fixtures/template.rpp`). Synthetic data only; `Source Exemple/` is confidential and never committed.

## Agent skills

### Issue tracker

Issues and specs live in GitHub Issues of `Merolun/VO_Creator`, via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Default vocabulary: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
