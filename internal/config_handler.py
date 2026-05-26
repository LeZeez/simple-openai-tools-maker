from pathlib import Path
import yaml
import shutil

BASE_DIR = Path(__file__).parent.parent.resolve()
CONFIG_FILE_PATH = BASE_DIR / "config.yaml"
CONFIG_EXAMPLE_FILE_PATH = BASE_DIR / "config.example.yaml"

def config_yaml_init():
    while True:
        try:
            with open(CONFIG_FILE_PATH, "r") as file:
                config_yaml = yaml.safe_load(file)
            return config_yaml
        except FileNotFoundError:
            shutil.copyfile(CONFIG_EXAMPLE_FILE_PATH, CONFIG_FILE_PATH)