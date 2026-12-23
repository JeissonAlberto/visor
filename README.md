# Visor — Monitor de Red
> by **Jasol Group** · Saravena, Arauca, Colombia

**Visor** es una herramienta de monitoreo de red ligera, sin dependencias externas, inspirada en Zabbix. Pensada para técnicos de ISP y soporte NOC que necesitan visibilidad rápida de su infraestructura.

---

## ⚡ Características

| Feature | Descripción |
|---|---|
| 📡 Monitoreo de dispositivos | Ping por IP, dominio o MAC (ARP) |
| 🌐 Verificación de servicios web | HTTP con código de respuesta y latencia |
| 📶 Test de calidad de internet | Latencia avg/min/max, jitter y pérdida de paquetes |
| 🌐 Test IPv6 externo | Abre test-ipv6.com en el navegador, sin importar resultados |
| 🗺️ Escaneo de rango IP | Descubre hosts activos en una subred CIDR |
| 📧 Alertas por correo | Gmail SMTP — notifica caídas y recuperaciones |
| 📋 Reportes automáticos | Guarda TXT o JSON en `/reports` |
| 🧙 Asistente de configuración | `visor --setup` guía paso a paso |
| 🎨 Colores en consola | Interfaz legible, compatible Win/Linux/macOS |
| 🗺️ Topología verificada | Mapa LAN + ruta L3 con evidencias ARP, ICMP, gateway y traceroute |
| 📶 Clientes Wi-Fi | Detecta clientes de la LAN y confirma asociaciones mediante AP/MikroTik configurado |
| 🌍 Vigilancia pública | Comprueba continuamente redes sociales, bancos y portales oficiales configurados |

---

## 🚀 Instalación: clonar y escribir `visor`

En Windows y Linux/macOS, el instalador crea un entorno aislado dentro del repositorio;
en Termux usa el Python administrado por `pkg`. En todos los casos instala el comando
`visor` en el PATH sin pedirte activar un entorno manualmente.

### Windows
```powershell
git clone https://github.com/JeissonAlberto/visor.git
cd visor
.\instalar.bat
```

Después abre una terminal nueva. Desde cualquier carpeta podrás ejecutar:

```powershell
visor
visor --version
```

### Linux / macOS
```bash
git clone https://github.com/JeissonAlberto/visor.git
cd visor
chmod +x instalar.sh visor
./instalar.sh
```

### Termux (Android)
Ejecuta cada línea por separado en Termux; no combines `pkg update` con `pkg install`:

```bash
pkg update
pkg install python git
cd ~
git clone https://github.com/JeissonAlberto/visor.git
cd visor
chmod +x instalar.sh visor
bash instalar.sh
visor --version
```

El instalador de Termux usa el Python que administra `pkg`, no crea un entorno `venv`
ni instala paquetes con `pip`; Visor no requiere dependencias Python externas. Para
actualizar una copia ya clonada:

```bash
cd ~/visor
git pull --ff-only origin main
bash instalar.sh
```

El instalador de Linux/macOS usa `.venv/` dentro del repositorio y registra `visor` en
`~/.local/bin`; no modifica el Python del sistema. Si mueves el repositorio después de
instalar, vuelve a ejecutar el instalador para actualizar la ruta del comando. En Termux,
el lanzador queda en `$PREFIX/bin`, que normalmente ya forma parte del `PATH`.

**Requisito:** Python 3.10+. En Android, algunas funciones que dependen de utilidades
externas de Linux pueden no estar disponibles; la instalación del comando no implica que
todas las funciones de red hayan sido validadas en todos los dispositivos Termux.

---

## ▶️ Uso

```bash
visor                # Menú interactivo principal
visor --scan         # Escaneo único de dispositivos
visor --web          # Verificar servicios web
visor --internet     # Test de calidad de internet
visor --ipv6         # Abrir test-ipv6.com en el navegador
visor --abuseip IP   # Consulta manual de reputación en AbuseIPDB
visor --watch        # Monitoreo continuo LAN + servicios públicos
visor --setup        # Asistente de configuración
visor --report       # Ver último reporte
visor --topology [HOST]       # Topología LAN + ruta L3 verificada
visor --infra-check [HOST]    # Revisión L3 mediante el orquestador NOC
visor --topology-watch [HOST] # Monitor continuo por salto
visor --watch-interval 60 --watch-cycles 10 # Parámetros de topology-watch
visor --version      # Ver versión
```

