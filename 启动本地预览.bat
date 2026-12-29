@echo off
chcp 65001 >nul
set "PATH=D:\Tools\Git\cmd;D:\Tools\gh\bin;%PATH%"
cd /d "%~dp0"
echo 正在从 GitHub 拉取最新新闻数据...
git pull --rebase
start "" http://localhost:8000
echo 正在启动本地新闻情报站预览服务器 (http://localhost:8000) ...
echo 关闭此窗口即可停止预览服务。
python -m http.server 8000 --directory docs
