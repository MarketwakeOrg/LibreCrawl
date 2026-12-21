"""Marketwake: claude-seo scripts, copied unchanged (see README.md).

The scripts import each other as top-level modules (``from url_safety import
...``) after adding their own folder to sys.path, so they are loaded the same
way here. ``load()`` returns the three modules as that import made them.
"""
import importlib
import os
import sys

_DIR = os.path.dirname(os.path.abspath(__file__))
COMMIT = 'f599db7'


def load():
    if _DIR not in sys.path:
        sys.path.append(_DIR)
    agentic = importlib.import_module('agentic_check')
    transport = importlib.import_module('transport_check')
    return agentic, transport, sys.modules['url_safety']


def load_page_checks():
    if _DIR not in sys.path:
        sys.path.append(_DIR)
    return importlib.import_module('page_checks')