El diagnóstico interactivo de calidad acepta entre **1 y 120 paquetes** por medición;
se rechazan cantidades inválidas antes de iniciar tráfico de red. Las trazas de ruta
aceptan como máximo **64 saltos** para evitar cargas desproporcionadas.

---

## 📁 Estructura

```
visor/
├── instalar.bat             ← Instalador automático Windows
├── instalar.sh              ← Instalador automático Linux/macOS
├── main.py                  ← Punto de entrada
├── setup.py / pyproject.toml← Registro del comando "visor"
├── config/
│   ├── device.py            ← 📝 TUS dispositivos y servicios web
│   ├── smtp_config.py       ← 📝 Correo para alertas
│   └── settings.py          ← Configuración general
├── core/
│   ├── monitor.py           ← Escaneo de dispositivos
│   ├── red.py               ← Ping, ARP, escaneo de rangos
│   ├── web_service.py       ← Verificación HTTP
│   ├── test_internet.py     ← Test de calidad de internet
│   ├── topology.py          ← Topología LAN + ruta L3 verificadas
│   ├── path_monitor.py      ← Monitor continuo por salto
│   ├── wifi.py              ← Contexto Wi-Fi y asociaciones autorizadas
│   ├── mail.py              ← Alertas por correo
│   └── colores.py           ← Estilos de consola
├── ui/
│   ├── menu.py              ← Menú interactivo
│   └── setup_wizard.py      ← Asistente de configuración
├── utils/
│   └── reportes.py          ← Generación y gestión de reportes
└── reports/                 ← Reportes generados (gitignoreado)
```

---

## ⚙️ Configuración

### Dispositivos (`config/device.py`)

```python
DISPOSITIVOS = [
    {"nombre": "Router",       "ip": "192.168.1.1",  "mac": "",                  "tipo": "lan",      "grupo": "Red principal"},
    {"nombre": "AP TP-Link 1", "ip": "",              "mac": "B0:BE:76:2D:E1:59", "tipo": "lan",      "grupo": "Red principal"},
    {"nombre": "Servidor Web", "ip": "mipagina.com",  "mac": "",                  "tipo": "servidor", "grupo": "Producción"},
]

SERVICIOS_WEB = [
    {"nombre": "Mi sitio",  "url": "https://mipagina.com"},
]

RANGO_SCAN = "192.168.1.0/24"
```

### Geolocalización de IP públicas (`ip-api.com`)

La geolocalización manual y la que se muestra al escanear rangos consulta `ip-api.com` y
envía al proveedor las IP públicas consultadas. El endpoint JSON gratuito usa HTTP sin TLS,
por lo que la solicitud y la respuesta pueden ser observadas o modificadas en tránsito;
los resultados son orientativos y no deben usarse como evidencia operativa concluyente.
Además, la documentación oficial del proveedor indica que el endpoint gratuito no permite
uso comercial. No lo uses en despliegues comerciales o de producción; para ese escenario
se requiere un servicio cuyo plan y términos autoricen expresamente ese uso. Visor no
configura ni activa proveedores alternativos.

### API de Proxmox y TLS

La conexión a Proxmox valida por defecto los certificados contra la CA del sistema.
Para usar una CA interna o el certificado de la instalación, indica su ruta sin
incluir secretos en el repositorio:

```bash
export VISOR_PROXMOX_CA_FILE="/ruta/a/proxmox-ca.pem"
```

Visor verifica siempre la identidad del servidor, incluida una IP literal. Usa
un nombre DNS que figure en el SAN del certificado o, si conectas por IP, un
certificado que incluya esa IP. La variable histórica
`VISOR_PROXMOX_INSECURE_TLS` ya no desactiva la verificación. Si el certificado
no es válido, corrígelo o configura la CA interna antes de volver a conectar.

