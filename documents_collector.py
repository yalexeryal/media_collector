import yaml
from collector import collect_files
import paths  # Импортируем наш файл с путями

if __name__ == "__main__":
    with open("config.yaml", "r", encoding="utf-8") as f:
        config_data = yaml.safe_load(f)

    final_config = {
        'source_dir': paths.DOCUMENTS_SOURCE_DIR,
        'destination_dir': paths.DOCUMENTS_DESTINATION_DIR,
        'extensions': config_data['extensions']['documents'],
        'excluded_folders': config_data['excluded_folders']['documents']
    }

    collect_files(final_config)