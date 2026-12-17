#!/usr/bin/env python3
"""Old name of the mascot app: starts mascot_pet.py with the Live2D character
(unless --character is given). Use mascot_pet.py directly."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
if "--character" not in sys.argv:
    sys.argv[1:1] = ["--character", "live2d"]
import mascot_pet  # noqa: E402

mascot_pet.main()
