"""聚合运行全部任务自测模块：python -m tests.selfcheck.run_all"""

import subprocess
import sys
from pathlib import Path

SELFCHECK_DIR = Path(__file__).resolve().parent


def discover():
    return sorted(SELFCHECK_DIR.glob("t*_selfcheck.py"))


def main():
    scripts = discover()
    if not scripts:
        print("未发现任何自测模块")
        return 1

    failed = []
    for script in scripts:
        print("==== %s ====" % script.name)
        result = subprocess.run([sys.executable, str(script)], cwd=str(script.parents[2]))
        if result.returncode != 0:
            failed.append(script.name)
        print("")

    print("共 %d 个自测模块，失败 %d 个" % (len(scripts), len(failed)))
    if failed:
        print("失败：%s" % "、".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
