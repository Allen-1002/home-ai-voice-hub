#!/bin/bash
# 双击运行：首次会自动安装依赖，然后启动管家并打开浏览器。
cd "$(dirname "$0")" || exit 1

if [ ! -f config.env ]; then
  cp .env.example config.env
fi
if grep -q "^OPENAI_API_KEY=sk-\.\.\.$" config.env || grep -q "^HA_TOKEN=$" config.env; then
  echo "请先在 config.env 里填写 OPENAI_API_KEY、HA_URL、HA_TOKEN，保存后关闭编辑窗口。"
  open -e config.env
  read -r -p "填好并保存后，按回车继续…"
fi
[ -f config.yaml ] || cp config.example.yaml config.yaml

PY=""
for c in python3.13 python3.12 python3.11 python3; do
  if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
done
if [ -z "$PY" ]; then
  echo "没找到 Python 3，请先安装：https://www.python.org/downloads/macos/"
  read -r -p "按回车退出"; exit 1
fi
if ! "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
  echo "Python 版本太旧（需要 3.10 以上），请从 https://www.python.org/downloads/macos/ 安装新版。"
  read -r -p "按回车退出"; exit 1
fi

if [ ! -d .venv ]; then
  echo "首次运行，正在安装依赖…"
  "$PY" -m venv .venv || { read -r -p "创建虚拟环境失败，按回车退出"; exit 1; }
fi
source .venv/bin/activate
pip install -q -r requirements.txt || { read -r -p "安装依赖失败，按回车退出"; exit 1; }

echo "===== 连接检查 ====="
python -m butler check
echo "===================="

(sleep 2; open "http://127.0.0.1:8765") &
python -m butler
