import os
import shutil
import hashlib
import yaml
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
import ctypes
ctypes.windll.shcore.SetProcessDpiAwareness(1)

# --- Пути вынесены отдельно для удобства ---
import paths


class MediaCollectorCore:
    """Ядро коллектора, логика без привязки к GUI"""

    def __init__(self, config: dict, progress_callback=None):
        self.config = config
        self.progress_callback = progress_callback

    def get_file_hash(self, filepath: str) -> str | None:
        sha256_hash = hashlib.sha256()
        try:
            with open(filepath, "rb") as f:
                for byte_block in iter(lambda: f.read(4096 * 1024), b""):
                    sha256_hash.update(byte_block)
            return sha256_hash.hexdigest()
        except (OSError, PermissionError) as e:
            print(f"[ОШИБКА] {filepath}: {e}")
            return None

    def file_exists_with_same_hash(self, dest_dir: str, file_hash: str) -> bool:
        index_path = os.path.join(dest_dir, ".hash_index.txt")
        if not os.path.exists(index_path):
            return False
        try:
            with open(index_path, 'r', encoding='utf-8') as f:
                existing_hashes = {line.strip() for line in f}
            return file_hash in existing_hashes
        except OSError:
            return False

    def add_hash_to_index(self, dest_dir: str, file_hash: str):
        index_path = os.path.join(dest_dir, ".hash_index.txt")
        try:
            with open(index_path, 'a', encoding='utf-8') as f:
                f.write(file_hash + '\n')
        except OSError as e:
            print(f"[ПРЕДУПРЕЖДЕНИЕ] Индекс хешей: {e}")

    def collect_files(self):
        source_path = Path(self.config['source_dir']).resolve()
        dest_path = Path(self.config['destination_dir'])

        if not source_path.is_dir():
            raise FileNotFoundError(f"Исходная папка не найдена: {self.config['source_dir']}")

        dest_path.mkdir(parents=True, exist_ok=True)

        exts = set(map(str.lower, self.config.get('extensions', [])))
        excluded = set(map(str.lower, self.config.get('excluded_folders', [])))

        copied_count, skipped_count, error_count = 0, 0, 0
        total_files_estimate = sum(len(files) for _, _, files in os.walk(source_path))
        processed = 0

        for root, dirs, files in os.walk(source_path):
            dirs[:] = [d for d in dirs if d.lower() not in excluded]

            for filename in files:
                processed += 1

                # Обновление прогресс-бара через callback
                if callable(self.progress_callback):
                    self.progress_callback(processed, total_files_estimate)

                filepath = os.path.join(root, filename)
                ext = Path(filename).suffix.lower()

                if ext not in exts:
                    continue

                file_hash = self.get_file_hash(filepath)
                if not file_hash:
                    error_count += 1
                    continue

                if self.file_exists_with_same_hash(dest_dir=self.config['destination_dir'], file_hash=file_hash):
                    skipped_count += 1
                    continue

                destination_filepath = dest_path / filename
                counter = 1
                while destination_filepath.exists():
                    stem = Path(filename).stem
                    suffix = Path(filename).suffix
                    new_name = f"{stem}_{counter}{suffix}"
                    destination_filepath = dest_path / new_name
                    counter += 1

                try:
                    shutil.copy2(filepath, destination_filepath)
                    self.add_hash_to_index(self.config['destination_dir'], file_hash)
                    copied_count += 1
                except (shutil.SameFileError, PermissionError, OSError) as e:
                    print(f"\n[ОШИБКА КОПИРОВАНИЯ] {filepath} -> {destination_filepath}: {e}")
                    error_count += 1

        return {
            'copied': copied_count,
            'skipped': skipped_count,
            'errors': error_count,
            'destination': str(dest_path.resolve())
        }