### Identidad SSH de MikroTik

Visor exige una clave de host conocida y autenticación no interactiva. Registra
primero la clave en `known_hosts` tras verificar la huella por un canal confiable.
Usa una cuenta de monitoreo de solo lectura. Las claves nuevas o cambiadas no se
aceptan automáticamente.

### Vigilancia pública continua

El modo `visor --watch` comprueba la disponibilidad HTTP de los servicios incluidos en
estas categorías: redes sociales, bancos colombianos y portales oficiales de Saravena,
Arauca y Sisbén. Si un servicio cambia de disponible a caído, o se recupera, Visor genera
una alerta de transición y la registra en pantalla/correo si el correo está configurado.

La lista inicial incluye únicamente páginas públicas. Visor **no** inicia sesión en
WhatsApp, bancos, redes sociales o portales estatales; no lee chats, saldos, movimientos,
contraseñas ni documentos personales. Para ampliar la vigilancia se agregan URLs públicas
en `core/web_service.py` o en `config/device.py`. No se rastrea automáticamente todo
internet ni todos los dominios `.gov`, porque eso sería impreciso y podría generar tráfico
indebido: se trabaja con una lista explícita de portales autorizados.

### Alertas de correo (sin secretos en Git)

Configura las credenciales mediante variables de entorno:

```bash
export VISOR_SMTP_USER="mi_correo@gmail.com"
export VISOR_SMTP_PASS="xxxx xxxx xxxx xxxx"
export VISOR_SMTP_DESTINATARIO="noc@empresa.com"
# Opcional: VISOR_SMTP_SERVER y VISOR_SMTP_PORT (por defecto Gmail/465)
```

También puedes usar `visor --setup`: el asistente guarda la configuración en
`config/smtp_config_local.py`, un archivo excluido de Git. Obtén tu contraseña
de aplicación en [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords).

Las credenciales de infraestructura siguen el mismo criterio:
`VISOR_MIKROTIK_PASS`, `VISOR_PROXMOX_PASS`, `VISOR_PROXMOX_TOKEN_ID` y
`VISOR_PROXMOX_TOKEN_SECRET`.

---

## 📜 Historial de versiones

