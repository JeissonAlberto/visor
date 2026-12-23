"""Observación de DNS configurados, sin consultas externas ni cambios de red."""
import ipaddress
import json
import os
from pathlib import Path
import platform
import re
import shutil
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
            # Preserve IPv6 zone IDs: link-local addresses can be ambiguous
            # across interfaces, and the zone is part of their usable identity.
            ip = str(ipaddress.ip_address(token))
        except ValueError:
            continue
        if ip not in found:
            found.append(ip)
    return found


def is_termux():
    return bool(os.environ.get("TERMUX_VERSION") or os.environ.get("PREFIX", "").startswith("/data/data/com.termux/"))


def termux_wifi_connection():
    """Obtiene campos permitidos de la conexión Wi-Fi actual vía Termux:API.

    No inicia un escaneo; los datos quedan en pantalla y nunca se envían a terceros.
    """
    if not is_termux():
        return ""
    if not shutil.which("termux-wifi-connectioninfo"):
        return "Termux:API no disponible (requiere la app Termux:API y el paquete termux-api)."
    try:
        result = subprocess.run(
            ["termux-wifi-connectioninfo"], capture_output=True, text=True,
            timeout=4, check=False,
        )
    except subprocess.TimeoutExpired:
        return "La consulta de Termux:API superó el límite de 4 segundos; no se obtuvo información Wi-Fi."
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return "No se pudo ejecutar Termux:API para obtener información Wi-Fi."
    if result.returncode != 0:
        return "Termux:API no pudo obtener información Wi-Fi; revisa su disponibilidad y permisos."
    try:
        info = json.loads(result.stdout)
    except (TypeError, ValueError):
        return "Termux:API no devolvió información Wi-Fi válida; puede estar limitada por permisos/conexión."
    if not isinstance(info, dict) or not info:
        return "No hay información de conexión Wi-Fi disponible."

    labels = {
        "ssid": "SSID",
        "bssid": "BSSID",
        "ip": "IP Wi-Fi",
        "rssi": "Señal (dBm)",
        "link_speed_mbps": "Velocidad de enlace (Mbps)",
        "frequency_mhz": "Frecuencia (MHz)",
        "supplicant_state": "Estado Wi-Fi",
    }
    lines = []
    for key, label in labels.items():
        value = info.get(key)
        if isinstance(value, (str, int, float)) and not isinstance(value, bool):
            value = re.sub(r"[\x00-\x1f\x7f]", "", str(value)).strip()[:128]
            if value and value.lower() not in {"<unknown ssid>", "unknown"}:
                lines.append(f"{label}: {value}")
    return "\n".join(lines) if lines else "La API respondió, pero no entregó campos Wi-Fi visibles."


def local_dns():
    """Devuelve fuentes observables; no garantiza que sean el resolvedor efectivo."""
    system = platform.system().lower()
    if is_termux():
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
