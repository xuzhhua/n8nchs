import requests
import os
import time
import json
import tarfile
import logging
import codecs
import sys
import locale
from datetime import datetime
from bs4 import BeautifulSoup

# 获取系统默认编码
system_encoding = locale.getpreferredencoding()

# 定义日志格式
LOG_FORMAT = '%(asctime)s - %(levelname)s - %(message)s'

# 为控制台输出创建一个安全的流处理器
class SafeStreamHandler(logging.StreamHandler):
    def __init__(self, stream=None):
        super().__init__(stream)
        
    def emit(self, record):
        try:
            msg = self.format(record)
            stream = self.stream
            # 使用replace策略处理无法编码的字符
            try:
                if hasattr(stream, 'encoding') and stream.encoding:
                    stream.write(msg + self.terminator)
                else:
                    stream.write(msg.encode('utf-8', errors='replace').decode(stream.encoding or 'utf-8', errors='replace') + self.terminator)
            except UnicodeError:
                try:
                    stream.write(msg.encode('utf-8', errors='replace').decode(stream.encoding or 'utf-8', errors='replace') + self.terminator)
                except:
                    # 实在不行就尝试ASCII
                    stream.write(msg.encode('ascii', errors='replace').decode('ascii', errors='replace') + self.terminator)
            self.flush()
        except Exception:
            self.handleError(record)

# 配置日志
logger = logging.getLogger()
logger.setLevel(logging.INFO)

# 清除已有的handlers
for handler in logger.handlers[:]:
    logger.removeHandler(handler)

# 添加新的handlers
# 文件处理器 - 使用UTF-8-BOM编码，这在Windows中更兼容
log_file = 'n8nchs_monitor.log'
# 如果日志文件已存在，先删除它
if os.path.exists(log_file):
    try:
        os.remove(log_file)
    except:
        pass

# 创建带有BOM头的UTF-8文件
with open(log_file, 'wb') as f:
    # 写入UTF-8 BOM
    f.write(codecs.BOM_UTF8)

# 使用追加模式打开已经包含BOM头的文件
file_handler = logging.FileHandler(log_file, 'a', encoding='utf-8')
file_handler.setFormatter(logging.Formatter(LOG_FORMAT))
logger.addHandler(file_handler)

# 控制台处理器
console_handler = SafeStreamHandler()
console_handler.setFormatter(logging.Formatter(LOG_FORMAT))
logger.addHandler(console_handler)

# 输出系统信息
logging.info(f"系统默认编码: {system_encoding}")
logging.info(f"Python默认编码: {sys.getdefaultencoding()}")
logging.info(f"标准输出编码: {sys.stdout.encoding if hasattr(sys.stdout, 'encoding') else 'Unknown'}")
logging.info(f"日志文件编码: UTF-8 with BOM")

# 配置
REPO_URL = 'https://github.com/other-blowsnow/n8n-i18n-chinese/releases'
API_URL = 'https://api.github.com/repos/other-blowsnow/n8n-i18n-chinese/releases/latest'
DOWNLOAD_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'downloads')
EXTRACT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'extracted')
DIST_TARGET_DIR = None  # 将在配置中设置
CHECK_INTERVAL = 3600  # 检查间隔，单位为秒（1小时）
FILE_TO_DOWNLOAD = 'editor-ui.tar.gz'
LAST_RELEASE_FILE = 'last_release.json'
CONFIG_FILE = 'config.json'

# 默认代理配置
PROXY_CONFIG = {
    'enabled': False,
    'http': None,  # 例如 'http://127.0.0.1:7890'
    'https': None  # 例如 'http://127.0.0.1:7890'
}

# 创建下载和解压目录
os.makedirs(DOWNLOAD_DIR, exist_ok=True)
os.makedirs(EXTRACT_DIR, exist_ok=True)

