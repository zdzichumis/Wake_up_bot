import os
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()

def _get_str_env(name):
    val = os.getenv(name)
    if val and val.strip() != "":
        return val
    else:
        raise RuntimeError(f"{name} not set in .env file.")

def _get_int_env(name):
    val = os.getenv(name)
    if val and val.strip() != "":
        return int(val)
    else:
        raise RuntimeError(f"{name} not set in .env file.")

def _get_float_env(name):
    val = os.getenv(name)
    if val and val.strip() != "":
        return float(val)
    else:
        raise RuntimeError(f"{name} not set in .env file.")

def _get_path_env(name, expect=None, create=False, executable=False):
    val = os.getenv(name)

    if not val or val.strip() == "":
        raise RuntimeError(f"{name} not set in .env file.")

    val = val.strip().strip('"')
    path = Path(val).resolve()

    if create and expect == "dir":
        path.mkdir(parents=True, exist_ok=True)

    if not path.exists():
        raise RuntimeError(f"{name} is not an existing path.")

    if expect == "file" and not path.is_file():
        raise RuntimeError(f"{name} must be a file: {path}")

    if expect == "dir" and not path.is_dir():
        raise RuntimeError(f"{name} must be a directory: {path}")

    if executable and not os.access(path, os.X_OK):
        raise RuntimeError(f"{name} is not executable: {path}")

    return path


def _get_set_of_int_env(name):
    val = os.getenv(name)
    if val and val.strip() != "":
        return {int(element.strip()) for element in val.split(",") if element.strip()}
    else:
        raise RuntimeError(f"{name} not set in .env file.")