| Versión | Cambios |
|---|---|
| **v2.0** | Refactor completo · Comando `visor` global · Instaladores automáticos · CLI con flags · Escaneo CIDR · Jitter · Reportes JSON/TXT · Asistente de configuración |
| **v1.0** | Versión original ([jsamrngs/zabbixcito](https://github.com/jsamrngs/zabbixcito)) — menú básico, ping, ARP, alertas email |

---

## 👤 Créditos

- **v1.0 original:** [@jsamrngs](https://github.com/jsamrngs/zabbixcito)
- **v2.0 Visor:** [Jasol Group](https://site.zapia.com/oiki3u0z) · Saravena, Arauca, Colombia

---

*Visor v5.2.1 — Python 3.10+ · Solo stdlib · Open source*


#### Clientes Wi-Fi

La búsqueda LAN también incluye equipos conectados por Wi-Fi si están en la misma
subred. Para confirmar el medio inalámbrico y obtener interfaz, señal, tasas y
uptime, configura el AP/MikroTik autorizado mediante variables de entorno:

```powershell
$env:VISOR_WIFI_ROUTER_HOST="IP_DEL_AP_O_MIKROTIK"
$env:VISOR_MIKROTIK_PASS="tu_clave"
```

La tabla de asociaciones solo se consulta si ambas variables están configuradas.
Si no se dispone del AP, el equipo se reporta como `lan_no_clasificado`: ARP no
permite afirmar si la conexión remota es cableada o inalámbrica.

### Topología verificada

Para obtener un mapa conservador de la red desde el equipo donde ejecutas Visor:

```bash
visor --topology
visor --topology 1.1.1.1
```

El comando descubre equipos LAN, identifica la ruta por defecto, traza la ruta L3
hacia el destino y conserva la ficha disponible de cada equipo: IP, MAC, fabricante,
hostname, puertos observados, riesgo, evidencias y verificaciones. Genera archivos
JSON, TXT y Graphviz DOT en `reports/`.

Visor no inventa conexiones entre equipos. ARP confirma vecindad L2 desde la estación,
pero no el puerto físico del switch; traceroute confirma un camino L3 observado, pero
no una conexión física. Las conexiones parciales o con timeout quedan marcadas como
no verificadas.



### Monitor 24/7 estilo PingPlotter

Para observar continuamente latencia y pérdida por salto, Visor incluye un
monitor multiplataforma basado en `traceroute` y `ping`. No modifica equipos:
solo toma muestras ICMP y actualiza los archivos vivos en `reports/`.

```powershell
python .\main.py --topology-watch 8.8.8.8 --watch-interval 60
```

`--watch-interval` está expresado en segundos y acepta de 10 a 86.400 segundos
(24 horas), evitando intervalos accidentales que puedan exceder los límites de
espera del sistema. `--watch-cycles N` permite limitar el número de muestras.
Con `--watch-cycles 0` permanece activo hasta
presionar `Ctrl+C`. Se actualizan `topology_live.drawio`, `topology_live.json`,
`topology_live.txt`, además del historial JSONL y CSV. El draw.io incluye el
promedio ICMP y porcentaje de pérdida por salto.


### Test IPv6 externo

Ejecuta `visor --ipv6` o elige **V** en el menú para abrir `https://test-ipv6.com/` en el navegador del equipo. Es un servicio de terceros: recibirá la IP pública de la conexión. Visor no ejecuta la prueba, no lee ni guarda sus resultados. Abrir el navegador no garantiza que el sitio cargue ni que el equipo tenga conectividad IPv6; si aparece un error de certificado, no lo ignores.

### Reputación IP con AbuseIPDB (opcional)

Consulta manual y de solo lectura, desde el menú **P** o con `visor --abuseip 8.8.8.8`. Requiere configurar en el entorno local `VISOR_ABUSEIPDB_API_KEY`, obtenida desde https://www.abuseipdb.com/account/api. No la incluyas en Git, argumentos, capturas ni reportes; configúrala de forma temporal y segura en tu entorno. La consulta envía la IP pública elegida a AbuseIPDB por HTTPS, usa el endpoint oficial `check` con una ventana de 90 días y no envía IPs privadas. Sin clave no hace consultas. No reporta ni bloquea IPs, no se ejecuta automáticamente y no guarda resultados. La puntuación es un indicador externo, no prueba concluyente; 0 no garantiza seguridad. El servicio limita las consultas según el plan. Si aparece HTTP 429, espera la renovación de la cuota.

### DNS, topología y Aircrack-ng

- Menú **7 — Interfaces y DNS locales**: muestra fuentes DNS observables del sistema, no garantiza cuál está activo. En Termux las propiedades pueden estar vacías y no reflejar DNS privado o VPN. Si instalaste la app Termux:API desde el mismo canal que Termux, `pkg install termux-api` permite mostrar SSID, BSSID, IP Wi-Fi, señal y otros campos disponibles de la conexión actual; requiere permisos de Android y no inicia un escaneo. Según la versión de Android y el estado de la conexión algunos valores pueden faltar o ser incorrectos. Visor cancela la consulta si supera cuatro segundos y distingue ese caso de una respuesta inválida, sin atribuir el problema automáticamente a los permisos. En Linux un localhost en resolv.conf puede ser un proxy.
- Menú **T — Topología LAN y ruta de salida**: descubre la LAN y traza hacia el destino indicado (por defecto 8.8.8.8); puede generar tráfico y debe usarse únicamente en redes autorizadas. Los saltos sin respuesta no prueban caída y las rutas L3 no identifican cableado físico. Android puede restringir funciones.
- Menú **W — Aircrack-ng**: información y detección del ejecutable en PATH; no instala ni ejecuta la suite, no captura tráfico ni modifica interfaces. El uso de la suite requiere autorización y hardware/controladores/permisos compatibles, especialmente en Android. El proyecto upstream es GPL-2.0; Visor no distribuye ni incorpora su código.