def load_config():
    """加载配置文件"""
    global PROXY_CONFIG, CHECK_INTERVAL, EXTRACT_DIR, DIST_TARGET_DIR
    
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                config = json.load(f)
            
            # 更新代理配置
            if 'proxy' in config:
                PROXY_CONFIG['enabled'] = config['proxy']['enabled']
                PROXY_CONFIG['http'] = config['proxy']['http']
                PROXY_CONFIG['https'] = config['proxy']['https']
                
                if PROXY_CONFIG['enabled']:
                    logging.info(f"已启用代理配置: HTTP={PROXY_CONFIG['http']}, HTTPS={PROXY_CONFIG['https']}")
                else:
                    logging.info("代理未启用")
            
            # 更新检查间隔
            if 'check_interval' in config:
                CHECK_INTERVAL = config['check_interval']
                logging.info(f"检查间隔设置为: {CHECK_INTERVAL}秒")
            
            # 更新解压目录
            if 'extract_dir' in config:
                extract_dir_path = config['extract_dir']
                # 如果是相对路径，则相对于脚本目录
                if not os.path.isabs(extract_dir_path):
                    extract_dir_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), extract_dir_path)
                EXTRACT_DIR = extract_dir_path
                logging.info(f"解压目录设置为: {EXTRACT_DIR}")
                # 确保目录存在
                os.makedirs(EXTRACT_DIR, exist_ok=True)
            
            # 更新dist目标目录
            global DIST_TARGET_DIR
            if 'dist_target_dir' in config:
                dist_target_dir = config['dist_target_dir']
                # 如果是相对路径，则相对于脚本目录
                if not os.path.isabs(dist_target_dir):
                    dist_target_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), dist_target_dir)
                DIST_TARGET_DIR = dist_target_dir
                logging.info(f"dist目标目录设置为: {DIST_TARGET_DIR}")
                # 确保目录存在
                os.makedirs(DIST_TARGET_DIR, exist_ok=True)
                
            return True
        except Exception as e:
            logging.error(f"加载配置文件时出错: {e}")
    else:
        # 创建默认配置文件
        try:
            default_config = {
                'proxy': PROXY_CONFIG,
                'check_interval': CHECK_INTERVAL,
                'retry_interval': 600,
                'extract_dir': 'extracted',
                'overwrite_files': True,
                'dist_target_dir': 'dist_output',
                'post_commands': []  # 默认空列表，不执行任何命令
            }
            with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
                json.dump(default_config, f, indent=4, ensure_ascii=False)
            logging.info(f"已创建默认配置文件: {CONFIG_FILE}")
        except Exception as e:
            logging.error(f"创建配置文件时出错: {e}")
    
    return False

def get_proxies():
    """获取代理设置"""
    if PROXY_CONFIG['enabled']:
        return {
            'http': PROXY_CONFIG['http'],
            'https': PROXY_CONFIG['https']
        }
    return None

def get_last_release_info():
    """获取上次记录的release信息"""
    if os.path.exists(LAST_RELEASE_FILE):
        try:
            with open(LAST_RELEASE_FILE, 'r') as f:
                return json.load(f)
        except Exception as e:
            logging.error(f"读取上次release信息失败: {e}")
    return {"id": None, "tag_name": None, "published_at": None}

def save_release_info(release_info):
    """保存当前release信息"""
    with open(LAST_RELEASE_FILE, 'w') as f:
        json.dump(release_info, f)
    logging.info(f"已保存release信息: {release_info['tag_name']}")

def check_for_new_release():
    """检查是否有新的release"""
    last_release = get_last_release_info()
    
    try:
        # 使用GitHub API获取最新release信息
        headers = {'Accept': 'application/vnd.github.v3+json'}
        proxies = get_proxies()
        response = requests.get(API_URL, headers=headers, proxies=proxies)
        response.raise_for_status()
        latest_release = response.json()
        
        # 提取需要的信息
        release_info = {
            "id": latest_release['id'],
            "tag_name": latest_release['tag_name'],
            "published_at": latest_release['published_at']
        }
        
        # 检查是否是新的release
        if last_release["id"] != release_info["id"]:
            logging.info(f"发现新的release: {release_info['tag_name']}, 发布于 {release_info['published_at']}")
            return release_info, True
        else:
            logging.info(f"没有新的release，最新release: {release_info['tag_name']}")
            return release_info, False
    except Exception as e:
        logging.error(f"检查新release时出错: {e}")
        # 如果API请求失败，尝试使用HTML解析作为备选方案
        try:
            return check_for_new_release_html(), True
        except Exception as e2:
            logging.error(f"HTML解析备选方案也失败: {e2}")
            return last_release, False

