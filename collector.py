import os
import shutil
import hashlib
from pathlib import Path


def get_file_hash(filepath: str) -> str | None:
    """Вычисляет SHA-256 хеш файла."""
    sha256_hash = hashlib.sha256()
    try:
        with open(filepath, "rb") as f:
            for byte_block in iter(lambda: f.read(4096 * 1024), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()
    except (OSError, PermissionError) as e:
        print(f"[ОШИБКА] Не удалось прочитать файл {filepath}: {e}")
        return None


def file_exists_with_same_hash(dest_dir: str, file_hash: str) -> bool:
    """Проверяет наличие файла по индексу хешей."""
    index_path = os.path.join(dest_dir, ".hash_index.txt")
    if not os.path.exists(index_path):
        return False

    try:
        with open(index_path, 'r', encoding='utf-8') as f:
            existing_hashes = {line.strip() for line in f}
        return file_hash in existing_hashes
    except OSError:
        return False


def add_hash_to_index(dest_dir: str, file_hash: str):
    """Добавляет хеш нового файла в индекс."""
    index_path = os.path.join(dest_dir, ".hash_index.txt")
    try:
        with open(index_path, 'a', encoding='utf-8') as f:
            f.write(file_hash + '\n')
    except OSError as e:
        print(f"[ПРЕДУПРЕЖДЕНИЕ] Не удалось обновить индекс хешей: {e}")


def collect_files(config: dict):
    """
    Основная функция сбора.
    Принимает словарь конфигурации вида {'source_dir': ..., 'destination_dir': ..., ...}
    """
    source_path = Path(config['source_dir']).resolve()
    dest_path = Path(config['destination_dir'])

    if not source_path.is_dir():
        print(f"[ОШИБКА] Исходная папка не найдена: {config['source_dir']}")
        return

    dest_path.mkdir(parents=True, exist_ok=True)

    # Подготовка множеств для быстрого поиска
    exts = set(map(str.lower, config.get('extensions', [])))
    excluded = set(map(str.lower, config.get('excluded_folders', [])))

    copied_count, skipped_count, error_count = 0, 0, 0
    total_files_estimate = sum(len(files) for _, _, files in os.walk(source_path))
    processed = 0

    print(f"Начинаю сканирование: {source_path}")

    for root, dirs, files in os.walk(source_path):
        dirs[:] = [d for d in dirs if d.lower() not in excluded]

        for filename in files:
            processed += 1

            if processed % 50 == 0 or processed == total_files_estimate:
                print(f"\rПрогресс: обработано {processed}/{total_files_estimate} файлов...", end="", flush=True)

            filepath = os.path.join(root, filename)
            ext = Path(filename).suffix.lower()

            if ext not in exts:
                continue

            file_hash = get_file_hash(filepath)
            if not file_hash:
                error_count += 1
                continue

            if file_exists_with_same_hash(dest_dir=config['destination_dir'], file_hash=file_hash):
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
                add_hash_to_index(config['destination_dir'], file_hash)
                copied_count += 1
            except (shutil.SameFileError, PermissionError, OSError) as e:
                print(f"\n[ОШИБКА КОПИРОВАНИЯ] {filepath} -> {destination_filepath}: {e}")
                error_count += 1

    print("\n--- Завершено ---")
    print(f"Уникальных файлов скопировано: {copied_count}")
    print(f"Пропущено дублей: {skipped_count}")
    print(f"Файлов с ошибками доступа/чтения: {error_count}")
    print(f"Все файлы находятся в: {dest_path.resolve()}")
    