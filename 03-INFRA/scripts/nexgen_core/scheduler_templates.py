"""Templates for scheduler units and Windows wrappers."""
import re

_SYSTEMD_TIMER = """[Unit]
Description=agent-sync guard every 30 minutes and shortly after login

[Timer]
OnStartupSec=3min
OnUnitActiveSec=30min
Persistent=true

[Install]
WantedBy=timers.target
"""

_SYSTEMD_HEARTBEAT_TIMER = """[Unit]
Description=Hourly check that the agent sync is still completing

[Timer]
OnStartupSec=5min
OnUnitActiveSec=1h
Persistent=true

[Install]
WantedBy=timers.target
"""

_SYSTEMD_ALERT_TEMPLATE = """[Unit]
Description=Tell the user that %i could not run

[Service]
Type=oneshot
ExecStart=%h/.local/bin/nexgen notify-failure %i
"""

#: The scheduled tasks this engine creates. Each runs a VBS wrapper through `wscript.exe`,
#: the one form measured to show no window: a task that starts a `.cmd` flashes a console.
WINDOWS_TASKS = ("KnowledgeVault Agent Sync", "KnowledgeVault Agent Sync Logon", "KnowledgeVault Agent Heartbeat")


def task_is_hidden(task_xml: str) -> bool:
    """Whether every action of an exported task (`schtasks /Query /XML`) starts `wscript.exe`."""
    commands = re.findall(r"<Command>(.*?)</Command>", task_xml, re.S)
    return bool(commands) and all(
        command.strip().strip('"').replace("\\", "/").rsplit("/", 1)[-1].lower() == "wscript.exe"
        for command in commands)


_VBS_TEMPLATE = (
    'Set shell = CreateObject("WScript.Shell")\r\n'
    'Set processEnv = shell.Environment("PROCESS")\r\n'
    'processEnv("AGENT_ENGINE_ROOT") = "{engine_root}"\r\n'
    'processEnv("AGENT_VAULT_DATA") = "{vault_data}"\r\n'
    'processEnv("KNOWLEDGE_VAULT_PATH") = "{vault}"\r\n'
    'processEnv("KNOWLEDGE_VAULT_BRANCH") = "{branch}"\r\n'
    'script = "{script}"\r\n'
    # The command's exit code becomes the wrapper's, so the task's record says how the run ended.
    'WScript.Quit shell.Run("cmd.exe /c " & Chr(34) & script & Chr(34) '
    '& " {mode}", 0, True)\r\n'
)

