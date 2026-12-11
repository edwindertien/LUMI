"""Configuration loading: default.yaml + optional overlays, and joystick profiles."""
from __future__ import annotations

import copy
import os

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(ROOT, "config")
PROFILE_DIR = os.path.join(CONFIG_DIR, "profiles")


def deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _read(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_config(extra_paths=()) -> dict:
    cfg = _read(os.path.join(CONFIG_DIR, "default.yaml"))
    local = os.path.join(CONFIG_DIR, "local.yaml")
    paths = ([local] if os.path.exists(local) else []) + list(extra_paths or [])
    for p in paths:
        cfg = deep_merge(cfg, _read(p))
    return cfg


def resolve(path: str) -> str:
    """Paths in the config are relative to the project root."""
    return path if os.path.isabs(path) else os.path.join(ROOT, path)


def profile_path(name: str) -> str:
    if name.endswith((".yaml", ".yml")) or os.sep in name:
        return resolve(name)
    return os.path.join(PROFILE_DIR, name + ".yaml")


def load_profile(name: str) -> dict:
    p = profile_path(name)
    if not os.path.exists(p):
        raise FileNotFoundError(f"joystick profile not found: {p}")
    return _read(p)


def save_profile(name: str, data: dict, header: str = "") -> str:
    p = profile_path(name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        if header:
            f.write(header.rstrip() + "\n")
        yaml.safe_dump(data, f, sort_keys=False, default_flow_style=None)
    return p


def list_profiles() -> list:
    if not os.path.isdir(PROFILE_DIR):
        return []
    return sorted(f[:-5] for f in os.listdir(PROFILE_DIR) if f.endswith(".yaml"))
