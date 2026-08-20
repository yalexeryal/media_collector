import yaml
from collector import collect_files
import paths  # Импортируем наш файл с путями

if __name__ == "__main__":
    with open("config.yaml", "r", encoding="utf-8") as f:
        config_data = yaml.safe_load(f)

    # Собираем финальный словарь параметров динамически
    final_config = {
        'source_dir': paths.MEDIA_SOURCE_DIR,
        'destination_dir': paths.MEDIA_DESTINATION_DIR,
        'extensions': config_data['extensions']['media'],
        'excluded_folders': config_data['excluded_folders']['media']
    }

    collect_files(final_config)