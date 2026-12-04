# 淮北人工智能实训平台完整部署

平台代码、117 份课程 Notebook、修改版相机 SDK、麦克风 SDK、语音运行库、模型、Python/Paddle GPU 环境和系统命令显示包装的一体化发布。

源码在本仓库；完整运行快照和 SDK 脚本在固定版本 Release 中。部署时校验 SHA-256，使用随包环境，不在线升级 Python 依赖。Notebook 的 Git 源码副本清空了历史输出，运行快照保持原始课程内容。

## 直接部署

### Windows 控制端

```powershell
git clone https://github.com/Sy1mple/huaibei-ai-training-platform.git
cd huaibei-ai-training-platform
python -m pip install -r distributor/requirements.txt
python fetch_release.py
python distributor/distributor_gui.py
```

填写目标 IP、SSH 账号和密码，先检查兼容性，再点击“分发并安装平台”。多台设备按顺序部署。IP、账号和密码仅在当前进程内存中保留，不生成设备配置或凭据文件。

### 在目标 Jetson 上直接部署

```bash
git clone https://github.com/Sy1mple/huaibei-ai-training-platform.git
cd huaibei-ai-training-platform
bash deploy.sh
```

安装后访问目标设备的 `http://<设备IP>:8777/courses`。

## “和当前机器一样”的范围

| 项目 | 固定方式 |
| --- | --- |
| 平台、课程、前端、模型 | 固定运行快照及 SHA-256 |
| Python / Paddle GPU 包 | 直接恢复两套随包环境，完整版本见环境锁定文件 |
| 相机 SDK | 自动执行修改版 SDK 安装脚本，接入平台实际使用的库 |
| 麦克风/语音 | 包含麦克风 SDK 原始资料、ARM64 参考库、串口/USB 音频适配、Whisper CUDA 及模型 |
| 系统显示命令 | 自动安装命令包装、USB 属性规则、开机服务、热插拔恢复 |
| 硬件与底层 NVIDIA 环境 | 部署前严格检查；不匹配则拒绝安装，不假报一致 |

基准机为 **NVIDIA Jetson Orin Nano Engineering Reference Developer Kit Super**、Ubuntu 22.04、Python 3.10、L4T 36.5.2、TensorRT 10.3.0 / CUDA 12.6。系统包的精确版本与 Python 包版本在 [environment-lock.json](distributor/release/environment-lock.json)。目标设备需有 `nvidia` 普通账号及至少 12 GiB 可用空间，SSH 可使用其他有 sudo 权限的账号。

本发布包含软件运行环境，不是整盘系统镜像，不会替换 JetPack、CUDA 驱动、内核、设备固件、设备序列号、网络设置和 SSH 凭据。要达到相同采集和推理行为，还需同型号相机/麦克风及匹配的底层镜像。现场画面、光照和距离变化不会产生相同数据。

## 安装顺序与失败处理

1. 校验发布包、SDK 脚本和系统包装脚本，核对硬件及 NVIDIA 包的精确版本。
2. 展开平台，执行 SDK 修改脚本，保留平台 Python 辅助脚本和日志适配。
3. 备份并切换平台，检查相机 SDK 加载、TensorRT 推理和 Paddle GPU 运算。
4. 执行系统显示命令包装，安装开机及设备接入恢复规则。
5. 启动平台并检查后端和网页入口。

平台切换失败时尝试恢复原平台。已安装的系统显示包装独立保留，不随平台回滚卸载。源码、安装包和管理备份在目标板保持 root 专用；应用必须读取的运行文件保留必要权限。

## 目录

- `platform/`：平台、课程、辅助脚本的源码镜像。
- `distributor/`：Windows 图形分发器、Linux 安装器及测试。
- `config/`：Nginx 服务配置。
- `fetch_release.py`：下载并校验固定版本的完整运行资产。
- `install_here.py`：在匹配环境的板端执行完整安装。
- `THIRD_PARTY_NOTICES.md`：第三方 SDK/模型许可说明。

系统包装会更改本机的显示字符串，不改写 USB 固件、USB ID 和真实序列号。麦克风参考 SDK 包中也存在 x86 示例；平台板端运行使用 ARM64 音频适配及 CUDA 语音路径，不把 x86 库当作 ARM64 可运行库。

公开包从语音参考 ZIP 中移除了少量嵌有私钥素材的非 ARM64 示例库，以及含凭据字面量的闲置云端对话示例；ARM64 实际运行库、平台、模型和 Python 环境保留。移除清单及原始/公开参考包的校验值见 `REFERENCE_ADJUSTMENTS.json`。因此公开包与本地原包的总 SHA-256 不同，这些差异不改变开发板的运行路径。
