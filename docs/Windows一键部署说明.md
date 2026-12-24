# Windows 一键部署说明

## 快速开始

在目标 Windows 机器（Windows 10 / Server 2019/2022/2025）上，以**管理员身份**打开 PowerShell，执行：

```powershell
powershell -ExecutionPolicy Bypass -File .\deploy-win.ps1
```

带 DeepSeek Key 部署（推荐，一步到位）：

```powershell
powershell -ExecutionPolicy Bypass -File .\deploy-win.ps1 -DeepSeekKey "sk-xxxx你的key"
```

## 脚本会做什么

按顺序自动完成（**全程幂等，已装好的组件自动跳过，可重复运行**）：

| 步骤 | 内容 |
| :--- | :--- |
| 1 | 安装 Python 3.12 |
| 2 | 安装 Git |
| 3 | 安装 Google Chrome（浏览器采集依赖） |
| 4 | 安装 Node.js（前端构建） |
| 5 | 安装 VC++ 运行库（MongoDB 依赖） |
| 6 | 安装 MongoDB 7.0 并注册为 Windows 服务（开机自启） |
| 7 | 克隆代码仓库 |
| 8 | 安装 Python 依赖 |
| 9 | 构建 Vue 前端 |
| 10 | 生成 `.env` 配置（含 DeepSeek Key） |
| 11 | 注册 3 个开机自启计划任务（console/master/worker） |
| 12 | 放行防火墙端口（8788/8787） |
| 13 | 启动所有服务 |

## 可配置参数

| 参数 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `-Repo` | gh-proxy 镜像 | 代码仓库地址 |
| `-InstallDir` | `C:\tender-master` | 安装目录 |
| `-DeepSeekKey` | 空 | DeepSeek API Key |
| `-ConsolePort` | 8788 | 管理台端口 |
| `-ApiPort` | 8787 | API 端口 |

## 部署完成后

- 管理台：`http://<机器IP>:8788/`
- API 文档：`http://<机器IP>:8787/docs`

## 下载源说明

脚本默认使用**国内镜像**加速，网络环境不同可改 `$PyMirror` / `$NpmMirror` 等变量：

- github 代码 → `gh-proxy.com` 镜像
- Python 依赖 → 清华 pypi 镜像
- npm 依赖 → npmmirror
- Git/Node 安装包 → npmmirror

## 后续更新代码

```powershell
cd C:\tender-master
git pull origin main
```

> `.env` 已被 `.gitignore` 排除，`git pull` 不会覆盖你的本地配置。
