# 系统命令包装

本目录保存自解包安装器中的 Python 安装/检查代码，以及 sysfs、shell、udev、systemd 的配置源码，供审查。编译后的命令包装程序和 USB 过滤库保存在 Release 的 `diantuo-command-display.run` 中。

正常部署请使用仓库根目录的一体化部署入口；不要从本目录单独运行抽出的 `install.py`，其运行时需要自解包器准备的完整二进制 payload。