def check_for_new_release_html():
    """使用HTML解析作为备选方案获取最新release信息"""
    proxies = get_proxies()
    response = requests.get(REPO_URL, proxies=proxies)
    response.raise_for_status()
    
    soup = BeautifulSoup(response.text, 'html.parser')
    latest_release_section = soup.select_one('.release')
    
    if latest_release_section:
        tag_name = latest_release_section.select_one('.release-header a').text.strip()
        published_at = latest_release_section.select_one('relative-time')['datetime']
        
        # 这里无法获取ID，所以使用标签名和发布日期的组合作为识别符
        release_info = {
            "id": f"{tag_name}_{published_at}",  # 创建一个唯一标识
            "tag_name": tag_name,
            "published_at": published_at
        }
        return release_info
    else:
        raise Exception("无法在HTML中找到release信息")

def download_file(release_info):
    """下载指定的文件"""
    tag_name = release_info['tag_name']
    # 构造下载URL
    download_url = f"https://github.com/other-blowsnow/n8n-i18n-chinese/releases/download/{tag_name}/{FILE_TO_DOWNLOAD}"
    download_path = os.path.join(DOWNLOAD_DIR, f"{tag_name}_{FILE_TO_DOWNLOAD}")
    
    try:
        logging.info(f"开始下载 {download_url}")
        proxies = get_proxies()
        response = requests.get(download_url, stream=True, proxies=proxies)
        response.raise_for_status()
        
        with open(download_path, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)
        
        logging.info(f"文件成功下载到 {download_path}")
        return download_path
    except Exception as e:
        logging.error(f"下载文件时出错: {e}")
        raise

