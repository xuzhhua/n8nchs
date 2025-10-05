# n8nchs Release Monitor

## 项目介绍

n8nchs Release Monitor 是一个用于监控 GitHub 仓库发布的自动化工具。它专为监控 [n8n-i18n-chinese](https://github.com/other-blowsnow/n8n-i18n-chinese/releases) 仓库设计，当有新版本发布时，自动下载 `editor-ui.tar.gz` 文件，解压缩并将内容部署到指定位置，然后执行自定义后续命令。

## 工作流程

```mermaid
flowchart TD
    A[启动监控器] --> B{检查配置文件}
    B -->|配置有效| C[检查新的Release]
    B -->|无配置| B1[创建默认配置]
    B1 --> C
    
    C --> D{有新版本?}
    D -->|是| E[下载 editor-ui.tar.gz]
    D -->|否| M[等待下次检查]
    
    E --> F[解压文件]
    F --> G[复制dist目录到目标位置]
    
    G --> H{有自定义命令?}
    H -->|是| I{包含Docker命令?}
    H -->|否| L[保存Release信息]
    
    I -->|是| J[创建批处理脚本执行]
    I -->|否| K[直接执行命令]
    
    J --> L
    K --> L
    
    L --> M
    M --> C
```

## 主要功能

- **自动监控 GitHub 仓库发布**：定期检查 GitHub 仓库是否有新的 release
- **下载指定文件**：自动下载 release 中的 `editor-ui.tar.gz` 文件
- **解压文件**：将下载的文件解压到配置的目录中
- **文件部署**：将解压后的 `dist` 目录复制到指定目录
- **自定义命令执行**：执行用户配置的一系列命令（如重启 Docker 容器等）
- **代理支持**：支持通过代理服务器访问 GitHub
- **错误处理与重试**：出现错误时自动重试，确保服务的可靠性

## 系统要求

- Python 3.6 或更高版本
- 需要安装的依赖库：
  - requests
  - beautifulsoup4

## 安装

1. 克隆或下载本仓库到本地
2. 安装所需依赖：
   ```
   pip install requests beautifulsoup4
   ```

## 配置说明

所有配置都在 `config.json` 文件中，您可以根据需要进行修改：

```json
{
    "proxy": {
        "enabled": false,
        "http": "http://127.0.0.1:10808",
        "https": "http://127.0.0.1:10808"
    },
    "check_interval": 86400,
    "retry_interval": 600,
    "extract_dir": "extracted",
    "overwrite_files": true,
    "dist_target_dir": "D:\\Programfiles\\n8n\\dist",
    "post_commands": [
        "cd /d D:\\ProgramFiles\\n8n",
        "docker-compose pull",
        "docker-compose up -d --remove-orphans"
    ]
}
```

| 配置项 | 说明 |
|--------|------|
| proxy.enabled | 是否启用代理（true/false） |
| proxy.http | HTTP 代理地址 |
| proxy.https | HTTPS 代理地址 |
| check_interval | 检查新版本的间隔（秒），默认为 86400 秒（1 天） |
| retry_interval | 出错后重试的间隔（秒），默认为 600 秒（10 分钟） |
| extract_dir | 解压文件的目录，相对或绝对路径 |
| overwrite_files | 是否覆盖已存在的文件（true/false） |
| dist_target_dir | dist 目录的目标路径，必须为绝对路径 |
| post_commands | 完成复制后要执行的命令列表 |

## 运行方式

```
python n8nchs_release_monitor.py
```

程序会在后台持续运行，定期检查新的 release 并处理。所有活动都会记录到 `n8nchs_monitor.log` 文件中。

## Docker 命令支持

当配置的 `post_commands` 中包含 Docker 相关命令时，程序会特别处理：

1. 将所有命令组合到一个批处理文件中
2. 处理编码问题，确保中文显示正常
3. 添加错误处理逻辑，确保命令执行的可靠性

## 日志

程序运行时会生成详细的日志文件 `n8nchs_monitor.log`，包括：

- 程序启动和配置加载信息
- 检查 release、下载和解压操作的状态
- 文件复制和命令执行的结果
- 错误信息和重试尝试

日志文件使用 UTF-8 编码（带 BOM 头），确保中文字符正确显示。

## 使用场景

此工具特别适用于需要定期更新 n8n 中文界面的用户。当 n8n-i18n-chinese 发布新版本时，工具会：

1. 自动下载新版本的 editor-ui.tar.gz
2. 解压并替换 n8n 安装目录中的 dist 文件夹
3. 重新启动 Docker 容器以应用新界面

## 注意事项

- 确保配置文件中的路径格式正确，Windows 路径需要使用双反斜杠 `\\`
- Docker 相关命令可能需要管理员权限
- 建议设置合理的检查间隔，避免频繁请求 GitHub API
- 如果使用代理，请确保代理服务器正常工作

## 故障排除

### 日志显示乱码

如果日志文件中出现中文乱码：
1. 确保使用支持 UTF-8 的编辑器打开日志文件
2. 删除旧的日志文件 `n8nchs_monitor.log` 并重新运行程序（程序会创建带 BOM 头的新日志文件）
3. 如果问题依然存在，检查系统的默认编码设置

### 无法连接 GitHub

如果程序无法连接 GitHub：
1. 检查网络连接是否正常
2. 如果需要代理，在 `config.json` 中启用代理并设置正确的代理地址
3. 确认 GitHub 服务是否可用

### Docker 命令执行失败

如果 Docker 命令执行失败：
1. 确保以管理员权限运行程序
2. 检查 Docker 服务是否启动
3. 验证 Docker 命令在命令行中是否可以正常执行
4. 检查日志文件中的详细错误信息

### 文件路径问题

如果文件操作失败：
1. 确保配置文件中的路径使用正确的格式（Windows 系统使用 `\\`）
2. 验证目标目录是否存在且有写入权限
3. 尝试使用绝对路径而非相对路径

### 程序崩溃或意外退出

如果程序崩溃：
1. 检查日志文件中的最后错误信息
2. 确保所有依赖库已正确安装
3. 验证 Python 版本是否为 3.6 或更高版本
4. 考虑将程序作为系统服务运行，以便自动重启