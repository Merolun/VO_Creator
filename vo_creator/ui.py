"""tkinter user interface (French texts), thin layer over the pipeline and the clients. Owner: ticket #9.

Rules and state live in `ui_state` (testable without a display); this module only holds widgets.
"""

import os
import queue
import threading
import tkinter as tk
import winsound
from collections.abc import Callable, Mapping
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Any

from vo_creator import existing, pipeline, spreadsheet
from vo_creator.config import AppConfig, VoiceAssignment, default_config_path, load_config, save_config
from vo_creator.elevenlabs import API_KEY_ENV_VAR, AccountChecker, Credits, SpeechSynthesizer, VoiceDesigner, VoicePreview
from vo_creator.elevenlabs_account import ElevenLabsAccountClient
from vo_creator.elevenlabs_tts import ElevenLabsSpeechClient
from vo_creator.elevenlabs_voice_design import ElevenLabsVoiceDesignClient
from vo_creator.errors import AuthenticationError, ConfigError, VoCreatorError
from vo_creator.fake_elevenlabs import FakeElevenLabs
from vo_creator.http_transport import UrllibTransport
from vo_creator.models import INTENSITY_SCALES
from vo_creator.ui_state import (
    CharacterList,
    FormValues,
    build_execution_request,
    build_plan_request,
    describe_error,
    folder_warnings,
    format_credits,
    format_onomatopoeia,
    format_plan_summary,
    format_progress,
    format_report,
    parse_onomatopoeia,
    preview_rows,
    row_status,
    to_config,
    validate_form,
)

FAKE_CLIENT_ENV_VAR = "VO_CREATOR_FAKE_CLIENT"
POLL_INTERVAL_MS = 100
WINDOW_TITLE = "VO Creator"
CHECKED_MARK = "☑"
UNCHECKED_MARK = "☐"
REVIEW_TAG = "review"
NO_ASSETS_ROOT_WARNING = "Racine des assets non renseignée : les fichiers existants ne pourront pas être détectés."
REVIEW_BACKGROUND = "#fff3c4"
ONOMATOPOEIA_LINES = 10
SHOW_ADVANCED = "Onomatopées (avancé) ▸"
HIDE_ADVANCED = "Onomatopées (avancé) ▾"
Clients = tuple[SpeechSynthesizer, VoiceDesigner, AccountChecker]
ClientFactory = Callable[[str], Clients]


def make_clients(api_key: str, env: Mapping[str, str] = os.environ) -> Clients:
    """Build the ElevenLabs clients: the fake one when `VO_CREATOR_FAKE_CLIENT` is set, else the real ones.

    Raises:
        AuthenticationError: Real clients with an empty `api_key`, or one containing spaces or line breaks.
    """
    if env.get(FAKE_CLIENT_ENV_VAR):
        fake = FakeElevenLabs()
        return fake, fake, fake
    if any(char.isspace() for char in api_key):
        # A key pasted with extra text would otherwise fail deep in urllib as "Invalid header value".
        raise AuthenticationError("la clé contient des espaces ou des retours à la ligne : recollez uniquement la clé.")
    transport = UrllibTransport()
    return (ElevenLabsSpeechClient(api_key, transport), ElevenLabsVoiceDesignClient(api_key, transport),
            ElevenLabsAccountClient(api_key, transport))


