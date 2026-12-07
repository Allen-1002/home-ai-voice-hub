#!/bin/bash
# 双击运行：用你的 OpenAI key 给每种音色录一段示例，放在 voice_samples 文件夹。
cd "$(dirname "$0")" || exit 1
if [ ! -d .venv ]; then
  echo "请先双击运行一次「启动管家.command」完成安装。"
  read -r -p "按回车退出"; exit 1
fi
source .venv/bin/activate
python -m butler voices
open voice_samples
read -r -p "完成，按回车关闭窗口"
