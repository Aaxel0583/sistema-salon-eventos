# Sistema de Reservaciones y Gestión para Salón de Eventos

Aplicación web para cotizar, reservar y cobrar eventos en un salón con tres espacios. Python 3.11 + Flask, HTML5/CSS3 sin framework y PostgreSQL con las reglas críticas en PL/pgSQL (SRS v2.0 §4.5, SDD v2.0).

**Estado: Sprint 3 terminado (Release 3 · Finanzas y Reportes). Las doce historias de usuario están construidas y probadas.**

| Sprint | Historias | Estado |
|---|---|---|
| 1 · Núcleo y catálogos | HU-001 Autenticación · HU-002 Alta de clientes · HU-003 Salones · HU-004 Platillos y paquetes | Terminado |
| 2 · Parte 1 | HU-005 Registro y cotización de eventos · HU-006 Tablero y gestión de eventos | Terminado |
| 2 · Parte 2 | HU-007 Aforo y traslape en la base (BF001, BF002) · HU-008 Portal del cliente | Terminado |
| 3 | HU-009 Pagos y finiquito (BF005, BF0010) · HU-010 Cartera a 21 días · HU-011 Proyectos activos · HU-012 Proyectos realizados · descarga en CSV | Terminado |

---

## Inicio rápido

Para descargar el sistema y correrlo en tu computadora. Necesitas Python 3.11, Git y una base PostgreSQL 16 o superior (una cuenta gratuita de [Neon](https://console.neon.tech) o un PostgreSQL local). Las secciones 1 a 8 explican cada paso con detalle.

```bash
# 1. Descargar el código
git clone https://github.com/Aaxel0583/sistema-salon-eventos.git
cd sistema-salon-eventos

# 2. Entorno virtual y dependencias
python -m venv .venv
.venv\Scripts\Activate.ps1        # Windows (PowerShell)
# source .venv/bin/activate       # Linux / macOS
pip install -r requirements.txt

# 3. Configuración
copy .env.example .env            # Linux / macOS: cp .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"
```

Abre `.env` y llena:

- `SECRET_KEY`: la llave que imprimió el último comando.
- `DATABASE_URL`: la cadena de conexión de tu base. En Neon usa la cadena **directa** (sin `-pooler`) terminada en `?sslmode=require`.
- `COOKIE_SEGURA=0`: déjalo así en tu computadora; con `1` y sin HTTPS no podrás iniciar sesión.

```bash
# 4. Tablas, reglas y datos de ejemplo
python -m basedatos.instalar

# 5. Primer gerente (imprime una clave temporal que se cambia al entrar)
python -m administracion.admin crear-gerente --nombre "Tu nombre" --correo gerente@salon.mx

# 6. Ejecutar
flask --app wsgi run --debug
```

Abre <http://127.0.0.1:5000> e inicia sesión con el correo y la clave temporal.

`main` tiene la última versión liberada; `develop` tiene lo integrado del sprint en curso.

---

## 1. Requisitos previos

| Herramienta | Versión | Para qué |
|---|---|---|
| Python | 3.11 (RD-01) | Ejecutar la aplicación |
| Git | cualquiera reciente | Control de versiones (Plan §11) |
| Cuenta en Neon | nivel gratuito (RD-05) | PostgreSQL administrado con respaldo |
| VS Code | — | Editor acordado en el Plan §17 |
| psql | opcional | Ejecutar scripts SQL a mano |

## 2. Repositorio y modelo de ramas (Plan de Proyecto §11)

Así se creó el repositorio y así trabaja el equipo. Si solo quieres descargarlo y correrlo, usa el [Inicio rápido](#inicio-rápido).

```bash
git init
git add .
git commit -m "chore: estructura base del Sprint 1"
git branch -M main
git checkout -b develop
git remote add origin https://github.com/<organizacion>/sistema-salon-eventos.git
git push -u origin main develop
```

Una rama por Historia de Usuario, que se fusiona a `develop` por *pull request* revisado por el otro desarrollador (quien escribe no revisa):

```bash
git checkout develop
git checkout -b feature/HU-001
# ... trabajo ...
git commit -m "feat(HU-001): bloqueo al quinto intento fallido (RF-03)"
git push -u origin feature/HU-001
```

Protege `main` y `develop` en GitHub (Settings → Branches → Require a pull request).
Al cerrar el sprint: `develop` → `main` y etiqueta `git tag -a v1.0-sprint1 -m "Release 1"`.

## 3. Base de datos en Neon

1. Entra a <https://console.neon.tech> y crea un proyecto (región más cercana, PostgreSQL 16 o superior).
2. Crea la base `salon` (o usa `neondb`).
3. En **Connection string** copia la cadena **directa** (el host *sin* `-pooler`). La aplicación ya trae su propio pool de conexiones; usar además el pooler de Neon no aporta y puede chocar con sentencias preparadas.
4. La cadena debe terminar en `?sslmode=require` (IE-01: conexión cifrada).
5. Crea una segunda rama de Neon llamada `pruebas` (Branches → New branch). Ahí corren las pruebas automáticas sin tocar los datos reales.

## 4. Entorno virtual y dependencias

```bash
python -m venv .venv
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# Linux / macOS
source .venv/bin/activate

pip install -r requirements.txt
```

## 5. Archivo de configuración (DA-06, RNF-07)

```bash
cp .env.example .env          # en Windows: copy .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"   # pega el resultado en SECRET_KEY
```

Llena `DATABASE_URL` con la cadena de Neon y `NOMBRE_NEGOCIO` con el nombre del salón. **`.env` nunca se sube al repositorio** (ya está en `.gitignore`).

## 6. Instalar el esquema

Opción A, con Python (funciona igual en Windows):

```bash
python -m basedatos.instalar
```

Opción B, con psql o pegando cada archivo en el *SQL Editor* de Neon, **en este orden**:

```
basedatos/01_esquema.sql         tablas, llaves y restricciones (RN-06, RN-07, RN-11, RN-12)
basedatos/02_reglas_sprint1.sql  triggers BF003, BF004 y bitácora inalterable
basedatos/03_semilla.sql         3 salones, 13 platillos y 3 paquetes estándar
basedatos/04_eventos_sprint2.sql clave EVT-AAAA-NNNN, cotización y vistas del tablero (IB-01, IB-07, IB-10, IB-11)
basedatos/05_reglas_sprint2.sql  triggers de aforo BF001 (IB-02) y de disponibilidad BF002 (IB-03)
basedatos/06_finanzas_sprint3.sql registro de pago BF005 y finiquito (IB-06), cartera (IB-08) y reportes (IB-09)
```

### Actualizar una base que ya tiene un sprint anterior

Si tu base de Neon ya tiene datos **no uses `--reiniciar`** (los borraría). Ejecuta solo los scripts que te faltan:

```bash
# Base con el Sprint 1 (scripts 01 a 03)
python -m basedatos.instalar --solo 02_reglas_sprint1.sql 04_eventos_sprint2.sql 05_reglas_sprint2.sql

# Base con el Sprint 2 · Parte 1 (scripts 01 a 04)
python -m basedatos.instalar --solo 02_reglas_sprint1.sql 05_reglas_sprint2.sql 06_finanzas_sprint3.sql

# Base con el Sprint 2 completo (scripts 01 a 05)
python -m basedatos.instalar --solo 06_finanzas_sprint3.sql
```

El script 02 se vuelve a ejecutar porque su trigger de reducción de capacidad (BF004) ahora comparte un candado con el de aforo (BF001). Todos los scripts son re-ejecutables: correrlos dos veces no duplica nada.

Si la base ya tenía eventos capturados antes de instalar el script 05, el instalador avisa cuántos exceden el aforo o se enciman. No modifica nada: corrígelos desde **Eventos**.

Al instalar el script 06 sobre una base que ya tenía abonos, los eventos cuyo costo ya estaba cubierto reciben su finiquito con la fecha de su último abono, y el instalador avisa cuántos fueron.

`00_limpiar.sql` borra todo; úsalo solo en desarrollo (`python -m basedatos.instalar --reiniciar`).

## 7. Crear el primer gerente (C-09)

Los gerentes no se crean desde la web ni con SQL, para que la clave se derive con sal (RNF-04):

```bash
python -m administracion.admin crear-gerente --nombre "Nombre del gerente" --correo gerente@salon.mx
```

Imprime una clave inicial; en el primer ingreso el sistema obliga a cambiarla (RF-04). La misma utilidad recupera el acceso si un gerente queda bloqueado:

```bash
python -m administracion.admin desbloquear --usuario gerente@salon.mx
```

## 8. Ejecutar

```bash
flask --app wsgi run --debug
```

Abre <http://127.0.0.1:5000>.

## 9. Pruebas

En `.env` agrega `TEST_DATABASE_URL` con la cadena de la rama `pruebas` de Neon (o un PostgreSQL local). **Las pruebas borran y reinstalan esa base.**

```bash
pytest -v
```

Sin `TEST_DATABASE_URL` solo corren las unitarias; las de integración se marcan como omitidas.

| Archivo | Qué verifica |
|---|---|
| `tests/test_unitarias.py` | Generador de clave dictable (RNF-14), cifrado con sal (RNF-04), normalización de correo y celular (RF-01, RN-07) |
| `tests/test_reglas_bd.py` | Reglas por SQL directo, sin la aplicación: CP-04, CP-05, CP-06, RN-06, RN-07, RNF-18 |
| `tests/test_flujos.py` | Flujos web completos: CP-01, CP-02, CP-03, CP-21, CP-22, CP-25 y RF-05 |
| `tests/test_unitarias_eventos.py` | Ciclo de vida del evento (SDD §5.3), ocupación (IB-10) y validación de la captura de IU-06 |
| `tests/test_eventos.py` | CP-07, CP-08, CP-09, CP-24, RN-09, alta conjunta (RF-12, DA-05), tablero (IB-10, IB-11) y RF-05 |
| `tests/test_unitarias_disponibilidad.py` | Traslape de horarios para la agenda (RF-24, RF-27), respuesta de `/api/agenda` y lectura de pagos |
| `tests/test_disponibilidad.py` | CP-10, CP-11, CP-12 y CP-19 completo: BF001 y BF002 por SQL directo y desde la pantalla, reservas simultáneas y consulta de agenda |
| `tests/test_portal.py` | CP-13: el cliente ve solo sus eventos, con menú, pagos y saldo; el evento ajeno se niega (RNF-06). D-39: descarga del comprobante PDF solo para el titular |
| `tests/test_unitarias_comprobante.py` | D-39: contenido del comprobante PDF según el estatus, leyenda no fiscal, escape de texto y paginación |
| `tests/test_unitarias_finanzas.py` | Cobro, semáforo y archivo CSV sin base de datos (RF-38, IE-02) |
| `tests/test_pagos.py` | CP-14, CP-15 y CP-23: abono, finiquito automático, BF005 y BF0010 por SQL directo y desde la pantalla, abonos simultáneos, anticipo que confirma (D-33) |
| `tests/test_reportes.py` | CP-16, CP-17 y CP-18: semáforo a 21 días, activos, realizados y CSV con las columnas de la pantalla |
| `tests/test_conexion.py` | CP-20: la sesión sobrevive al cierre forzado de las conexiones (RNF-11) |
| `tests/test_zz_rendimiento.py` | RNF-03: reportes y tablero en menos de 5 s con 500 eventos |

Resultado de la regresión completa y matriz de los 25 casos del SRS: `docs/registro_pruebas.md`.

## 10. Estructura y correspondencia con el SDD

```
app/
├── presentacion/          PKG-01  plantillas, CSS y JS (IU-01 a IU-10)
├── rutas/                 PKG-02  controladores por área (Anexo A del SDD)
├── servicios/             PKG-03  reglas de aplicación (C-01 a C-08)
├── seguridad/             PKG-04  cifrado, sesión, decoradores por rol
├── datos/                 PKG-05  C-10: pool, transacciones, repositorios, traducción de errores
├── dominio/               Figura 3: clases Usuario, Salon, Platillo, Paquete, Evento, Pago
└── config.py              DA-06: lectura del .env
basedatos/                 PKG-06  C-11: esquema, triggers y semilla
administracion/            PKG-07  C-09: utilidad de consola
tests/                     Casos de prueba del SRS, Anexo C
docs/                      Desviaciones y trazabilidad por sprint, registro de pruebas y manuales
wsgi.py                    Punto de entrada (Flask / Gunicorn)
```

## 11. Despliegue de demostración en Render (opcional)

| Campo | Valor |
|---|---|
| Build command | `pip install -r requirements.txt` |
| Start command | `gunicorn wsgi:app` |
| Variables | `DATABASE_URL`, `SECRET_KEY`, `NOMBRE_NEGOCIO`, `COOKIE_SEGURA=1`, `PYTHON_VERSION=3.11.9` |

## 12. Documentación de entrega

| Documento | Para quién |
|---|---|
| `docs/manual_usuario.md` | Gerente y cliente del salón: cómo se usa cada pantalla |
| `docs/manual_tecnico.md` | Quien instala y mantiene: arquitectura, modelo de datos, respaldo y solución de problemas |
| `docs/registro_pruebas.md` | Regresión del Release 3 y resultado de los 25 casos de prueba del SRS |
| `docs/trazabilidad_sprint1.md` a `sprint3.md` | Requisito → diseño → código → prueba |
| `docs/desviaciones_sprint1.md` a `sprint3.md` | Diferencias contra el SRS y el SDD (D-01 a D-38) para el *Correction Register* |