class BackgroundRunner:
    """Runs work in a thread; results reach the Tk thread through a queue polled with `after`."""

    def __init__(self, root: tk.Misc) -> None:
        self._root = root
        self._queue: queue.Queue[tuple[Callable[[Any], None], Any]] = queue.Queue()
        self._timer = ""
        root.bind("<Destroy>", lambda _event: root.after_cancel(self._timer), add="+")
        self._poll()

    def submit(
        self,
        work: Callable[[Callable[[Any], None]], Any],
        on_event: Callable[[Any], None],
        on_done: Callable[[Any], None],
        on_error: Callable[[Exception], None],
    ) -> None:
        """Run `work(emit)` in a thread; `emit(x)` calls `on_event(x)` later in the Tk thread."""

        def target() -> None:
            try:
                result = work(lambda event: self._queue.put((on_event, event)))
            except Exception as error:  # noqa: BLE001 - everything is reported to the Tk thread
                self._queue.put((on_error, error))
            else:
                self._queue.put((on_done, result))

        threading.Thread(target=target, daemon=True).start()

    def _poll(self) -> None:
        while True:
            try:
                callback, argument = self._queue.get_nowait()
            except queue.Empty:
                break
            callback(argument)
        self._timer = self._root.after(POLL_INTERVAL_MS, self._poll)


class VoiceDialog(tk.Toplevel):
    """Assigns a voice to a character: pasted voice_id, or Voice Design proposals to listen to."""

    def __init__(self, app: "App", character: str) -> None:
        super().__init__(app.root)
        self.title(f"Voix de {character}")
        self._app = app
        self._character = character
        self._previews: tuple[VoicePreview, ...] = ()
        current = app.voices.get(character, VoiceAssignment(""))
        self._voice_id = tk.StringVar(value=current.voice_id)
        self._status = tk.StringVar()
        self._build(current.description)

    def _build(self, description: str) -> None:
        ttk.Label(self, text="voice_id existant :").grid(row=0, column=0, sticky="w", padx=6, pady=4)
        ttk.Entry(self, textvariable=self._voice_id, width=40).grid(row=0, column=1, padx=6)
        ttk.Button(self, text="Utiliser ce voice_id", command=self._use_voice_id).grid(row=0, column=2, padx=6)
        ttk.Label(self, text="Ou décrire la voix :").grid(row=1, column=0, sticky="nw", padx=6, pady=4)
        self._description = tk.Text(self, width=40, height=4)
        self._description.insert("1.0", description)
        self._description.grid(row=1, column=1, padx=6)
        ttk.Button(self, text="Proposer 3 voix", command=self._design).grid(row=1, column=2, padx=6)
        self._previews_frame = ttk.Frame(self)
        self._previews_frame.grid(row=2, column=0, columnspan=3, pady=6)
        ttk.Label(self, textvariable=self._status).grid(row=3, column=0, columnspan=3, pady=4)

    def _use_voice_id(self) -> None:
        voice_id = self._voice_id.get().strip()
        if not voice_id:
            self._status.set("Saisissez un voice_id.")
            return
        self._app.set_voice(self._character, VoiceAssignment(voice_id))
        self.destroy()

    def _design(self) -> None:
        description = self._description.get("1.0", "end").strip()
        if not description:
            self._status.set("Décrivez la voix.")
            return
        self._status.set("Génération des propositions...")
        self._app.run_job(lambda _emit: self._app.clients()[1].design_voice(description), self._show_previews, self._fail)

    def _show_previews(self, previews: tuple[VoicePreview, ...]) -> None:
        self._previews = previews
        self._status.set("Écoutez puis choisissez une proposition.")
        for child in self._previews_frame.winfo_children():
            child.destroy()
        for index, preview in enumerate(previews):
            ttk.Label(self._previews_frame, text=f"Voix {index + 1}").grid(row=index, column=0, padx=4)
            ttk.Button(self._previews_frame, text="Écouter", command=lambda p=preview: play_wav(p.wav_audio)).grid(row=index, column=1)
            ttk.Button(self._previews_frame, text="Choisir", command=lambda p=preview: self._choose(p)).grid(row=index, column=2)

    def _choose(self, preview: VoicePreview) -> None:
        description = self._description.get("1.0", "end").strip()
        self._status.set("Création de la voix...")

        def create(_emit: Callable[[Any], None]) -> str:
            return self._app.clients()[1].create_voice(preview.generated_voice_id, self._character, description)

        def done(voice_id: str) -> None:
            self._app.set_voice(self._character, VoiceAssignment(voice_id, description))
            self.destroy()

        self._app.run_job(create, done, self._fail)

    def _fail(self, error: Exception) -> None:
        self._status.set(describe_error(error))


