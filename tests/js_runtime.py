from pathlib import Path

import playwright

NODE = Path(playwright.__file__).parent / "driver/node.exe"
