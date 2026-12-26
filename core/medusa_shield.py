"""
core/medusa_shield.py — Escáner de seguridad AI-First y protección de integridad.
Inspirado en Medusa (Pantheon-Security).
"""

import os
import re

# Patrones de búsqueda de secretos (Inspirado en Medusa)
SECRET_PATTERNS = {
    "GITHUB_TOKEN": r"ghp_[a-zA-Z0-9]{36}",
    # Detect the current fine-grained PAT shape documented by Gitleaks' rule.
    # Reference: https://github.com/gitleaks/gitleaks/blob/master/config/gitleaks.toml
    "GITHUB_FINE_GRAINED_TOKEN": r"github_pat_[A-Za-z0-9_]{82}",
    "GENERIC_API_KEY": r"(?i)(api_key|secret|password|passwd|auth_token)['\"]?\s*[:=]\s*['\"]?([a-zA-Z0-9_\-\.]{16,})['\"]?",
    "MIKROTIK_USER": r"(?i)(user|username)['\"]?\s*[:=]\s*['\"]?(admin|mikrotik|manager)['\"]?",
    "PRIVATE_KEY": r"-----BEGIN (RSA|EC|DSA|OPENSSH) PRIVATE KEY-----",
}

def scan_for_secrets(directory):
    """Escanea archivos buscando claves o secretos filtrados."""
    findings = []
    # os.walk follows a symlink supplied as its top-level path even though its
    # default does not follow symlinked child directories. Keep the requested
    # scan scope explicit and report that the root itself was not inspected.
    if os.path.islink(directory):
        return [{"file": os.fspath(directory), "type": "SCAN_SKIPPED", "line": 0}]

    def report_walk_error(exc):
        # os.walk omite los errores de recorrido si no se proporciona onerror.
        # Informa que el análisis quedó incompleto sin divulgar rutas locales.
        findings.append({
            "file": "<directorio>",
            "type": "SCAN_ERROR",
            "line": 0,
        })

    for root, dirs, files in os.walk(directory, onerror=report_walk_error):
        # Prune only the dependency and Git metadata directories themselves;
        # substring checks would also skip legitimate paths such as .github.
        kept_dirs = []
        for name in dirs:
            if name in {".git", "node_modules"}:
                continue
            path = os.path.join(root, name)
            if os.path.islink(path):
                findings.append({
                    "file": path,
                    "type": "SCAN_SKIPPED",
                    "line": 0,
                })
                continue
            kept_dirs.append(name)
        dirs[:] = kept_dirs
        for file in files:
            if file.lower().endswith((".py", ".bat", ".sh", ".json", ".txt", ".md", ".env")):
                path = os.path.join(root, file)
                # Keep the scan within its requested tree; opening a file symlink
                # would follow it and could inspect content outside that scope.
                if os.path.islink(path):
                    findings.append({
                        "file": path,
                        "type": "SCAN_SKIPPED",
                        "line": 0,
                    })
                    continue
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        content = f.read()
                        for name, pattern in SECRET_PATTERNS.items():
                            matches = re.finditer(pattern, content)
                            for match in matches:
                                findings.append({
                                    "file": path,
                                    "type": name,
                                    "line": content.count("\n", 0, match.start()) + 1
                                })
                except (OSError, UnicodeError):
                    # Do not treat an unreadable file as a clean scan result.
                    findings.append({
                        "file": path,
                        "type": "SCAN_ERROR",
                        "line": 0,
                    })
    # os.walk order is filesystem-dependent; stable sorting makes reports and
    # downstream tests reproducible without changing what was scanned.
    findings.sort(key=lambda item: (item.get("file", "").casefold(), item.get("type", ""), item.get("line", 0)))
    return findings

def audit_ai_integrity():
    """Comprueba presencia de módulos; no verifica hashes ni integridad de contenido."""
    critical_dirs = ["core", "config", "ui"]
    status = []
    for directory in critical_dirs:
        if os.path.isdir(directory):
            status.append({
                "module": directory,
                "status": "PRESENT",
                "check": "Directorio presente; contenido no verificado",
            })
        else:
            status.append({
                "module": directory,
                "status": "MISSING",
                "check": "Directorio crítico no encontrado",
            })
    return status

def medusa_full_scan(path="."):
    """Ejecuta un escaneo completo estilo Medusa."""
    return {
        "secrets": scan_for_secrets(path),
        "integrity": audit_ai_integrity(),
    }