class ExtensionManagerWindow(tk.Toplevel):
    """Окно для редактирования списка расширений"""

    def __init__(self, parent, initial_extensions):
        super().__init__(parent)
        self.title("Управление расширениями")
        self.geometry("400x500")
        self.parent = parent

        self.extensions = sorted(list(initial_extensions))  # Копируем список

        label = ttk.Label(self, text="Введите расширение (например: .zip или .mp3):")
        label.pack(pady=10, padx=10)

        entry_frame = ttk.Frame(self)
        entry_frame.pack(pady=5, fill='x', padx=10)

        self.new_ext_entry = ttk.Entry(entry_frame)
        self.new_ext_entry.pack(side='left', fill='x', expand=True)
        self.new_ext_entry.bind("<Return>", self.add_extension)

        add_btn = ttk.Button(entry_frame, text="Добавить", command=self.add_extension)
        add_btn.pack(side='right', padx=(5, 0))

        self.listbox = tk.Listbox(self)
        self.listbox.pack(fill='both', expand=True, padx=10, pady=10)
        self.refresh_listbox()

        btn_frame = ttk.Frame(self)
        btn_frame.pack(pady=10)

        del_btn = ttk.Button(btn_frame, text="Удалить выбранное", command=self.remove_selected)
        del_btn.grid(row=0, column=0, padx=5)

        save_btn = ttk.Button(btn_frame, text="Сохранить и закрыть", command=self.save_and_close)
        save_btn.grid(row=0, column=1, padx=5)

    def refresh_listbox(self):
        self.listbox.delete(0, tk.END)
        for ext in self.extensions:
            self.listbox.insert(tk.END, ext)

    def add_extension(self, event=None):
        ext = self.new_ext_entry.get().strip().lower()
        if ext and ext.startswith('.') and len(ext) > 1:
            if ext not in self.extensions:
                self.extensions.append(ext)
                self.extensions.sort()
                self.refresh_listbox()
            else:
                messagebox.showinfo("Информация", f"'{ext}' уже есть в списке.")
        else:
            messagebox.showwarning("Ошибка", "Введите валидное расширение, начинающееся с точки (например: .pdf)")
        self.new_ext_entry.delete(0, tk.END)

    def remove_selected(self):
        selected = self.listbox.curselection()
        if selected:
            idx = selected[0]
            removed = self.extensions.pop(idx)
            self.refresh_listbox()
        else:
            messagebox.showwarning("Внимание", "Выберите расширение из списка для удаления.")

    def save_and_close(self):
        # Сохраняем обратно в конфиг
        self.parent.current_config['extensions'] = self.extensions
        self.destroy()


