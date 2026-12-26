# GitHub Issues Uploader

Carga un `backlog.json` como issues (con sub-issues) en un repositorio de GitHub y los agrega
a un GitHub Project con fechas, sprint y módulo. Se puede reanudar sin duplicar y espera
cuando GitHub limita las peticiones.

Para una carga desde cero, sigue la [guía paso a paso](GUIA.md).

## Requisitos

- Python 3.9 o superior (sin dependencias).
- [GitHub CLI](https://cli.github.com) autenticado y con permiso de projects:
  `gh auth refresh -s project`
- Un project existente, con campo `Status`.

## Uso

```bash
cp config.example.json config.json       # y edítalo
cp backlog.example.json backlog.json     # y edítalo

python cargar.py dry      # valida sin escribir nada en GitHub
python cargar.py run      # carga todo
python cargar.py run ACC  # carga solo un módulo (sus padres deben estar ya cargados)
python cargar.py check    # compara lo cargado con backlog.json
```

Otras rutas: `--config otra.json --backlog otro.json`.

## Configuración

| Clave | Uso |
|---|---|
| `owner`, `repo`, `project` | Destino. `owner` puede ser usuario u organización. |
| `etiqueta` | Etiqueta que llevan todos los issues cargados. |
| `marcador` | Prefijo del comentario oculto que identifica cada issue. |
| `estado_inicial` | Opción de `Status` para issues nuevos. Vacío para no asignarlo. |
| `sprints` | Opciones del campo `Sprint` si hay que crearlo. |

## Formato de cada elemento

| Clave | Uso |
|---|---|
| `key` | Identificador único y estable. |
| `nivel` | `modulo`, `issue` o `subissue`. |
| `padre` | `key` del padre, o `null`. El padre va antes que sus hijos. |
| `modulo` | Código del módulo (etiqueta `mod:<código>` y campo `Módulo`). |
| `title`, `body` | Título y cuerpo en Markdown. |
| `inicio`, `fin` | Fechas `AAAA-MM-DD`. |
| `sprint` | Opción del campo `Sprint`, o `""`. |

## Pruebas

`python -m unittest` (simula GitHub; no necesita red).

## A tener en cuenta

- `backlog.json` manda: al volver a ejecutar se sobrescriben el título y el cuerpo editados en GitHub
  de los issues que hayan cambiado en el JSON (o de todos, si se perdió el archivo de estado).
- No cambies `etiqueta` ni `marcador` después de la primera carga: se crearían duplicados.
- El avance se guarda en `<owner>-<repo>-<project>.estado.json`, junto al backlog (uno por destino). No se versiona.
- GitHub admite unas 500 creaciones por hora, por eso una carga grande tarda.
