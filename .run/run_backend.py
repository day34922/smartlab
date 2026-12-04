"""后端启动器：OS 级重定向日志后 execv 到 java，进程 PID 不变。

任务计划不继承当前 shell 的环境，所以这里自己去注册表取模型 key，
并显式指定端口，同时清掉会污染 Spring 配置的 SERVER__PORT / SERVER__HOST。
"""

import os
import winreg

BASE = r"D:\smartlab3"
JAVA = r"D:\smartlab2\tools\jdk-21\bin\java.exe"
JAVA_HOME = r"D:\smartlab2\tools\jdk-21"
BACKEND = os.path.join(BASE, "Backend")
JAR = os.path.join(BACKEND, "target", "smartlab-backend-2.0.0.jar")
LOG = os.path.join(BASE, ".run", "logs", "backend.log")


def user_env(name):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            value, _ = winreg.QueryValueEx(key, name)
            return value
    except OSError:
        return None


api_key = user_env("SMARTLAB_AGENT_API_KEY")
if api_key:
    os.environ["SMARTLAB_AGENT_API_KEY"] = api_key
os.environ["JAVA_HOME"] = JAVA_HOME
for name in ("SERVER__PORT", "SERVER__HOST"):
    os.environ.pop(name, None)

os.makedirs(os.path.dirname(LOG), exist_ok=True)
fd = os.open(LOG, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_BINARY)
os.dup2(fd, 1)
os.dup2(fd, 2)
os.close(fd)

os.chdir(BACKEND)
os.execv(JAVA, [JAVA, "-Dfile.encoding=UTF-8", "-jar", JAR, "--server.port=8080"])