class MainApplication(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Универсальный сборщик файлов")
        self.geometry("700x350")

        # Загрузка базовой конфигурации (без путей)
        with open("config.yaml", "r", encoding="utf-8") as f:
            base_config = yaml.safe_load(f)

        self.mode = tk.StringVar(value="media")  # media или documents

        # Текущая рабочая конфигурация (будет меняться при смене режима)
        self.current_config = {}
        self.update_current_config()

        self.create_widgets(base_config)

    def update_current_config(self):
        mode_key = "media" if self.mode.get() == "media" else "documents"
        cfg = {
            'source_dir': getattr(paths, f"{mode_key.upper()}_SOURCE_DIR"),
            'destination_dir': getattr(paths, f"{mode_key.upper()}_DESTINATION_DIR"),
            'extensions': list(yaml.safe_load(open("config.yaml", "r", encoding="utf-8"))['extensions'][mode_key]),
            'excluded_folders': list(
                yaml.safe_load(open("config.yaml", "r", encoding="utf-8"))['excluded_folders'][mode_key])
        }
        self.current_config = cfg

    def create_widgets(self, base_config):
        # Выбор режима
        frame_mode = ttk.LabelFrame(self, text="Тип данных")
        frame_mode.pack(fill='x', padx=10, pady=10)

        ttk.Radiobutton(frame_mode, text="Фото и Видео", variable=self.mode, value="media",
                        command=self.on_mode_change).pack(side='left', padx=20, pady=10)
        ttk.Radiobutton(frame_mode, text="Документы", variable=self.mode, value="documents",
                        command=self.on_mode_change).pack(side='left', padx=20, pady=10)

        # Пути
        frame_paths = ttk.LabelFrame(self, text="Пути")
        frame_paths.pack(fill='x', padx=10, pady=5)

        ttk.Label(frame_paths, text="Откуда искать:").grid(row=0, column=0, sticky='w', padx=5, pady=2)
        self.source_var = tk.StringVar(value=self.current_config['source_dir'])
        entry_source = ttk.Entry(frame_paths, textvariable=self.source_var, width=60)
        entry_source.grid(row=0, column=1, padx=5, pady=2)
        ttk.Button(frame_paths, text="Обзор...", command=lambda: self.browse_folder(self.source_var)).grid(row=0,
                                                                                                           column=2,
                                                                                                           padx=5)

        ttk.Label(frame_paths, text="Куда копировать:").grid(row=1, column=0, sticky='w', padx=5, pady=2)
        self.dest_var = tk.StringVar(value=self.current_config['destination_dir'])
        entry_dest = ttk.Entry(frame_paths, textvariable=self.dest_var, width=60)
        entry_dest.grid(row=1, column=1, padx=5, pady=2)
        ttk.Button(frame_paths, text="Обзор...", command=lambda: self.browse_folder(self.dest_var)).grid(row=1,
                                                                                                         column=2,
                                                                                                         padx=5)

        # Управление расширениями
        frame_ext = ttk.LabelFrame(self, text="Форматы файлов")
        frame_ext.pack(fill='both', expand=True, padx=10, pady=5)

        listbox_frame = ttk.Frame(frame_ext)
        listbox_frame.pack(fill='both', expand=True, side='left', padx=5, pady=5)

        scrollbar = ttk.Scrollbar(listbox_frame)
        scrollbar.pack(side='right', fill='y')

        self.ext_listbox = tk.Listbox(listbox_frame, yscrollcommand=scrollbar.set, height=8)
        self.ext_listbox.pack(fill='both', expand=True)
        scrollbar.config(command=self.ext_listbox.yview)

        self.refresh_ext_listbox()

        btn_frame_ext = ttk.Frame(frame_ext)
        btn_frame_ext.pack(side='right', fill='y', padx=5)

        ttk.Button(btn_frame_ext, text="Добавить/Изменить...", command=self.open_ext_manager).pack(fill='x', pady=2)
        ttk.Button(btn_frame_ext, text="Удалить", command=self.remove_ext).pack(fill='x', pady=2)

        # Прогресс бар и кнопка запуска
        self.progress = ttk.Progressbar(self, orient='horizontal', length=100, mode='determinate')
        self.progress.pack(fill='x', padx=10, pady=10)

        self.run_button = ttk.Button(self, text="НАЧАТЬ СБОР", command=self.start_collection)
        self.run_button.pack(pady=10)

    def on_mode_change(self):
        self.update_current_config()
        self.source_var.set(self.current_config['source_dir'])
        self.dest_var.set(self.current_config['destination_dir'])
        self.refresh_ext_listbox()

    def browse_folder(self, var: tk.StringVar):
        folder_selected = filedialog.askdirectory()
        if folder_selected:
            var.set(folder_selected)

    def refresh_ext_listbox(self):
        self.ext_listbox.delete(0, tk.END)
        for ext in self.current_config['extensions']:
            self.ext_listbox.insert(tk.END, ext)

    def open_ext_manager(self):
        ExtensionManagerWindow(self, self.current_config['extensions'])

    def remove_ext(self):
        selected = self.ext_listbox.curselection()
        if selected:
            idx = selected[0]
            self.current_config['extensions'].pop(idx)
            self.refresh_ext_listbox()
        else:
            messagebox.showwarning("Внимание", "Выберите формат для удаления.")

    def start_collection(self):
        # Обновляем пути перед запуском на случай, если их меняли вручную
        self.current_config['source_dir'] = self.source_var.get()
        self.current_config['destination_dir'] = self.dest_var.get()

        if not self.current_config['source_dir'] or not self.current_config['destination_dir']:
            messagebox.showerror("Ошибка", "Укажите обе папки.")
            return

        self.run_button.config(state='disabled')
        self.progress['value'] = 0

        collector = MediaCollectorCore(self.current_config, self.update_progress)

        def run_task():
            try:
                result = collector.collect_files()
                self.after(0, lambda: self.finish_collection(result))
            except Exception as e:
                self.after(0, lambda: messagebox.showerror("Критическая ошибка", str(e)))
                self.after(0, lambda: self.run_button.config(state='normal'))

        import threading
        thread = threading.Thread(target=run_task, daemon=True)
        thread.start()

    def update_progress(self, current, total):
        percent = int((current / total) * 100)
        self.after(0, lambda: self.progress.config(mode='determinate', maximum=total, value=current))

    def finish_collection(self, result):
        msg = (
            f"Успешно скопировано: {result['copied']}\n"
            f"Пропущено дублей: {result['skipped']}\n"
            f"Ошибок: {result['errors']}\n\n"
            f"Файлы сохранены в:\n{result['destination']}"
        )
        messagebox.showinfo("Готово", msg)
        self.run_button.config(state='normal')


if __name__ == "__main__":
    app = MainApplication()
    app.mainloop()