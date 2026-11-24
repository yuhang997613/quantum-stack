# -*- coding: utf-8 -*-
"""pytest 最小 conftest: 仅把仓库根加入 sys.path, 不 import 任何业务模块。

quantum_comm 以顶层包形式位于仓库根, 测试直接 `import quantum_comm`;
此处保证无论从哪个 cwd 启动 pytest 都能解析到包根。
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))  # 仓库根(WeaveSummer)
for _p in (_ROOT,):
    if _p not in sys.path:
        sys.path.insert(0, _p)