def execute_post_commands(release_tag):
    """执行复制dist目录后的自定义命令"""
    try:
        # 读取配置文件中的post_commands
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            config = json.load(f)
        
        if 'post_commands' not in config or not config['post_commands']:
            logging.info("未配置post_commands，跳过执行命令")
            return
        
        commands = config['post_commands']
        if not isinstance(commands, list):
            commands = [commands]  # 如果是单个命令（字符串），转为列表
        
        if not commands:
            return
        
        import subprocess
        import os
        import platform
        
        logging.info("开始执行自定义命令...")
        
        # 检测是否有Docker相关命令
        has_docker_commands = any('docker' in cmd.lower() for cmd in commands)
        
        # 如果有Docker命令，我们将所有命令合并到一个批处理/shell脚本中执行
        if has_docker_commands:
            logging.info("检测到Docker相关命令，将使用脚本模式执行")
            
            # 确定操作系统和脚本类型
            is_windows = platform.system().lower() == 'windows'
            script_ext = '.bat' if is_windows else '.sh'
            script_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), f'docker_commands{script_ext}')
            
            # 创建脚本内容
            script_content = []
            if is_windows:
                script_content.append('@echo off')
                # 添加管理员权限检查
                script_content.append('echo 检查管理员权限...')
                script_content.append('net session >nul 2>&1')
                script_content.append('if %errorLevel% neq 0 (')
                script_content.append('    echo 警告: 没有管理员权限，某些Docker命令可能会失败。')
                script_content.append(')')
                script_content.append('echo.')
                script_content.append('echo 开始执行命令...')
            else:
                script_content.append('#!/bin/bash')
                script_content.append('echo "检查管理员权限..."')
                script_content.append('if [ "$(id -u)" -ne 0 ]; then')
                script_content.append('    echo "警告: 没有管理员权限，某些Docker命令可能会失败。"')
                script_content.append('fi')
                script_content.append('echo ""')
                script_content.append('echo "开始执行命令..."')
            
            # 添加所有命令到脚本
            for i, cmd in enumerate(commands):
                # 替换变量
                cmd = cmd.replace("${RELEASE_TAG}", release_tag)
                cmd = cmd.replace("${DIST_TARGET_DIR}", DIST_TARGET_DIR or "")
                cmd = cmd.replace("${EXTRACT_DIR}", EXTRACT_DIR or "")
                
                # 添加到脚本，带编号和错误处理
                if is_windows:
                    # 使用纯ASCII字符，避免编码问题
                    script_content.append(f'echo [{i+1}/{len(commands)}] Running: {cmd}')
                    script_content.append(f'call {cmd}')
                    script_content.append('if %errorlevel% neq 0 (')
                    script_content.append(f'    echo Command [{i+1}/{len(commands)}] failed')
                    script_content.append(') else (')
                    script_content.append(f'    echo Command [{i+1}/{len(commands)}] succeeded')
                    script_content.append(')')
                    script_content.append('echo.')
                else:
                    script_content.append(f'echo "[{i+1}/{len(commands)}] 执行命令: {cmd}"')
                    script_content.append(f'{cmd}')
                    script_content.append('if [ $? -ne 0 ]; then')
                    script_content.append(f'    echo "命令 [{i+1}/{len(commands)}] 执行失败"')
                    script_content.append('else')
                    script_content.append(f'    echo "命令 [{i+1}/{len(commands)}] 执行成功"')
                    script_content.append('fi')
                    script_content.append('echo ""')
            
            # 保存脚本，Windows使用ASCII编码确保批处理文件中文可读
            script_content_str = '\n'.join(script_content)
            
            # 对中文文本特殊处理，确保在Windows下显示正确
            if is_windows:
                # Windows下一律使用UTF-8 with BOM编码，提高兼容性
                with open(script_path, 'wb') as f:
                    # 写入UTF-8 BOM头
                    f.write(codecs.BOM_UTF8)
                    # 写入命令行设置代码页命令
                    f.write('@echo off\r\n'.encode('utf-8'))
                    f.write('chcp 65001 > nul\r\n'.encode('utf-8'))  # 设置代码页为UTF-8
                    # 写入实际内容
                    f.write(script_content_str.encode('utf-8'))
                logging.info("已创建UTF-8编码的批处理文件（含BOM头，支持中文）")
            else:
                # Linux/Unix下通常使用UTF-8
                with open(script_path, 'w', encoding='utf-8') as f:
                    f.write(script_content_str)
                logging.info("已创建UTF-8编码的Shell脚本")
            
            # 设置执行权限（Linux）
            if not is_windows:
                try:
                    os.chmod(script_path, 0o755)
                except Exception as e:
                    logging.warning(f"无法设置脚本执行权限: {e}")
            
            # 执行脚本
            logging.info(f"执行脚本: {script_path}")
            
            # 构建命令
            if is_windows:
                # Windows下以管理员身份运行批处理（尽最大努力）
                cmd = f'cmd.exe /c "{script_path}"'
            else:
                # Linux下尽量使用sudo
                cmd = f'bash "{script_path}"'
            
            try:
                # 使用bytes模式而不是text模式，然后手动处理编码
                process = subprocess.Popen(
                    cmd,
                    shell=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=False  # 使用bytes模式
                )
                stdout_bytes, stderr_bytes = process.communicate()
                
                # 尝试不同的编码方式解码输出
                stdout = ""
                stderr = ""
                
                # 编码列表，按优先级排序
                encodings = ['utf-8', 'gbk', 'gb2312', 'gb18030', 'latin1']
                
                # 尝试用不同编码解码stdout
                for encoding in encodings:
                    try:
                        if stdout_bytes:
                            stdout = stdout_bytes.decode(encoding)
                            logging.debug(f"成功使用 {encoding} 解码stdout")
                        break
                    except UnicodeDecodeError:
                        continue
                
                # 如果所有编码都失败，使用errors='replace'参数
                if not stdout and stdout_bytes:
                    stdout = stdout_bytes.decode('utf-8', errors='replace')
                    logging.debug("使用替换字符解码stdout")
                
                # 对stderr执行相同的操作
                for encoding in encodings:
                    try:
                        if stderr_bytes:
                            stderr = stderr_bytes.decode(encoding)
                            logging.debug(f"成功使用 {encoding} 解码stderr")
                        break
                    except UnicodeDecodeError:
                        continue
                
                if not stderr and stderr_bytes:
                    stderr = stderr_bytes.decode('utf-8', errors='replace')
                    logging.debug("使用替换字符解码stderr")
                
                # 清理输出中的不可打印字符和替换字符
                def clean_output(text):
                    if not text:
                        return ""
                    # 替换替换字符（�）和不可打印字符
                    result = ""
                    for char in text:
                        # 保留换行符和制表符等常见可打印控制字符
                        if char in '\n\r\t' or (char.isprintable() and char != '\ufffd'):
                            result += char
                    return result
                
                # 输出脚本执行结果
                if stdout:
                    # 分割并清理每一行
                    lines = stdout.strip().split('\n')
                    for line in lines:
                        clean_line = clean_output(line)
                        if clean_line.strip():  # 如果清理后不为空
                            logging.info(f"脚本输出: {clean_line}")
                
                if process.returncode == 0:
                    logging.info("脚本执行成功")
                else:
                    logging.error(f"脚本执行失败，退出码: {process.returncode}")
                    if stderr:
                        for line in stderr.strip().split('\n'):
                            clean_line = clean_output(line)
                            if clean_line.strip():
                                logging.error(f"脚本错误: {clean_line}")
            except Exception as e:
                logging.error(f"执行脚本时出错: {e}")
        else:
            # 如果没有Docker命令，按原来的方式分别执行
            for i, cmd in enumerate(commands):
                try:
                    # 替换命令中的变量
                    cmd = cmd.replace("${RELEASE_TAG}", release_tag)
                    cmd = cmd.replace("${DIST_TARGET_DIR}", DIST_TARGET_DIR or "")
                    cmd = cmd.replace("${EXTRACT_DIR}", EXTRACT_DIR or "")
                    
                    logging.info(f"执行命令 [{i+1}/{len(commands)}]: {cmd}")
                    
                    # 执行命令
                    process = subprocess.Popen(
                        cmd,
                        shell=True,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=False  # 使用bytes模式
                    )
                    stdout_bytes, stderr_bytes = process.communicate()
                    
                    # 尝试不同的编码方式解码输出
                    stdout = ""
                    stderr = ""
                    
                    # 编码列表，按优先级排序
                    encodings = ['utf-8', 'gbk', 'gb2312', 'gb18030', 'latin1']
                    
                    # 尝试用不同编码解码stdout
                    for encoding in encodings:
                        try:
                            if stdout_bytes:
                                stdout = stdout_bytes.decode(encoding)
                                break
                        except UnicodeDecodeError:
                            continue
                    
                    # 如果所有编码都失败，使用errors='replace'参数
                    if not stdout and stdout_bytes:
                        stdout = stdout_bytes.decode('utf-8', errors='replace')
                    
                    # 对stderr执行相同的操作
                    for encoding in encodings:
                        try:
                            if stderr_bytes:
                                stderr = stderr_bytes.decode(encoding)
                                break
                        except UnicodeDecodeError:
                            continue
                    
                    if not stderr and stderr_bytes:
                        stderr = stderr_bytes.decode('utf-8', errors='replace')
                    
                    # 清理输出中的不可打印字符和替换字符
                    def clean_output(text):
                        if not text:
                            return ""
                        # 替换替换字符（�）和不可打印字符
                        result = ""
                        for char in text:
                            # 保留换行符和制表符等常见可打印控制字符
                            if char in '\n\r\t' or (char.isprintable() and char != '\ufffd'):
                                result += char
                        return result
                        
                    if process.returncode == 0:
                        if stdout.strip():
                            clean_stdout = clean_output(stdout.strip())
                            if clean_stdout:
                                logging.info(f"命令输出: {clean_stdout}")
                        logging.info(f"命令 [{i+1}/{len(commands)}] 执行成功")
                    else:
                        logging.error(f"命令 [{i+1}/{len(commands)}] 执行失败，退出码: {process.returncode}")
                        if stderr.strip():
                            clean_stderr = clean_output(stderr.strip())
                            if clean_stderr:
                                logging.error(f"错误输出: {clean_stderr}")
                except Exception as e:
                    logging.error(f"执行命令时出错: {e}")
        
        logging.info("所有自定义命令执行完毕")
    
    except Exception as e:
        logging.error(f"处理自定义命令时出错: {e}")

