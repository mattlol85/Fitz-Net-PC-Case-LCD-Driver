"""One-shot installer for a built-in scene (Claude Usage unless named).

`SceneLibrary.ensure_defaults()` seeds `DEFAULT_SCENES` only into a completely
empty scenes directory, so an existing install never picks up a new or
redesigned default scene on its own. Run this to drop just one built-in
scene alongside whatever scenes are already there.

**This overwrites that scene's JSON file if one is already present.** Every other
scene is left alone.

    python tools/seed_claude_scene.py
    python tools/seed_claude_scene.py agent-usage
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from fitzlcd.config import scenes_dir
from fitzlcd.scenes_builtin import DEFAULT_SCENES


def main() -> int:
    key = sys.argv[1] if len(sys.argv) > 1 else "claude-usage"
    if key not in DEFAULT_SCENES:
        print(f"Unknown scene {key!r}. Choose from: {', '.join(DEFAULT_SCENES)}")
        return 1
    scene_path = scenes_dir() / f"{key}.json"
    scene_path.parent.mkdir(parents=True, exist_ok=True)
    existed = scene_path.exists()
    scene_path.write_text(json.dumps(DEFAULT_SCENES[key], indent=2), encoding="utf-8")
    print(f"{key} scene {'overwritten at' if existed else 'written to'} {scene_path}")
    print("Existing scenes were not touched.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
