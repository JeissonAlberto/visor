"""Observación de DNS configurados, sin consultas externas ni cambios de red."""
import ipaddress
import os
from pathlib import Path
import platform
import subprocess


def _run(args):
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=4, check=False)
        return result.stdout if result.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return ""


def _addresses(text):
    found = []
    for token in text.replace(",", " ").split():
        token = token.strip("[]()")
        try:
            ip = str(ipaddress.ip_address(token.split("%", 1)[0]))
        except ValueError:
            continue
        if ip not in found:
            found.append(ip)
    return found


def local_dns():
    """Devuelve fuentes observables; no garantiza que sean el resolvedor efectivo."""
    system = platform.system().lower()
    if os.environ.get("TERMUX_VERSION") or os.environ.get("PREFIX", "").startswith("/data/data/com.termux/"):
        values = []
        for key in ("net.dns1", "net.dns2", "net.dns3", "net.dns4"):
            values.extend(_addresses(_run(["getprop", key])))
        return [("Propiedades de Android (pueden estar ocultas o no reflejar DNS privado)", list(dict.fromkeys(values)))]
    if system == "windows":
        command = "Get-DnsClientServerAddress | ForEach-Object { $_.ServerAddresses }"
        output = _run(["powershell", "-NoProfile", "-NonInteractive", "-Command", command])
        return [("Windows: DNS configurados en interfaces (no necesariamente activa)", _addresses(output))]
    sources = []
    try:
        lines = Path("/etc/resolv.conf").read_text(encoding="utf-8").splitlines()
        values = []
        for line in lines:
            parts = line.split("#", 1)[0].split()
            if len(parts) >= 2 and parts[0] == "nameserver":
                values.extend(_addresses(parts[1]))
        sources.append(("/etc/resolv.conf (puede ser un proxy local)", list(dict.fromkeys(values))))
    except (OSError, UnicodeError):
        pass
    output = _run(["resolvectl", "dns"])
    if output:
        sources.append(("resolvectl: DNS por enlaces (no necesariamente activo)", _addresses(output)))
    return sources or [("Fuentes del sistema no disponibles", [])]