def play_wav(wav_audio: bytes) -> None:
    """Play a WAV file held in memory, without blocking the window."""
    # winsound refuses SND_ASYNC with SND_MEMORY: play synchronously in a daemon thread instead.
    threading.Thread(target=winsound.PlaySound, args=(wav_audio, winsound.SND_MEMORY), daemon=True).start()


class App:
    """Main window."""

    def __init__(self, root: tk.Tk, config_path: Path, client_factory: ClientFactory = make_clients,
                 clock: Callable[[], datetime] = datetime.now, env: Mapping[str, str] = os.environ) -> None:
        self.root = root
        self._config_path = config_path
        self._client_factory = client_factory
        self._clock = clock
        self._config = self._load(config_path)
        self.voices: dict[str, VoiceAssignment] = dict(self._config.voices)
        self.characters = CharacterList(())
        self._runner = BackgroundRunner(root)
        self._busy = False
        root.title(WINDOW_TITLE)
        self._build(env.get(API_KEY_ENV_VAR, ""))
        root.protocol("WM_DELETE_WINDOW", self._close)

    @staticmethod
    def _load(path: Path) -> AppConfig:
        try:
            return load_config(path)
        except ConfigError as error:
            messagebox.showwarning(WINDOW_TITLE, f"{describe_error(error)}\nValeurs par défaut utilisées.")
            return AppConfig()

    # --- widgets ---

    def _build(self, api_key: str) -> None:
        c = self._config
        self._vars = {
            "spreadsheet": tk.StringVar(value=str(c.spreadsheet_path or "")),
            "sheet": tk.StringVar(value=c.sheet_name),
            "assets": tk.StringVar(value=str(c.assets_root or "")),
            "template": tk.StringVar(value=str(c.template_path or "")),
            "output": tk.StringVar(value=str(c.output_root or "")),
            "scale": tk.IntVar(value=c.prompt.intensity_scale),
            "api_key": tk.StringVar(value=api_key),
            "force": tk.BooleanVar(value=False),
        }
        frame = ttk.Frame(self.root, padding=8)
        frame.pack(fill="both", expand=True)
        self._build_settings(frame)
        self._build_characters(frame)
        self._build_run(frame)
        self._onomatopoeia.insert("1.0", format_onomatopoeia(c.prompt))

    def _build_settings(self, parent: ttk.Frame) -> None:
        box = ttk.LabelFrame(parent, text="Réglages", padding=6)
        box.pack(fill="x")
        rows = [("Tableur (.xlsx)", "spreadsheet", "file"), ("Racine des assets", "assets", "dir"),
                ("Gabarit (.rpp)", "template", "file"), ("Dossier de sortie", "output", "dir")]
        for row, (label, key, kind) in enumerate(rows):
            ttk.Label(box, text=label).grid(row=row, column=0, sticky="w")
            ttk.Entry(box, textvariable=self._vars[key], width=60).grid(row=row, column=1, padx=4)
            ttk.Button(box, text="Parcourir", command=lambda k=key, d=kind: self._browse(k, d)).grid(row=row, column=2)
        ttk.Label(box, text="Onglet").grid(row=4, column=0, sticky="w")
        self._sheet_box = ttk.Combobox(box, textvariable=self._vars["sheet"], width=40)
        self._sheet_box.grid(row=4, column=1, sticky="w", padx=4)
        self._sheet_box.bind("<<ComboboxSelected>>", lambda _event: self._load_sheet())
        ttk.Button(box, text="Recharger", command=self._load_sheet).grid(row=4, column=2)
        ttk.Label(box, text="Échelle d'intensité").grid(row=6, column=0, sticky="w")
        scales = ttk.Frame(box)
        scales.grid(row=6, column=1, sticky="w")
        for scale in INTENSITY_SCALES:
            ttk.Radiobutton(scales, text=f"1-{scale}", value=scale, variable=self._vars["scale"]).pack(side="left")
        self._build_api_key(box)
        self._build_advanced(box)

    def _build_api_key(self, box: ttk.LabelFrame) -> None:
        ttk.Label(box, text="Clé API (non enregistrée)").grid(row=7, column=0, sticky="w")
        line = ttk.Frame(box)
        line.grid(row=7, column=1, columnspan=2, sticky="w", padx=4)
        ttk.Entry(line, textvariable=self._vars["api_key"], show="*", width=40).pack(side="left")
        ttk.Button(line, text="Tester la clé", command=self._test_key).pack(side="left", padx=4)
        self._key_status = tk.StringVar()
        ttk.Label(line, textvariable=self._key_status).pack(side="left")

    def _build_advanced(self, box: ttk.LabelFrame) -> None:
        self._advanced_toggle = ttk.Button(box, text=SHOW_ADVANCED, command=self._toggle_advanced)
        self._advanced_toggle.grid(row=8, column=0, sticky="nw", pady=2)
        self._advanced = ttk.Frame(box)
        hint = "Une règle par ligne : mots-clés = son | son | ...\nLa ligne « * = ... » donne le son par défaut."
        ttk.Label(self._advanced, text=hint, justify="left").pack(anchor="w")
        self._onomatopoeia = tk.Text(self._advanced, width=60, height=ONOMATOPOEIA_LINES)
        self._onomatopoeia.pack(anchor="w")

    def _toggle_advanced(self) -> None:
        if self._advanced.winfo_ismapped():
            self._advanced.grid_remove()
            self._advanced_toggle.configure(text=SHOW_ADVANCED)
            return
        self._advanced.grid(row=8, column=1, columnspan=2, sticky="w", padx=4, pady=2)
        self._advanced_toggle.configure(text=HIDE_ADVANCED)

    def _build_characters(self, parent: ttk.Frame) -> None:
        box = ttk.LabelFrame(parent, text="Personnages", padding=6)
        box.pack(fill="both", expand=True, pady=4)
        columns = ("check", "name", "files", "status", "folder", "voice")
        self._tree = ttk.Treeview(box, columns=columns, show="headings", height=6, selectmode="extended")
        for column, title, width in zip(columns, ("", "Personnage", "Fichiers", "Statut", "Dossier", "Voix"), (30, 150, 60, 150, 280, 180)):
            self._tree.heading(column, text=title)
            self._tree.column(column, width=width)
        self._tree.pack(side="left", fill="both", expand=True)
        self._tree.bind("<Button-1>", self._on_tree_click)
        self._tree.bind("<Double-1>", self._on_tree_double_click)
        buttons = ttk.Frame(box)
        buttons.pack(side="left", fill="y", padx=4)
        for text, command in (("Renommer / fusionner", self._rename), ("Dossier...", self._choose_folder), ("Voix...", self._edit_voice)):
            ttk.Button(buttons, text=text, command=command).pack(fill="x", pady=2)

    def _build_run(self, parent: ttk.Frame) -> None:
        ttk.Checkbutton(parent, text="Forcer la régénération", variable=self._vars["force"]).pack(anchor="w")
        buttons = ttk.Frame(parent)
        buttons.pack(anchor="w", pady=4)
        self._run_button = ttk.Button(buttons, text="Planifier et générer", command=self._plan)
        self._run_button.pack(side="left")
        self._cancel_button = ttk.Button(buttons, text="Annuler", command=self._cancel, state="disabled")
        self._cancel_button.pack(side="left", padx=4)
        self._cancel_event = threading.Event()
        self._progress = ttk.Progressbar(parent, mode="determinate")
        self._progress.pack(fill="x")
        self._log = tk.Text(parent, height=10, state="disabled")
        self._log.pack(fill="both", expand=True)

    # --- helpers ---

    def clients(self) -> Clients:
        """Clients built with the current API key field (not saved anywhere)."""
        return self._client_factory(self._vars["api_key"].get().strip())

    def run_job(self, work: Callable[[Callable[[Any], None]], Any], on_done: Callable[[Any], None],
                on_error: Callable[[Exception], None], on_event: Callable[[Any], None] = lambda _event: None) -> None:
        """Run `work` in the worker thread; callbacks run in the Tk thread."""
        self._runner.submit(work, on_event, on_done, on_error)

    def set_voice(self, character: str, voice: VoiceAssignment) -> None:
        """Remember the voice of a character and refresh the list."""
        self.voices[character] = voice
        self._refresh_tree()
        self._save()

    def _form(self) -> FormValues:
        scale = self._vars["scale"].get()
        prompt = parse_onomatopoeia(self._onomatopoeia.get("1.0", "end"), scale)
        return FormValues(
            self._vars["spreadsheet"].get(), self._vars["sheet"].get(), self._vars["assets"].get(),
            self._vars["template"].get(), self._vars["output"].get(),
            prompt, self._vars["force"].get(),
        )

    def _save(self) -> None:
        try:
            self._config = to_config(self._form(), self._config, self.voices)
            save_config(self._config, self._config_path)
        except (ValueError, VoCreatorError) as error:
            self._write_log(describe_error(error))

    def _write_log(self, line: str) -> None:
        self._log.configure(state="normal")
        self._log.insert("end", line + "\n")
        self._log.see("end")
        self._log.configure(state="disabled")

    def _set_running(self, running: bool) -> None:
        self._busy = running
        self._run_button.configure(state="disabled" if running else "normal")
        self._cancel_button.configure(state="normal" if running else "disabled")

    def _cancel(self) -> None:
        self._cancel_event.set()
        self._cancel_button.configure(state="disabled")
        self._write_log("Annulation demandée : arrêt après le fichier en cours...")

    def _test_key(self) -> None:
        self._key_status.set("Test en cours...")

        def shown(credits: Credits) -> None:
            self._key_status.set(format_credits(credits))

        def failed(error: Exception) -> None:
            self._key_status.set(f"❌ {describe_error(error)}")

        self.run_job(lambda _emit: self.clients()[2].credits(), shown, failed)

    def _show_error(self, error: Exception) -> None:
        self._set_running(False)
        messagebox.showerror(WINDOW_TITLE, describe_error(error))

    def _browse(self, key: str, kind: str) -> None:
        chosen = filedialog.askdirectory() if kind == "dir" else filedialog.askopenfilename()
        if not chosen:
            return
        self._vars[key].set(chosen)
        if key == "spreadsheet":
            self._list_sheets(Path(chosen))
        elif key == "assets" and self.characters.entries:
            self._load_sheet()  # re-detect the character folders under the new root

    def _list_sheets(self, path: Path) -> None:
        try:
            sheets = spreadsheet.list_sheets(path)
        except VoCreatorError as error:
            self._show_error(error)
            return
        self._sheet_box.configure(values=sheets)
        self._vars["sheet"].set(sheets[0] if sheets else "")
        if sheets:
            self._load_sheet()

    # --- characters ---

    def _load_sheet(self) -> None:
        try:
            contents = spreadsheet.read_sheet(Path(self._vars["spreadsheet"].get().strip()), self._vars["sheet"].get())
        except VoCreatorError as error:
            self._show_error(error)
            return
        self.characters = CharacterList(contents.entries)
        root_text = self._vars["assets"].get().strip()
        self.characters.detect_folders(Path(root_text) if root_text else None, existing.find_character_folders)
        self._refresh_tree()
        warnings = folder_warnings(self.characters) if root_text else [NO_ASSETS_ROOT_WARNING]
        for warning in warnings:
            self._write_log(warning)
        self._save()

    def _refresh_tree(self) -> None:
        self._tree.delete(*self._tree.get_children())
        for row in self.characters.rows:
            voice = self.voices.get(row.name)
            folder = str(row.folder) if row.folder else ("(à choisir)" if len(row.candidates) > 1 else "(aucun)")
            mark = CHECKED_MARK if row.checked else UNCHECKED_MARK
            status = row_status(row, self.voices)
            values = (mark, row.name, row.file_count, status, folder, voice.voice_id if voice else "")
            self._tree.insert("", "end", iid=row.name, values=values)

    def _on_tree_click(self, event: tk.Event) -> None:
        if self._tree.identify_column(event.x) != "#1" or not (name := self._tree.identify_row(event.y)):
            return
        row = next(r for r in self.characters.rows if r.name == name)
        self.characters.set_checked(name, not row.checked)
        self._refresh_tree()

    def _on_tree_double_click(self, event: tk.Event) -> None:
        name = self._tree.identify_row(event.y)
        if not name or self._tree.identify_column(event.x) == "#1":
            return
        self._tree.selection_set(name)
        self._edit_voice()

    def _selected(self) -> tuple[str, ...]:
        return tuple(self._tree.selection())

    def _rename(self) -> None:
        names = self._selected()
        if not names:
            return
        target = _ask_text(self.root, "Renommer / fusionner", "Nouveau nom (plusieurs lignes sélectionnées = fusion) :", names[0])
        if not target:
            return
        try:
            self.characters.merge(names, target)
        except ValueError as error:
            self._show_error(error)
            return
        root_text = self._vars["assets"].get().strip()
        self.characters.detect_folders(Path(root_text) if root_text else None, existing.find_character_folders)
        self._refresh_tree()

    def _choose_folder(self) -> None:
        for name in self._selected():
            row = next(r for r in self.characters.rows if r.name == name)
            if len(row.candidates) > 1:
                chosen = _ask_choice(self.root, f"Dossier de {name}", [str(p) for p in row.candidates])
                self.characters.set_folder(name, Path(chosen) if chosen else None)
        self._refresh_tree()

    def _edit_voice(self) -> None:
        for name in self._selected()[:1]:
            VoiceDialog(self, name)

    # --- run ---

    def _plan(self) -> None:
        if self._busy:
            return
        try:
            form = self._form()
            problems = validate_form(form, self.characters, self.voices)
            if problems:
                messagebox.showerror(WINDOW_TITLE, "\n".join(problems))
                return
            plan = pipeline.plan_run(self.characters.entries, build_plan_request(form, self.characters))
        except (ValueError, VoCreatorError) as error:
            self._show_error(error)
            return
        self._save()
        if plan.total_files == 0:
            messagebox.showinfo(WINDOW_TITLE, "Rien à générer : tous les fichiers existent déjà.")
        elif _ask_confirm_plan(self.root, plan):
            self._execute(plan, form)

    def _execute(self, plan: pipeline.Plan, form: FormValues) -> None:
        try:
            request = build_execution_request(form, self.voices, [c.character for c in plan.characters])
            synthesizer = self.clients()[0]
        except VoCreatorError as error:
            self._show_error(error)
            return
        self._cancel_event.clear()
        self._set_running(True)
        self._progress.configure(maximum=max(plan.total_files, 1), value=0)

        def work(emit: Callable[[Any], None]) -> pipeline.RunReport:
            return pipeline.execute_run(plan, request, synthesizer, self._clock, emit,
                                        should_stop=self._cancel_event.is_set)

        self.run_job(work, self._finish, self._show_error, self._on_progress)

    def _on_progress(self, event: pipeline.ProgressEvent) -> None:
        self._progress.configure(value=event.done)
        self._write_log(format_progress(event))

    def _finish(self, report: pipeline.RunReport) -> None:
        self._set_running(False)
        self._write_log(format_report(report))
        _show_report(self.root, report)

    def _close(self) -> None:
        self._save()
        self.root.destroy()


