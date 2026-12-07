"""Templates for scheduler units and Windows wrappers."""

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

_VBS_TEMPLATE = (
    'Set shell = CreateObject("WScript.Shell")\r\n'
    'Set processEnv = shell.Environment("PROCESS")\r\n'
    'processEnv("AGENT_ENGINE_ROOT") = "{engine_root}"\r\n'
    'processEnv("AGENT_VAULT_DATA") = "{vault_data}"\r\n'
    'processEnv("KNOWLEDGE_VAULT_PATH") = "{vault}"\r\n'
    'processEnv("KNOWLEDGE_VAULT_BRANCH") = "{branch}"\r\n'
    'script = "{script}"\r\n'
    'shell.Run "cmd.exe /c " & Chr(34) & script & Chr(34) '
    '& " {mode}", 0, True\r\n'
)

