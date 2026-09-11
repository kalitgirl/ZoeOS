"""Thin ZoeOS adapter; all Voice Studio implementation stays in its own module."""
from pathlib import Path
from modules.ZoeVoiceGen.studio.service import Studio
from modules.ZoeVoiceGen.studio.http import make_handler


def create_voice_studio_handler(base_handler, voice_runner, runtime):
    project_root = Path(__file__).resolve().parents[2]
    studio = Studio(project_root / "modules/ZoeVoiceGen", voice_runner.runtime_root, voice_runner)
    return make_handler(base_handler, studio, runtime, project_root), studio
