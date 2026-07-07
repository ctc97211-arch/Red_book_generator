#!/bin/zsh
cd "$(dirname "$0")"

if [ -x ".venv/bin/python" ]; then
  ".venv/bin/python" "scripts/start_web.py"
else
  python3 "scripts/start_web.py"
fi

status=$?
if [ $status -ne 0 ]; then
  echo
  echo "启动失败，请检查上面的错误信息。"
  echo "按回车关闭窗口..."
  read
fi

exit $status