def copy_dist_directory(extract_path, release_tag):
    """复制解压目录中的dist目录到指定目标目录"""
    # 重新读取配置，确保获取最新的dist_target_dir设置
    dist_target_dir = None
    try:
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            config = json.load(f)
        if 'dist_target_dir' in config and config['dist_target_dir']:
            dist_target_dir = config['dist_target_dir']
            # 如果是相对路径，则转为绝对路径
            if not os.path.isabs(dist_target_dir):
                dist_target_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), dist_target_dir)
            logging.info(f"使用配置的dist目标目录: {dist_target_dir}")
    except Exception as e:
        logging.error(f"读取dist_target_dir配置时出错: {e}")
    
    # 如果全局变量为None，但配置文件中有设置，则使用配置文件中的设置
    global DIST_TARGET_DIR
    if not DIST_TARGET_DIR and dist_target_dir:
        DIST_TARGET_DIR = dist_target_dir
        logging.info(f"更新DIST_TARGET_DIR为: {DIST_TARGET_DIR}")
    
    if not DIST_TARGET_DIR:
        logging.info("未设置dist目标目录，跳过复制操作")
        return None
    
    dist_source = os.path.join(extract_path, "dist")
    
    # 检查dist目录是否存在
    if not os.path.exists(dist_source) or not os.path.isdir(dist_source):
        logging.warning(f"在解压目录中未找到dist目录: {dist_source}")
        return None
    
    # 确保目标目录存在
    os.makedirs(DIST_TARGET_DIR, exist_ok=True)
    
    import shutil
    
    try:
        logging.info(f"正在复制dist目录 {dist_source} 到 {DIST_TARGET_DIR}")
        
        # 复制目录内容，覆盖现有文件
        for item in os.listdir(dist_source):
            src_item = os.path.join(dist_source, item)
            dst_item = os.path.join(DIST_TARGET_DIR, item)
            
            if os.path.isdir(src_item):
                # 如果是目录，则递归复制
                if os.path.exists(dst_item):
                    # 如果目标目录已存在，则删除它
                    shutil.rmtree(dst_item)
                shutil.copytree(src_item, dst_item)
            else:
                # 如果是文件，则直接复制
                shutil.copy2(src_item, dst_item)
        
        logging.info(f"成功将dist目录复制到 {DIST_TARGET_DIR}")
        
        # 复制成功后执行自定义命令
        execute_post_commands(release_tag)
        
        return DIST_TARGET_DIR
    except Exception as e:
        logging.error(f"复制dist目录时出错: {e}")
        return None