def _ask_confirm_plan(parent: tk.Misc, plan: pipeline.Plan) -> bool:
    """Modal preview of every text sent to ElevenLabs; True when the user clicks "Générer"."""
    dialog = tk.Toplevel(parent)
    dialog.title(f"{WINDOW_TITLE} : aperçu avant génération")
    ttk.Label(dialog, text=format_plan_summary(plan.total_files, plan.total_characters)).pack(padx=8, pady=6)
    _preview_tree(dialog, plan).pack(fill="both", expand=True, padx=8)
    ttk.Label(dialog, text="Surligné : onomatopée choisie automatiquement (ligne sans texte), à vérifier.").pack(pady=2)
    confirmed: list[bool] = []
    buttons = ttk.Frame(dialog)
    buttons.pack(pady=6)
    ttk.Button(buttons, text="Générer", command=lambda: (confirmed.append(True), dialog.destroy())).pack(side="left", padx=4)
    ttk.Button(buttons, text="Annuler", command=dialog.destroy).pack(side="left", padx=4)
    dialog.transient(parent)
    dialog.grab_set()
    parent.wait_window(dialog)
    return bool(confirmed)


def _preview_tree(parent: tk.Misc, plan: pipeline.Plan) -> ttk.Treeview:
    tree = ttk.Treeview(parent, columns=("file", "text"), show="headings", height=15)
    for column, title, width in (("file", "Fichier", 340), ("text", "Texte envoyé", 440)):
        tree.heading(column, text=title)
        tree.column(column, width=width)
    tree.tag_configure(REVIEW_TAG, background=REVIEW_BACKGROUND)
    for row in preview_rows(plan):
        tree.insert("", "end", values=(row.file_name, row.text), tags=(REVIEW_TAG,) if row.needs_review else ())
    return tree