def extract_file(file_path, release_tag):
    """解压下载的tar.gz文件"""
    extract_to = os.path.join(EXTRACT_DIR, release_tag)
    
    # 检查是否需要覆盖文件
    overwrite_files = True  # 默认覆盖
    try:
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            config = json.load(f)
        if 'overwrite_files' in config:
            overwrite_files = config['overwrite_files']
    except Exception:
        pass
    
    # 如果存在目录且需要覆盖
    if os.path.exists(extract_to) and overwrite_files:
        logging.info(f"目标目录已存在，将覆盖内容: {extract_to}")
        # 这里不删除目录，让tarfile的extractall覆盖文件
    
    # 确保目录存在
    os.makedirs(extract_to, exist_ok=True)
    
    try:
        logging.info(f"开始解压文件 {file_path} 到 {extract_to}")
        with tarfile.open(file_path, 'r:gz') as tar:
            tar.extractall(path=extract_to)
        logging.info(f"文件成功解压到 {extract_to}")
        
        # 解压成功后复制dist目录
        copy_dist_directory(extract_to, release_tag)
        
        return extract_to
    except Exception as e:
        logging.error(f"解压文件时出错: {e}")
        raise

def main():
    logging.info("启动GitHub release监视器")
    
    # 加载配置
    config_loaded = load_config()
    if not config_loaded:
        logging.warning("配置加载失败，将使用默认配置")
    
    # 显示当前配置状态
    logging.info(f"当前配置: 检查间隔={CHECK_INTERVAL}秒, 解压目录={EXTRACT_DIR}, Dist目标目录={DIST_TARGET_DIR}")
    
    while True:
        try:
            logging.info("检查新的release...")
            release_info, is_new = check_for_new_release()
            
            if is_new:
                logging.info(f"处理新的release: {release_info['tag_name']}")
                # 下载文件
                file_path = download_file(release_info)
                # 解压文件
                extract_path = extract_file(file_path, release_info['tag_name'])
                # 保存当前release信息
                save_release_info(release_info)
                logging.info(f"新release处理完成: {release_info['tag_name']}")
            else:
                logging.info("没有找到新的release")
            
            # 等待下一次检查
            next_check_time = datetime.now().timestamp() + CHECK_INTERVAL
            next_check_datetime = datetime.fromtimestamp(next_check_time)
            logging.info(f"下一次检查时间: {next_check_datetime.strftime('%Y-%m-%d %H:%M:%S')}")
            time.sleep(CHECK_INTERVAL)
            
        except Exception as e:
            logging.error(f"运行时出错: {e}")
            logging.info("等待10分钟后重试...")
            time.sleep(600)  # 出错时等待10分钟再重试

if __name__ == "__main__":
    main()