def _show_report(parent: tk.Misc, report: pipeline.RunReport) -> None:
    """End-of-run report with buttons opening each REAPER project and its folder."""
    dialog = tk.Toplevel(parent)
    dialog.title(f"{WINDOW_TITLE} : rapport")
    text = tk.Text(dialog, width=90, height=12)
    text.insert("1.0", format_report(report))
    text.configure(state="disabled")
    text.pack(fill="both", expand=True, padx=8, pady=6)
    for project in report.projects:
        row = ttk.Frame(dialog)
        row.pack(fill="x", padx=8, pady=2)
        ttk.Label(row, text=project.name).pack(side="left")
        ttk.Button(row, text="Ouvrir le dossier", command=lambda p=project: os.startfile(p.parent)).pack(side="right")
        ttk.Button(row, text="Ouvrir dans REAPER", command=lambda p=project: os.startfile(p)).pack(side="right", padx=4)
    ttk.Button(dialog, text="Fermer", command=dialog.destroy).pack(pady=6)


def _ask_text(parent: tk.Misc, title: str, prompt: str, initial: str) -> str:
    return (simpledialog.askstring(title, prompt, initialvalue=initial, parent=parent) or "").strip()


def _ask_choice(parent: tk.Misc, title: str, options: list[str]) -> str:
    """Modal list of options; returns the chosen one or ''."""
    dialog = tk.Toplevel(parent)
    dialog.title(title)
    listbox = tk.Listbox(dialog, width=80, height=min(len(options), 10))
    listbox.insert("end", *options)
    listbox.pack(padx=6, pady=6)
    chosen: list[str] = []

    def accept() -> None:
        chosen.extend(listbox.get(i) for i in listbox.curselection())
        dialog.destroy()

    ttk.Button(dialog, text="Choisir", command=accept).pack(pady=4)
    dialog.transient(parent)
    dialog.grab_set()
    parent.wait_window(dialog)
    return chosen[0] if chosen else ""


def main() -> None:
    """Open the main window and run the tkinter event loop until it is closed.

    Config comes from `config.default_config_path()`, the API key from the
    `ELEVENLABS_API_KEY` environment variable or the entry field (never saved).
    Set `VO_CREATOR_FAKE_CLIENT=1` to use the fake ElevenLabs client.
    """
    root = tk.Tk()
    App(root, default_config_path())
    root.mainloop()
